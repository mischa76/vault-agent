"""Command-line entry point for the Vault-Agent pipeline.

``vault-agent run <requirements.md>`` runs the full LangGraph pipeline on a requirements
document and writes the generated AutomateDV/dbt models, the AutomateDV metadata, and the
finalized ADR to an output directory.

The artifact-writing logic lives in ``write_outputs`` (a pure function) so it can be tested
without the graph or an API key; the ``run`` command wires the graph to it.
"""
import asyncio
import importlib.util
import json
import logging
import os
import re
import shlex
import socket
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, cast
from uuid import uuid4

import typer
import yaml
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from pydantic import BaseModel, ValidationError
from rich.console import Console
from rich.prompt import Confirm, Prompt

from vault_agent import llm as _llm
from vault_agent import state as _state_module
from vault_agent.agents.entity_resolver import pending_resolution_decisions
from vault_agent.agents.orchestrator import (
    KIND_HEADINGS,
    ROLE_HEADINGS,
    HumanReviewQueue,
    assemble_review_queue,
    render_review_queue_md,
    review_queue_layout,
    status_line,
)
from vault_agent.bindings import (
    check_stage_bindings,
    format_bind,
    parse_bind,
    pending_stage_bindings,
)
from vault_agent.config import SOURCE_URL_ENV, LLMOptions, source_url_from_environment
from vault_agent.existing_model import (
    BRIDGE_DECISIONS_FILENAME,
    DV_MODEL_FILENAME,
    NAMING_FILENAME,
    SOURCE_CATALOGUE_FILENAME,
    declined_bridge_paths,
    dump_source_catalogue,
    load_carried_aliases,
    load_carried_bindings,
    load_declined_bridges,
    load_existing_catalogue,
    load_existing_delivery_tracking,
    load_existing_model,
    load_existing_naming,
    stage_aliases,
    stage_bindings,
)
from vault_agent.extension_diff import DIFF_FILENAME, ExtensionDiff, render_extension_diff_md
from vault_agent.graph import MAX_MODELING_ATTEMPTS, build_graph, default_agents
from vault_agent.link_proposal import pending_link_decisions, proposal_key
from vault_agent.models.contract import ContractOwner
from vault_agent.profiling import load_profiling
from vault_agent.report import build_report
from vault_agent.rules.dv2_rules import normalize_identifier
from vault_agent.rules.key_decision import pending_key_decisions
from vault_agent.rules.naming import NamingProfile
from vault_agent.rules.platforms import DEFAULT_TARGET_PLATFORM, TargetPlatform
from vault_agent.source_schema import load_source_schemas
from vault_agent.state import (
    RESOLUTION_SAME_AS,
    BridgeProposal,
    BusinessVaultOptions,
    ColumnProfile,
    DVModel,
    EntityResolution,
    FlagKind,
    KeyDecision,
    KeyLicense,
    LinkProposal,
    ProposedMapping,
    RelationshipLinkProposal,
    ResolutionProposal,
    SourceTable,
    StageBinding,
    VaultAgentState,
    split_concept_key,
)
from vault_agent.trace import JsonlTraceWriter

app = typer.Typer(help="Agentic AI for Data Vault 2.0 automation.", no_args_is_help=True)

# The CLI's own module logger: crash recovery and checkpoint pruning report through it (both
# are best-effort hygiene whose failures must never reach the user's console as noise —
# `--debug` surfaces them, WP5 §5.4).
logger = logging.getLogger(__name__)

# Set by the --debug flag (WP5 §5.4). The CLI is the only place logging is configured —
# library code only emits via module loggers and never touches handlers or levels.
_DEBUG = False


def _print_version(value: bool) -> None:
    if value:
        from vault_agent import __version__

        typer.echo(f"vault-agent {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    debug: Annotated[
        bool,
        typer.Option(
            "--debug",
            help="Enable DEBUG logging (incl. library INFO/DEBUG) and full tracebacks.",
        ),
    ] = False,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Print the version — pyproject.toml, the git tag and CHANGELOG.md agree on it.",
            callback=_print_version,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Agentic AI for Data Vault 2.0 automation."""
    # Also present so `run` stays an explicit subcommand instead of collapsing into the app.
    global _DEBUG
    _DEBUG = debug
    if debug:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        )


def _adr_filename(adr_text: str) -> str:
    """Derive a stable filename from an ADR's first heading."""
    first_line = adr_text.lstrip().splitlines()[0] if adr_text.strip() else ""
    match = re.match(r"#\s*(ADR-\d+):\s*(.*)", first_line)
    if not match:
        return "ADR.md"
    number, title = match.group(1), match.group(2)
    slug = re.sub(r"[^0-9a-zA-Z]+", "-", title).strip("-").lower()
    return f"{number}-{slug}.md" if slug else f"{number}.md"


def _safe_component(name: str, artifact: str) -> str:
    """Return ``name`` if it is a safe single filename component, else raise (WP20 §2.3).

    Defense in depth at the filesystem boundary: model, staging and contract-asset names are
    LLM-derived, and ``models_dir / f"{name}.sql"`` with a path separator or ``..`` in the
    name writes outside the output directory. ``report.py`` already treats every state string
    as hostile; the write path did not. The validator's ``E_BAD_NAME`` gate should make this
    unreachable for constructs — this is the second lock, and it covers contract asset names,
    which come from declared source tables or LLM entity names and pass no such gate.

    **Refuses, never renames** (house rule: never silently guess) — a sanitised name would
    silently disagree with the dbt ``ref()`` inside the generated SQL."""
    unsafe = (
        not name.strip()
        or "/" in name
        or "\\" in name
        or ".." in name
        or any(ch < " " or ch == "\x7f" for ch in name)
    )
    if unsafe:
        raise ValueError(
            f"refusing to write {artifact} {name!r}: a filename component must not contain a "
            f"path separator, '..', or control characters, and must not be blank; fix the "
            f"name at its source (the writer never renames it)"
        )
    return name


def write_outputs(state: VaultAgentState, out_dir: Path) -> dict[str, int]:
    """Write dbt models, AutomateDV metadata, and ADRs to ``out_dir``; return counts."""
    models_dir = out_dir / "models" / "raw_vault"
    models_dir.mkdir(parents=True, exist_ok=True)
    for name, sql in state.artifacts.dbt_models.items():
        (models_dir / f"{_safe_component(name, 'raw-vault model')}.sql").write_text(
            sql, encoding="utf-8"
        )

    if state.artifacts.staging_models:
        staging_dir = out_dir / "models" / "staging"
        staging_dir.mkdir(parents=True, exist_ok=True)
        for name, sql in state.artifacts.staging_models.items():
            (staging_dir / f"{_safe_component(name, 'staging model')}.sql").write_text(
                sql, encoding="utf-8"
            )

    # WP91: the Business Vault — the as-of spine and the PITs — in its own folder.
    if state.artifacts.business_vault_models:
        business_dir = out_dir / "models" / "business_vault"
        business_dir.mkdir(parents=True, exist_ok=True)
        for name, sql in state.artifacts.business_vault_models.items():
            (business_dir / f"{_safe_component(name, 'business-vault model')}.sql").write_text(
                sql, encoding="utf-8"
            )

    # Project scaffolding (dbt_project.yml, packages.yml, sources.yml, README.md) —
    # relative paths inside the output dir, so the output is a runnable dbt project.
    for rel_path, content in state.artifacts.scaffolding.items():
        target = out_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    # WP74: the source catalogue beside the model — the increment's declared tables first,
    # then the carried ones — so the next `--existing` run binds every earlier stage again.
    if state.source_schemas or state.carried_schemas:
        meta_dir = out_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        (meta_dir / SOURCE_CATALOGUE_FILENAME).write_text(
            dump_source_catalogue(
                [*state.source_schemas, *state.carried_schemas],
                # WP77: every declared binding, this run's and the kept ones, travels on.
                stage_bindings(state.artifacts.automatedv_yaml.get("staging", {}) or {}),
                # WP82: the aliases a human ratified with a binding travel with it.
                stage_aliases(state.artifacts.automatedv_yaml.get("staging", {}) or {}),
            ),
            encoding="utf-8",
        )
    if state.artifacts.automatedv_yaml:
        meta_dir = out_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        (meta_dir / "automatedv.yml").write_text(
            yaml.safe_dump(state.artifacts.automatedv_yaml, sort_keys=True),
            encoding="utf-8",
        )

    # WP114 (C3): the naming profile beside the model, only when it is not the house style —
    # an extension adopts it, and a default run's output tree stays what it was.
    if not state.naming.is_default():
        meta_dir = out_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        (meta_dir / NAMING_FILENAME).write_text(
            yaml.safe_dump(state.naming.model_dump(), sort_keys=True), encoding="utf-8"
        )

    # WP122 (C53): the bridge paths this vault declined, so an extension does not propose them
    # again — only when there are any, so every other output tree stays what it was.
    declined = declined_bridge_paths(state)
    if declined:
        meta_dir = out_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        (meta_dir / BRIDGE_DECISIONS_FILENAME).write_text(
            yaml.safe_dump({"declined": declined}, sort_keys=True), encoding="utf-8"
        )

    # WP23 §2.1: the LOGICAL model as a first-class output — the round-trip source a later
    # `run --existing <this dir>` reads. automatedv.yml is RENDERED macro metadata and
    # cannot yield it back losslessly (it has no descriptions, requirement_ids, sat_type,
    # driving keys, source_table or Hub.sources), so brownfield mode gets its own file
    # rather than a lossy reconstruction. Deterministic: sorted keys, no timestamps.
    if _has_constructs(state.dv_model):
        meta_dir = out_dir / "metadata"
        meta_dir.mkdir(parents=True, exist_ok=True)
        (meta_dir / DV_MODEL_FILENAME).write_text(
            yaml.safe_dump(state.dv_model.model_dump(mode="json"), sort_keys=True),
            encoding="utf-8",
        )

    if state.adrs:
        adr_dir = out_dir / "adrs"
        adr_dir.mkdir(parents=True, exist_ok=True)
        for adr in state.adrs:
            filename = _safe_component(_adr_filename(adr), "ADR")
            (adr_dir / filename).write_text(adr, encoding="utf-8")

    if state.artifacts.contracts or state.artifacts.dbt_tests:
        contracts_dir = out_dir / "contracts"
        contracts_dir.mkdir(parents=True, exist_ok=True)
        for contract in state.artifacts.contracts:
            asset = _safe_component(str(contract.get("name", "contract")), "contract")
            (contracts_dir / f"{asset}.contract.yml").write_text(
                yaml.safe_dump(contract, sort_keys=False), encoding="utf-8"
            )
        for asset, tests_yaml in state.artifacts.dbt_tests.items():
            (contracts_dir / f"{_safe_component(asset, 'contract tests')}.tests.yml").write_text(
                tests_yaml, encoding="utf-8"
            )

    mapping = state.mappings
    if mapping.proposals or mapping.gaps or mapping.unresolved:
        (out_dir / "mappings.review.yml").write_text(
            _render_mappings_review(mapping), encoding="utf-8"
        )

    if state.resolutions.proposals:
        (out_dir / "resolutions.review.yml").write_text(
            _render_resolutions_review(state.resolutions), encoding="utf-8"
        )

    review_queue = assemble_review_queue(state)
    if review_queue.items:
        (out_dir / "review-queue.md").write_text(
            render_review_queue_md(review_queue), encoding="utf-8"
        )

    # WP23 §2.7: the extension diff — what this run changed about the vault it extends.
    # Extension runs only; a greenfield tree must not gain the file (pinned).
    if state.artifacts.extension_diff:
        (out_dir / DIFF_FILENAME).write_text(
            render_extension_diff_md(
                ExtensionDiff(**state.artifacts.extension_diff),
                state.existing_source or "the existing vault",
            ),
            encoding="utf-8",
        )

    # WP11: a single self-contained HTML report per run, always written (both the interrupt
    # path — artifacts-so-far — and the finalize path call write_outputs, so a paused run's
    # report shows the pending state and a resumed run overwrites it).
    (out_dir / "report.html").write_text(build_report(state), encoding="utf-8")

    return {
        "models": len(state.artifacts.dbt_models),
        "staging": len(state.artifacts.staging_models),
        "business_vault": len(state.artifacts.business_vault_models),
        "scaffolding": len(state.artifacts.scaffolding),
        "adrs": len(state.adrs),
        "metadata": 1 if state.artifacts.automatedv_yaml else 0,
        # WP23 §2.1: the logical model dump — the round-trip source for `run --existing`.
        "model": 1 if _has_constructs(state.dv_model) else 0,
        "contracts": len(state.artifacts.contracts),
        "mappings": len(mapping.proposals),
        "resolutions": len(state.resolutions.proposals),
        "review_items": len(review_queue.items),
        "report": 1,
        "extension_diff": 1 if state.artifacts.extension_diff else 0,
    }


def _render_resolutions_review(resolutions: EntityResolution) -> str:
    """Render the human-editable entity-resolution review file (WP29 §2.5).

    Set a concept's ``resolution`` to an existing construct's name (or ``NEW`` /
    ``same_as_candidate`` / ``unresolved``) and resume with
    ``vault-agent resume --resolutions <file>``, or decide one with
    ``vault-agent resume --resolve "concept=hub_name"``.

    The file leads with ``category`` and ``evidence`` rather than ``confidence``, deliberately:
    the category is derived from the evidence (WP29 §2.3) while the confidence is the model's
    own claim, and the spike measured the latter to be the less trustworthy of the two."""
    doc: dict[str, Any] = {
        "resolutions": [
            {
                "concept": p.concept,
                "resolution": p.resolution,
                **({"same_as": p.same_as} if p.same_as else {}),
                "category": p.category,
                "evidence": list(p.evidence),
                "confidence": round(p.confidence, 3),
                "ratification_status": p.ratification_status,
            }
            for p in resolutions.proposals
        ]
    }
    header = (
        "# Entity resolution against the existing vault — review & ratify (WP29).\n"
        "# resolution: <existing construct name> | NEW | same_as_candidate | unresolved\n"
        "# Then:  vault-agent resume --resolutions <this file>\n"
        "# Or:    vault-agent resume --resolve \"concept=hub_name\"\n"
        "# A merge is applied ONLY after you ratify it — an unratified proposal never\n"
        "# steers the modeler, because a wrong merge writes foreign keys into live history.\n"
    )
    return header + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True)


def _render_mappings_review(mapping: ProposedMapping) -> str:
    """Render the human-editable business↔source mapping review file (WP9 §5).

    Edit a proposal's ``table``/``column`` (or move an ``unresolved`` concept up into
    ``proposals`` with a source) and resume with ``vault-agent resume --mappings <file>``, or
    override one concept with ``vault-agent resume --map "concept=TABLE.COLUMN"``."""
    doc: dict[str, Any] = {
        "proposals": [
            {
                # WP32: `key` is the concept's identity — two hubs can share a business-key
                # label and differ only in entity, so the label alone cannot address one of
                # them. `--map` and an edited file accept the key; a bare label still works
                # wherever it is unambiguous.
                "key": p.key,
                "concept": p.concept,
                "entity": p.entity,
                "table": p.table,
                "column": p.column,
                "category": p.category,
                "confidence": round(p.confidence, 3),
                "ratification_status": p.ratification_status,
                "evidence": list(p.evidence),
            }
            for p in mapping.proposals
        ],
        "gaps": list(mapping.gaps),
        "unresolved": list(mapping.unresolved),
    }
    header = (
        "# Business↔source mapping — review & ratify (WP9, ADR-0008).\n"
        "# Edit table/column below, then: vault-agent resume --mappings <this file>\n"
        "# Or override one concept:      vault-agent resume --map \"concept=TABLE.COLUMN\"\n"
        "# gaps have no in-scope source (Business Vault/marts); unresolved need your decision.\n"
    )
    return header + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True)


# Per-output-dir checkpoint storage: the LangGraph SQLite checkpointer (so a paused run can
# be resumed from a separate process) plus a small pointer to the paused thread.
def _checkpoint_dir(out_dir: Path) -> Path:
    return out_dir / ".vault-agent"


def _checkpoint_db(out_dir: Path) -> str:
    return str(_checkpoint_dir(out_dir) / "checkpoints.sqlite")


def _checkpoint_serde() -> JsonPlusSerializer:
    """A serializer that recognises our state models, so a checkpoint round-trips without
    LangGraph's 'unregistered type' deprecation warning and stays future-proof once strict
    msgpack lands. Collected from the state module so new state models are picked up."""
    allowed = {
        obj
        for obj in vars(_state_module).values()
        if isinstance(obj, type) and issubclass(obj, BaseModel) and obj is not BaseModel
    }
    return JsonPlusSerializer(allowed_msgpack_modules=allowed)


def _trace_path(out_dir: Path, thread_id: str) -> Path:
    """Where a run's LLM transcript lands: one jsonl per thread (WP15 §2.3).

    Under ``.vault-agent/`` deliberately — that directory already holds per-run,
    non-deliverable state, and a trace carries raw document/source text (never publish it).
    A resumed run appends to its thread's file, so one HITL run reads as one transcript."""
    return _checkpoint_dir(out_dir) / "traces" / f"{thread_id}.jsonl"


@contextmanager
def _tracing(out_dir: Path, thread_id: str, enabled: bool) -> Iterator[None]:
    """Register the JSONL trace writer as the process-wide recorder for one run.

    Default ON (``--no-trace`` opts out): a trace you have to remember to enable is a trace
    you don't have when you need it. Always cleared afterwards, so an in-process caller (the
    interactive checkpoint, tests) never leaks a recorder into the next run."""
    if not enabled:
        yield
        return
    _llm.set_trace_recorder(JsonlTraceWriter(_trace_path(out_dir, thread_id)))
    # First line of every run segment: which route the calls below travelled (residency
    # evidence; the per-call `client` field says what actually carried each one).
    _llm.emit_trace(_llm.route_event(_settings_or_none()))
    try:
        yield
    finally:
        _llm.set_trace_recorder(None)


def _settings_or_none() -> Any | None:
    """Settings if they construct, else None — the summary and the trace header must never
    fail a run (or a keyless test) over a missing credential."""
    from vault_agent.config import get_settings

    try:
        return get_settings()
    except Exception:  # noqa: BLE001 - reporting only
        return None


def _pending_path(out_dir: Path) -> Path:
    return _checkpoint_dir(out_dir) / "pending.json"


# C82: a run folder the workbench manages carries its record, ``run.json``; there a finalised
# run's state is kept beside the trace (``state.json``, WP69 §2.3) by whoever finalises it — the
# workbench or a terminal's ``resume``. The thread is pruned at that moment, so without the file
# the workbench could neither tell a finalised run from a discarded one nor serve its model. A
# folder without the record (every plain CLI run) gets no such file.
WORKBENCH_RUN_FILE = "run.json"
FINAL_STATE_FILE = "state.json"


def _keep_final_state(out_dir: Path, state: VaultAgentState) -> None:
    if (out_dir / WORKBENCH_RUN_FILE).is_file():
        (_checkpoint_dir(out_dir) / FINAL_STATE_FILE).write_text(
            state.model_dump_json(), encoding="utf-8"
        )


def _write_record(path: Path, data: dict[str, Any]) -> None:
    """A run's ``run.json``, written beside the record and moved over it: a reader — another
    thread of the workbench, or the workbench while a terminal writes — sees the old file or
    the new one, never one caught between truncation and the last byte (C82)."""
    scratch = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    scratch.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(scratch, path)


def _resume_command(
    out: str,
    *,
    owner: list[str] | None = None,
    accept: bool = False,
    mappings: Path | None = None,
    map_: list[str] | None = None,
    resolutions: Path | None = None,
    resolve: list[str] | None = None,
    link: list[str] | None = None,
    no_link: list[str] | None = None,
    bind: list[str] | None = None,
    bridge: list[str] | None = None,
    no_bridge: list[str] | None = None,
    key: list[str] | None = None,
    key_reason: list[str] | None = None,
    trace: bool = True,
    interactive: bool | None = None,
    write: bool = True,
) -> list[str]:
    """`vault-agent resume` with these options, as the words of a command line — the order the
    workbench writes its own equivalents in. A file option is written as an absolute path, so
    the line means the same from any folder; a default is left out."""
    words = ["vault-agent", "resume", "--out", out]
    for flag, values in (("--owner", owner),):
        words += [w for v in values or [] for w in (flag, v)]
    if resolutions is not None:
        words += ["--resolutions", str(resolutions.resolve())]
    repeated: tuple[tuple[str, list[str] | None], ...] = (
        ("--resolve", resolve), ("--link", link), ("--no-link", no_link),
        ("--bridge", bridge), ("--no-bridge", no_bridge),
    )
    for flag, values in repeated:
        words += [w for v in values or [] for w in (flag, v)]
    if mappings is not None:
        words += ["--mappings", str(mappings.resolve())]
    for flag, values in (("--map", map_), ("--bind", bind), ("--key", key),
                         ("--key-reason", key_reason)):
        words += [w for v in values or [] for w in (flag, v)]
    if accept:
        words.append("--accept")
    if not trace:
        words.append("--no-trace")
    if not write:
        words.append("--no-write")
    if interactive is not None:
        words.append("--interactive" if interactive else "--no-interactive")
    return words


def _record_terminal_resume(
    out: Path, *, extra: tuple[str, ...] = (), phase: str | None = None,
    continues: bool = False, **options: Any,
) -> None:
    """C82, follow-up: in a workbench's run folder, `resume` adds what it is about to do to the
    run's record — the workbench follows the run's status but cannot know the command. The line
    goes to ``cli_equivalents`` (so the list replays the run again), to ``terminal_commands``
    (which lines came from a terminal, and when) and, for a checkpoint's answer, to
    ``checkpoints``. ``continues``: the command that continues a crashed run is already listed
    where the workbench noticed the crash, and is not listed twice. A folder without the record
    — every plain CLI run — gets nothing; a record that cannot be read is left as it is."""
    record = out / WORKBENCH_RUN_FILE
    if not record.is_file():
        return
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    # the folder as the record names it, where that is this folder — the form the list uses
    named = data.get("out_dir")
    here = out.resolve()
    folder = named if isinstance(named, str) and Path(named).resolve() == here else str(here)
    line = shlex.join([*_resume_command(folder, **options), *extra])
    listed = list(data.get("cli_equivalents") or [])
    if not (continues and listed and listed[-1] == line):
        listed.append(line)
    data["cli_equivalents"] = listed
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    data["terminal_commands"] = [*(data.get("terminal_commands") or []),
                                 {"at": stamp, "command": line}]
    if phase is not None:
        data["checkpoints"] = [*(data.get("checkpoints") or []),
                               {"phase": phase, "command": line}]
    _write_record(record, data)


def _paused_phase(out: Path, thread_id: str) -> str | None:
    """Which checkpoint a paused thread waits at, in the workbench's words — ``None`` where the
    thread cannot be read (the resume that follows reports what is wrong with it)."""
    try:
        state = asyncio.run(_paused_state(out, thread_id))
    except Exception:  # noqa: BLE001 - the record must not stop a resume
        return None
    return "resolution" if _paused_at_resolution(state) else "signoff"


def _checkpoint_signature(out_dir: Path) -> tuple[tuple[int, int] | None, ...]:
    """C82: what the checkpoint database's files look like from outside — modification time and
    size of the database and of its write-ahead log. Not a reading of the thread: a key that
    changes whenever any process has written a checkpoint, cheap enough to ask on every read."""
    def stat(path: Path) -> tuple[int, int] | None:
        try:
            found = path.stat()
        except OSError:
            return None
        return (found.st_mtime_ns, found.st_size)

    database = Path(_checkpoint_db(out_dir))
    return (stat(database), stat(database.with_name(database.name + "-wal")))


# ``pending.json`` is SINGLE-SLOT per output directory: one unfinished run per ``--out``.
# Concurrent runs into one directory are unsupported (they would overwrite each other's
# pointer); the run-start pruning below relies on this to recognise orphaned threads.
PENDING_PAUSED = "paused"
PENDING_CRASHED = "crashed"

# Exit codes. 0 = finalized or paused, 1 = the pipeline failed, 2 = Click/typer usage error;
# 3 (WP25 §2.2) = the run completed but its model does not validate, so a wrapper script can
# tell a failed model from a good one instead of reading the console.
EXIT_NOT_VALIDATED = 3


def _write_pending(
    out_dir: Path,
    thread_id: str,
    input_doc: Path,
    *,
    phase: str = PENDING_PAUSED,
    error: str | None = None,
    llm: LLMOptions | None = None,
) -> None:
    """Point at the unfinished run's thread, and say WHY it is unfinished (WP17 §2.1).

    ``phase`` is ``paused`` (the HITL interrupt — today's semantics) or ``crashed`` (a node
    raised); a crashed file also carries a one-line ``error`` summary. The shape stays
    ``dict[str, str]``, and a file written before WP17 (no ``phase`` key) reads as paused."""
    path = _pending_path(out_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {"thread_id": thread_id, "input": str(input_doc), "phase": phase}
    if error is not None:
        payload["error"] = error
    if llm is not None and not llm.is_default():
        # WP113: the models and endpoint the run started with — resume/continue rebuild them.
        payload["llm"] = llm.model_dump()
    _write_pointer(path, payload)


def _write_pointer(path: Path, payload: dict[str, Any]) -> None:
    """The pointer, written beside the file and moved over it (C85): the workbench reads it on
    every read of a run a terminal may be writing, and must see the old file or the new one."""
    scratch = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    scratch.write_text(json.dumps(payload), encoding="utf-8")
    os.replace(scratch, path)


# C85: while a `resume` works on the thread — from the answer it is about to give until the
# outputs of the next pause are written — the pointer says so: since when, which process, on
# which machine. Without it the pointer said ``paused`` all through a modeler's minutes, and a
# reader took the thread's half-way state for a checkpoint. A pause, the end and a crash each
# leave a pointer without the mark; a process stopped at work (Ctrl-C, a kill) leaves it
# behind, and a mark whose process is gone is how a reader tells that.
# C87: the mark is read by `resume` as well, and set by the workbench for its own answer or
# continue — it says who set it (``by``), so each side can name the other and the workbench can
# tell its own mark from a terminal's.
ANSWERING = "answering"
BY_TERMINAL = "terminal"
BY_WORKBENCH = "workbench"


def _mark_answering(out_dir: Path, by: str = BY_TERMINAL) -> None:
    """Mark the pending pointer as being answered by this process. No pointer, or one that
    cannot be read: nothing is marked — the command that follows reports what is wrong."""
    try:
        pending = _read_pending(out_dir)
    except (OSError, ValueError):
        return
    if pending is None:
        return
    pending[ANSWERING] = {
        "since": datetime.now().astimezone().isoformat(timespec="seconds"),
        "pid": os.getpid(), "host": socket.gethostname(), "by": by,
    }
    _write_pointer(_pending_path(out_dir), pending)


def _unmark_answering(out_dir: Path, by: str = BY_TERMINAL) -> None:
    """Take this process's mark off the pointer; another process's mark is not this one's to
    remove, and a pointer written anew since (a crash's, a pause's) carries none."""
    try:
        pending = _read_pending(out_dir)
    except (OSError, ValueError):
        return
    mark = _answering(pending) if pending else None
    if pending is None or mark is None:
        return
    if not _own_mark(mark, by):
        return
    del pending[ANSWERING]
    _write_pointer(_pending_path(out_dir), pending)


def _answering(pending: dict[str, Any]) -> dict[str, Any] | None:
    """The pointer's mark as a reader takes it — ``since``, ``pid``, ``host``, ``by`` — or
    ``None`` where there is none; an entry of another shape (the file may be edited by hand) is
    none. A mark that does not say who set it is a terminal's: the only kind before C87."""
    mark = pending.get(ANSWERING)
    if not isinstance(mark, dict):
        return None
    since, pid, host = mark.get("since"), mark.get("pid"), mark.get("host")
    if not (isinstance(since, str) and isinstance(host, str) and type(pid) is int):
        return None
    by = BY_WORKBENCH if mark.get("by") == BY_WORKBENCH else BY_TERMINAL
    return {"since": since, "pid": pid, "host": host, "by": by}


def _own_mark(mark: dict[str, Any], by: str) -> bool:
    """Whether this process set the mark, as the side it is (`by`)."""
    return bool(
        mark["pid"] == os.getpid() and mark["host"] == socket.gethostname() and mark["by"] == by
    )


def _answerer_gone(mark: dict[str, Any]) -> bool:
    """Whether the process that set the mark is known to have ended. Only a process of this
    machine can be asked (signal 0: nothing is sent, the number is looked up); a mark from
    another machine, or on a platform without that question, is never judged gone. A number
    the system has given to a new process reads as alive — the mark's time is shown for that."""
    if mark["host"] != socket.gethostname() or os.name != "posix":
        return False
    try:
        os.kill(mark["pid"], 0)
    except ProcessLookupError:
        return True
    except OSError:  # PermissionError: the process exists and is another user's
        return False
    return False


def _at_work(out_dir: Path) -> dict[str, Any] | None:
    """C87: the mark of a process that is at work on this folder's run — one that lives, or
    that cannot be asked — or ``None``. What a `resume` reads before it touches the thread."""
    try:
        pending = _read_pending(out_dir)
    except (OSError, ValueError):
        return None
    mark = _answering(pending) if pending else None
    return None if mark is None or _answerer_gone(mark) else mark


def _marked_by(mark: dict[str, Any]) -> str:
    return "the workbench" if mark["by"] == BY_WORKBENCH else "a `vault-agent resume`"


def _refuse_at_work(console: Console, out: Path, mark: dict[str, Any]) -> None:
    """C87: the run is someone else's just now — say who, since when, and the ways out. A
    second process on the thread would run the pipeline's next steps twice and lose one of the
    two answers (measured 2026-11-28); nothing is changed here, the record included."""
    who = "The workbench" if mark["by"] == BY_WORKBENCH else "Another `vault-agent resume`"
    console.print(
        f"[bold red]{who} is at work on the run[/bold red] in [cyan]{out}/[/cyan] (process "
        f"{mark['pid']} on {mark['host']}, since {mark['since']}); this command changes "
        f"nothing.\n"
        f"  Wait until that process reaches the next checkpoint or the end, then answer what "
        f"the run shows.\n"
        f"  If the process no longer exists — a mark from another machine, a process number "
        f"given to a new process — remove the \"{ANSWERING}\" entry from "
        f"[cyan]{_pending_path(out)}[/cyan]."
    )
    raise typer.Exit(code=1)


def _read_pending(out_dir: Path) -> dict[str, Any] | None:
    """The unfinished-run pointer, or None when there is none.

    Raises an attributable ``ValueError`` naming the file and the problem when the pointer
    exists but is unusable (WP27 §2.3, house loader style — see
    ``source_schema.load_source_schemas``). ``pending.json`` is a documented file users are
    pointed at and may hand-edit, so a truncated or reshaped one must not surface as a raw
    ``JSONDecodeError`` traceback. Callers that treat a broken pointer as "no pointer"
    (crash reporting, orphan pruning) already catch it."""
    path = _pending_path(out_dir)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: not valid JSON ({exc})") from exc
    if not isinstance(data, dict) or not data.get("thread_id"):
        raise ValueError(
            f"{path}: expected a JSON object with a 'thread_id' key naming the run's "
            f"checkpoint thread"
        )
    return cast(dict[str, Any], data)


def load_naming_profile(path: Path) -> NamingProfile:
    """WP114: a YAML naming profile — the house loader style: a malformed file is an
    attributable ``ValueError`` naming the file and the field."""
    try:
        document: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: not valid YAML ({exc})") from exc
    if document is None:
        return NamingProfile()
    if not isinstance(document, dict):
        raise ValueError(f"{path}: expected a mapping of naming profile fields")
    try:
        return NamingProfile.model_validate(document)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _choose_naming(profile_path: Path | None, existing: Path | None) -> NamingProfile:
    """WP114: the run's profile — the file's, else the extended vault's, else the house style.
    A file that disagrees with the vault being extended is refused: the generated names would
    miss the tables that hold the vault's history."""
    chosen = load_naming_profile(profile_path) if profile_path else None
    inherited = load_existing_naming(existing) if existing else None
    if chosen is not None and inherited is not None and chosen != inherited:
        raise ValueError(
            f"{profile_path}: the naming profile differs from the one the vault under "
            f"{existing} was generated with ({inherited.model_dump()}); an extension keeps its "
            f"vault's names — drop --naming-profile or pass the same one"
        )
    return chosen or inherited or NamingProfile()


def _pending_llm(pending: dict[str, Any]) -> LLMOptions:
    """WP113: the options the run started with; a pointer without them is the default."""
    raw = pending.get("llm")
    return LLMOptions.model_validate(raw) if isinstance(raw, dict) else LLMOptions()


def _pending_options(out_dir: Path) -> LLMOptions:
    """The pointer's options, or the default when there is no usable pointer."""
    try:
        pending = _read_pending(out_dir)
    except ValueError:
        return LLMOptions()
    return _pending_llm(pending) if pending else LLMOptions()


def _pending_phase(pending: dict[str, Any]) -> str:
    """The pending run's phase; a pre-WP17 file without the key is a paused run."""
    return pending.get("phase") or PENDING_PAUSED


def _clear_pending(out_dir: Path) -> None:
    _pending_path(out_dir).unlink(missing_ok=True)


def _state_from_result(result: dict[str, Any]) -> VaultAgentState:
    """Rebuild the state from an ainvoke result, dropping LangGraph's __interrupt__ key."""
    data = {key: value for key, value in result.items() if key != "__interrupt__"}
    return VaultAgentState.model_validate(data)


async def _state_from_checkpoint(compiled: Any, config: RunnableConfig) -> VaultAgentState:
    """The state as of the thread's latest checkpoint — every node that completed.

    Shared by the interactive resume (a paused run's state) and the crash path (the
    artifacts-so-far a failed run already paid for): both need "what is on disk for this
    thread", and there must be exactly one way to ask that."""
    snapshot = await compiled.aget_state(config)
    return VaultAgentState.model_validate(snapshot.values)


async def _prune_orphan_threads(saver: Any, out_dir: Path, keep: str) -> None:
    """Delete checkpoint threads no longer reachable from the CLI (WP17 §2.4).

    WP5 §5.5 prunes a *finalised* run's thread, but a run killed hard (SIGKILL, a closed
    laptop) never reaches any except-branch, so its thread would linger forever — the
    unbounded growth WP5 fixed, reintroduced through the crash path. ``pending.json`` is
    single-slot, so exactly two threads are reachable: the pending one and the run starting
    now. Everything else is unreachable by construction.

    Pruning is hygiene: any failure here is logged and swallowed — it must never be the
    reason a run cannot start."""
    referenced = {keep}
    try:
        pending = _read_pending(out_dir)
    except (OSError, ValueError):  # unreadable/corrupt pointer: keep everything, prune nothing
        logger.debug("pending.json unreadable; skipping orphan pruning", exc_info=True)
        return
    if pending and pending.get("thread_id"):
        referenced.add(pending["thread_id"])
    try:
        await saver.setup()
        # Verified against langgraph-checkpoint-sqlite 3.1.1 (re-checked 2026-08-08 on the
        # bump from 3.1.0, which ships no release notes): `conn` is the documented aiosqlite
        # connection and checkpoints are keyed by thread_id in `checkpoints`. This is raw SQL
        # against an internal table — the one touchpoint here that a schema change would break
        # silently, so it is exercised directly on every bump rather than assumed from semver.
        async with saver.conn.execute("SELECT DISTINCT thread_id FROM checkpoints") as cursor:
            rows = await cursor.fetchall()
        orphans = sorted({str(row[0]) for row in rows} - referenced)
    except Exception:  # noqa: BLE001 - hygiene must never block a run
        logger.debug("could not list checkpoint threads; skipping orphan pruning", exc_info=True)
        return
    for thread_id in orphans:
        try:
            await saver.adelete_thread(thread_id)
        except Exception:  # noqa: BLE001 - same reason
            logger.debug("could not prune orphan thread %s", thread_id, exc_info=True)
    if orphans:
        logger.info("pruned %d orphaned checkpoint thread(s)", len(orphans))


async def _invoke_checkpointed(
    out_dir: Path,
    thread_id: str,
    payload: Any,
    *,
    input_doc: Path,
    trace: bool,
    write: bool,
    prune_orphans: bool = False,
    llm: LLMOptions | None = None,
) -> tuple[VaultAgentState, bool]:
    """One checkpointed graph invocation: trace on, saver open, crash recovery around it.

    ``payload`` is what a run needs to continue: an initial ``VaultAgentState`` for a fresh
    run, ``Command(resume=decision)`` past the HITL interrupt, or ``None`` to continue a
    crashed thread (LangGraph resumes from the latest checkpoint and re-executes the failed
    node — verified against langgraph 1.2.4, not assumed).

    Returns ``(state, paused)``. A finalised run's thread is pruned (WP5 §5.5); a paused or
    crashed one keeps its thread, since that is exactly what ``resume`` continues."""
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    with _tracing(out_dir, thread_id, trace):
        async with AsyncSqliteSaver.from_conn_string(_checkpoint_db(out_dir)) as saver:
            saver.serde = _checkpoint_serde()
            if prune_orphans:
                await _prune_orphan_threads(saver, out_dir, keep=thread_id)
            # WP113: pinned models or endpoint build their own agents; the default path is
            # byte-for-byte the previous one (the keyless suites patch `build_graph`).
            graph = (
                build_graph(default_agents(llm)) if llm is not None and not llm.is_default()
                else build_graph()
            )
            compiled = graph.compile(checkpointer=saver)
            try:
                result = await compiled.ainvoke(payload, config=config)
            except Exception as exc:
                await _rescue(out_dir, thread_id, input_doc, compiled, config, exc, write, llm)
                raise
            paused = "__interrupt__" in result
            state = _state_from_result(result)
            if not paused:
                _keep_final_state(out_dir, state)  # C82: before the thread goes
                await saver.adelete_thread(thread_id)
    return state, paused


async def _rescue(
    out_dir: Path,
    thread_id: str,
    input_doc: Path,
    compiled: Any,
    config: RunnableConfig,
    exc: BaseException,
    write: bool,
    llm: LLMOptions | None = None,
) -> None:
    """Record the crash and write the artifacts-so-far — never masking ``exc`` (WP17 §2.2).

    Everything the completed nodes produced sits in the thread's latest checkpoint; without
    this the user pays for the LLM work and gets nothing, since ``write_outputs`` never runs
    and ``resume`` refuses without a pointer. The ``crashed`` pending file is what makes the
    thread reachable again — the thread_id is printed nowhere else.

    Every step is individually guarded: a rescue failure is logged and swallowed, so the
    caller re-raises the ORIGINAL exception, which is the one the user needs to see."""
    try:
        _write_pending(
            out_dir, thread_id, input_doc,
            phase=PENDING_CRASHED, error=f"{type(exc).__name__}: {exc}", llm=llm,
        )
    except OSError:
        logger.warning("could not record the crashed run's pending pointer", exc_info=True)
    if not write:
        return  # --no-write: the user asked for no artifacts; the pointer is enough
    try:
        state = await _state_from_checkpoint(compiled, config)
        counts = write_outputs(state, out_dir)
        logger.info("crash recovery wrote %d raw-vault model(s) so far", counts["models"])
    except Exception:  # noqa: BLE001 - a rescue must never replace the failure it rescues
        logger.warning("could not write the crashed run's artifacts-so-far", exc_info=True)


async def _run_pipeline(
    input_doc: Path,
    out_dir: Path,
    source_schemas: list[SourceTable] | None = None,
    profiling: dict[str, dict[str, ColumnProfile]] | None = None,
    trace: bool = True,
    write: bool = True,
    existing_model: DVModel | None = None,
    existing_source: str | None = None,
    target_platform: TargetPlatform = DEFAULT_TARGET_PLATFORM,
    thread_id: str | None = None,
    carried_schemas: list[SourceTable] | None = None,
    carried_bindings: dict[str, str] | None = None,
    business_vault: BusinessVaultOptions | None = None,
    carried_aliases: dict[str, dict[str, str]] | None = None,
    llm: LLMOptions | None = None,
    naming: NamingProfile | None = None,
    declined_bridges: list[str] | None = None,
) -> tuple[VaultAgentState, bool, str]:
    """Run the pipeline under a persistent checkpointer. Returns (state, paused, thread_id);
    ``paused`` is true when the human-in-the-loop checkpoint interrupted the run.

    ``source_schemas`` (from ``--source-schema``) activates ADR-0004 grounding; ``profiling``
    (from ``--profiling``, WP9) feeds the business↔source mapper. Empty/``None`` leaves both
    inert. ``trace`` (WP15) writes the run's LLM transcript beside its checkpoint. ``write``
    is the ``--no-write`` flag, honoured by the crash rescue as well. ``existing_model``
    (from ``--existing``, WP23) switches the run to brownfield mode; ``None`` = greenfield,
    and resume needs no flag because the model is persisted in the checkpoint. The same
    holds for ``target_platform`` (from ``--target-platform``, WP35). ``thread_id`` lets a
    caller that must know the thread before the run ends (the workbench, WP69 — a cancel or
    a server death must not lose the pointer to the work) name it; the CLI draws one."""
    thread_id = thread_id or uuid4().hex
    _checkpoint_dir(out_dir).mkdir(parents=True, exist_ok=True)
    state, paused = await _invoke_checkpointed(
        out_dir,
        thread_id,
        # LangGraph's generic ainvoke doesn't infer our pydantic state as StateT;
        # passing VaultAgentState is correct at runtime.
        VaultAgentState(
            input_documents=[str(input_doc)],
            source_schemas=source_schemas or [],
            profiling=profiling or {},
            existing_model=existing_model,
            existing_source=existing_source,
            target_platform=target_platform,
            carried_schemas=carried_schemas or [],  # WP74
            carried_bindings=carried_bindings or {},  # WP77
            business_vault=business_vault or BusinessVaultOptions(),  # WP91
            carried_aliases=carried_aliases or {},  # WP82
            naming=naming or NamingProfile(),  # WP114
            declined_bridges=declined_bridges or [],  # WP122
        ),
        input_doc=input_doc,
        trace=trace,
        write=write,
        prune_orphans=True,
        llm=llm,  # WP113
    )
    return state, paused, thread_id


async def _resume_pipeline(
    out_dir: Path,
    thread_id: str,
    decision: dict[str, Any],
    trace: bool = True,
    input_doc: Path | None = None,
    write: bool = True,
) -> tuple[VaultAgentState, bool]:
    """Resume a paused run on the same thread with the human's decision.

    The trace appends to the same thread's jsonl, so a paused+resumed run is one transcript."""
    return await _invoke_checkpointed(
        out_dir,
        thread_id,
        Command(resume=decision),
        input_doc=input_doc or Path("unknown"),
        trace=trace,
        write=write,
        llm=_pending_options(out_dir),  # WP113: the agents the run started with
    )


async def _continue_pipeline(
    out_dir: Path,
    thread_id: str,
    trace: bool = True,
    input_doc: Path | None = None,
    write: bool = True,
) -> tuple[VaultAgentState, bool]:
    """Continue a CRASHED run on its own thread (WP17 §2.3).

    ``ainvoke(None, ...)`` picks the thread up at its latest checkpoint and re-executes the
    node that failed — verified against the installed langgraph 1.2.4 rather than assumed.
    Completed nodes are not re-run, so only the failed step is paid for twice."""
    return await _invoke_checkpointed(
        out_dir,
        thread_id,
        None,
        input_doc=input_doc or Path("unknown"),
        trace=trace,
        write=write,
        llm=_pending_options(out_dir),  # WP113
    )


async def _discard_pending(out_dir: Path, thread_id: str) -> None:
    """Drop an unfinished run: its checkpoint thread and the pending pointer (WP17 §2.3)."""
    async with AsyncSqliteSaver.from_conn_string(_checkpoint_db(out_dir)) as saver:
        saver.serde = _checkpoint_serde()
        await saver.adelete_thread(thread_id)
    _clear_pending(out_dir)


def _address_part_ok(part: str) -> bool:
    return bool(part) and not any(c.isspace() or c in "<>@" for c in part)


def _is_bare_address(text: str) -> bool:
    """``local@domain`` with a dot inside the domain and no whitespace, ``<``, ``>`` or second
    ``@`` — the language of the former ``[^\\s<>@]+@[^\\s<>@]+\\.[^\\s<>@]+`` without its
    backtracking (WP118, C43: 11 s on a 60 000-character spec)."""
    local, at, domain = text.partition("@")
    if not at or not _address_part_ok(local) or not _address_part_ok(domain):
        return False
    return "." in domain[1:-1]


def _angle_bracketed(text: str) -> tuple[int, int] | None:
    """The first ``<`` followed by at least one non-``>`` character and a ``>`` — the span
    ``re.search(r"<([^>]+)>")`` found, in one pass instead of one per ``<`` (WP118)."""
    segment = 0
    while (close := text.find(">", segment)) != -1:
        opening = text.find("<", segment, close - 1)
        if opening != -1:
            return opening, close
        segment = close + 1
    return None


def _parse_owner(spec: str) -> tuple[str, dict[str, str | None]]:
    """Parse ``asset=Owner Name <email@host>`` (the ``<email>`` part optional). WP87: a bare
    address ``asset=local@domain`` is the email, its local part the name — before, it became the
    name with no email (a run of 2026-10-21 stored 13 contracts that way)."""
    asset, sep, rest = spec.partition("=")
    asset, rest = asset.strip(), rest.strip()
    if not sep or not asset or not rest:
        raise ValueError(f"invalid --owner {spec!r}; expected 'asset=Name <email>'")
    if _is_bare_address(rest):
        return asset, {"name": rest.split("@", 1)[0], "email": rest}
    email: str | None = None
    span = _angle_bracketed(rest)
    if span is not None:
        opening, close = span
        email = rest[opening + 1 : close].strip()
        rest = rest[:opening].strip()
    if not rest:
        raise ValueError(f"invalid --owner {spec!r}; missing owner name")
    return asset, {"name": rest, "email": email}


def _parse_map(spec: str) -> tuple[str, str]:
    """Parse ``concept=TABLE.COLUMN`` (WP9 --map shortcut)."""
    concept, sep, target = spec.partition("=")
    concept, target = concept.strip(), target.strip()
    if not sep or not concept or "." not in target:
        raise ValueError(f"invalid --map {spec!r}; expected 'concept=TABLE.COLUMN'")
    return concept, target


def _parse_resolve(spec: str) -> tuple[str, str]:
    """Parse ``concept=<construct name | NEW | same_as_candidate | unresolved>`` (WP29)."""
    concept, sep, answer = spec.partition("=")
    concept, answer = concept.strip(), answer.strip()
    if not sep or not concept or not answer:
        raise ValueError(
            f"invalid --resolve {spec!r}; expected 'concept=hub_name' (or =NEW / "
            f"=same_as_candidate / =unresolved)"
        )
    return concept, answer


def _resolutions_from_file(path: Path) -> dict[str, str]:
    """Read an edited ``resolutions.review.yml`` into ``{concept: answer}`` (WP29 §2.5).

    Every entry carrying a ``resolution`` becomes a ratification. The appliers refuse an
    answer that names a construct the existing vault does not have, so a typo here cannot
    invent a hub any more than the resolver itself can."""
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict):
        raise ValueError(f"{path}: expected a mapping with a 'resolutions' list")
    answers: dict[str, str] = {}
    for entry in document.get("resolutions", []) or []:
        if isinstance(entry, dict) and entry.get("concept") and entry.get("resolution"):
            answers[str(entry["concept"])] = str(entry["resolution"])
    return answers


def _mappings_from_file(path: Path) -> dict[str, str]:
    """Read an edited ``mappings.review.yml`` into ``{concept: 'TABLE.COLUMN'}`` overrides.

    Every proposal that carries a table and column becomes an override — so a human who edits
    a binding, or moves an ``unresolved`` concept up into ``proposals`` with a source, has it
    applied on resume."""
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict):
        raise ValueError(f"{path}: expected a mapping with a 'proposals' list")
    overrides: dict[str, str] = {}
    for entry in document.get("proposals", []) or []:
        if not isinstance(entry, dict):
            continue
        # WP32: prefer the entry's `key` (the concept's identity); fall back to the bare
        # label for a hand-written or pre-WP32 file, where the appliers resolve it if it is
        # unambiguous.
        ref = entry.get("key") or entry.get("concept")
        table, column = entry.get("table"), entry.get("column")
        if ref and table and column:
            overrides[str(ref)] = f"{table}.{column}"
    return overrides


def _mapping_sources_from_file(path: Path) -> dict[str, list[dict[str, str]]]:
    """Read multi-source key resolutions from an edited ``mappings.review.yml`` (WP10 §2.4).

    A human resolves a multi-candidate business key by adding a ``sources:`` list (each with a
    ``table`` and ``column``) to its proposal entry; on resume each becomes a ``Hub.sources``
    feed. Single-column proposals (no ``sources:``) are handled by :func:`_mappings_from_file`."""
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict):
        return {}
    out: dict[str, list[dict[str, str]]] = {}
    for entry in document.get("proposals", []) or []:
        if not isinstance(entry, dict) or not (entry.get("key") or entry.get("concept")):
            continue
        raw = entry.get("sources")
        if not isinstance(raw, list):
            continue
        feeds = [
            {"table": str(s["table"]), "column": str(s["column"])}
            for s in raw
            if isinstance(s, dict) and s.get("table") and s.get("column")
        ]
        if feeds:
            out[str(entry.get("key") or entry["concept"])] = feeds
    return out


def _build_decision(
    owners: list[str],
    accept: bool,
    mappings: dict[str, str] | None = None,
    mapping_sources: dict[str, list[dict[str, str]]] | None = None,
    resolutions: dict[str, str] | None = None,
    links: dict[str, bool] | None = None,
    bindings: dict[str, StageBinding] | None = None,
    bridges: dict[str, bool] | None = None,
    keys: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    parsed: dict[str, dict[str, str | None]] = {}
    for spec in owners:
        asset, owner = _parse_owner(spec)
        parsed[asset] = owner
    return {
        "owners": parsed,
        "accept": accept,
        "mappings": mappings or {},
        "mapping_sources": mapping_sources or {},
        "resolutions": resolutions or {},
        # WP34: {"<Table>.<Column>": build it / decline it}. Same payload, same appliers, so
        # a flag and an interactive answer cannot mean different things.
        "links": links or {},
        # WP82: {stage: {"relation": R, "columns": {STAGE_COLUMN: column}}} — the stages a human
        # bound at sign-off; plain dicts, so the checkpointer's payload stays JSON.
        "bindings": {stage: b.model_dump() for stage, b in (bindings or {}).items()},
        # WP115: {"<path>": build it / decline it} over the proposed bridge paths — the same
        # applier for the flags, the prompt and the workbench (ADR-0007: ratified, never default).
        "bridges": bridges or {},
        # WP125 (ADR-0021): {"<Table>": {"columns": [...], "reason": str | None}} — the answers
        # to contested hub keys; what is left unanswered takes the declared natural key.
        "keys": keys or {},
    }


def _parse_key_answers(
    key: list[str] | None, key_reason: list[str] | None
) -> dict[str, dict[str, Any]]:
    """``--key "Table=Column[+Column]"`` and ``--key-reason "Table=text"`` as the decision's
    ``keys`` payload (WP125). A reason without its ``--key`` is a usage error: it would be
    recorded for a key nobody chose."""
    answers: dict[str, dict[str, Any]] = {}
    for spec in key or []:
        table, sep, columns = spec.partition("=")
        names = [c.strip() for c in columns.split("+") if c.strip()]
        if not sep or not table.strip() or not names:
            raise ValueError(f"--key expects 'Table=Column[+Column]', got {spec!r}")
        answers[table.strip()] = {"columns": names, "reason": None}
    for spec in key_reason or []:
        table, sep, reason = spec.partition("=")
        if not sep or not table.strip() or not reason.strip():
            raise ValueError(f"--key-reason expects 'Table=text', got {spec!r}")
        if table.strip() not in answers:
            raise ValueError(
                f"--key-reason names {table.strip()!r}, but no --key answers that table"
            )
        answers[table.strip()]["reason"] = reason.strip()
    return answers


def _check_key_answers(state: VaultAgentState, answers: dict[str, dict[str, Any]]) -> list[str]:
    """The refusals of :func:`rules.key_decision.check_key_answer`, as sentences (WP125)."""
    from vault_agent.rules.key_decision import check_key_answer

    errors: list[str] = []
    for table, answer in answers.items():
        error = check_key_answer(state, table, answer["columns"], answer["reason"])
        if error is not None:
            errors.append(error.message)
    return errors


# --- WP12: interactive checkpoint prompt (UI-track stage 1.5) -----------------------------
# Ergonomics over the exact same apply_human_decision path the resume flags drive: the prompt
# may only offer what those flags offer (capability-parity rule), and every answer is routed
# through the existing parse/build/resume functions — no decision semantics live here.
# Prompting goes through an injectable module-level seam so the whole flow is keyless-testable
# without a real TTY.


class _Prompter:
    """The default interactive prompter (rich). Injectable: tests replace ``cli._prompter``."""

    def text(self, console: Console, message: str) -> str:
        return Prompt.ask(message, console=console, default="", show_default=False)

    def confirm(self, console: Console, message: str, *, default: bool = False) -> bool:
        return Confirm.ask(message, console=console, default=default)


_prompter: _Prompter = _Prompter()


def _is_interactive(default: bool | None) -> bool:
    """Resolve the ``--interactive/--no-interactive`` tri-state.

    ``True``/``False`` force the mode; ``None`` (the default) is *auto* — interactive only when
    both stdin and stdout are real TTYs, so CI, pipes, and tests keep the non-interactive path
    (which stays byte-identical to the pre-WP12 behaviour)."""
    if default is not None:
        return default
    return sys.stdin.isatty() and sys.stdout.isatty()


def _has_decision_flags(
    owner: list[str] | None,
    accept: bool,
    mappings: Path | None,
    map_: list[str] | None,
    resolutions: Path | None = None,
    resolve: list[str] | None = None,
    link: list[str] | None = None,
    no_link: list[str] | None = None,
    bind: list[str] | None = None,
    bridge: list[str] | None = None,
    no_bridge: list[str] | None = None,
    key: list[str] | None = None,
) -> bool:
    """True when ``resume`` was given any explicit decision — flags win, no prompt is shown."""
    return (
        bool(owner)
        or accept
        or mappings is not None
        or bool(map_)
        or resolutions is not None
        or bool(resolve)
        or bool(link)
        or bool(no_link)
        or bool(bind)
        or bool(bridge)
        or bool(no_bridge)
        or bool(key)
    )


def _multi_source_unresolved(state: VaultAgentState) -> set[str]:
    """Unresolved concepts that are multi-source business keys (structural — no message text).

    A key whose normalised name is a column in >= 2 declared source tables needs a ``sources:``
    multi-feed resolution, which the prompt cannot express (WP10 §2.4); it is listed with the
    file-based pointer and never prompted (capability-parity rule).

    An unresolved concept is stored by its key (``entity::label``, WP32); the column is the
    label's. The whole key was compared until 2026-11-27, so a concept with an entity never
    counted — it was prompted for one source, and the workbench did not list it."""
    deferred: set[str] = set()
    for concept in state.mappings.unresolved:
        label, _entity = split_concept_key(concept)
        norm = normalize_identifier(label)
        tables = {
            table.table
            for table in state.source_schemas
            if any(normalize_identifier(col) == norm for col in table.column_names)
        }
        if len(tables) >= 2:
            deferred.add(concept)
    return deferred


def _unresolved_evidence(state: VaultAgentState, concept: str) -> str:
    """The mapper's evidence line for an unresolved concept, from its typed flag (display only)."""
    for flag in state.flags:
        if flag.kind == FlagKind.MAPPING_UNRESOLVED and flag.asset == concept:
            return flag.message
    return ""


def _collect_decision(
    console: Console, state: VaultAgentState
) -> tuple[list[str], dict[str, str]]:
    """Walk the actionable checkpoint items, collecting owner specs and mapping overrides.

    Collects strings only and hands them to the existing parsers — no decision semantics. A
    contract with a placeholder owner (matched on ``ContractOwner.PLACEHOLDER_NAME``, never
    message text) is prompted, as is each single-source unresolved mapping; a malformed answer
    re-prompts, an empty answer skips. Multi-source keys are listed with the file pointer."""
    owners: list[str] = []
    for contract in state.artifacts.contracts:
        owner = contract.get("owner") or {}
        if owner.get("name") != ContractOwner.PLACEHOLDER_NAME:
            continue
        name = str(contract.get("name", ""))
        while True:
            answer = _prompter.text(
                console, f"Owner for contract {name!r} (Name <email>, Enter to skip)"
            ).strip()
            if not answer:
                break
            try:
                _parse_owner(f"{name}={answer}")  # validate via the existing parser
            except ValueError as exc:
                console.print(f"[red]{exc}[/red]")
                continue
            owners.append(f"{name}={answer}")
            break

    overrides: dict[str, str] = {}
    deferred = _multi_source_unresolved(state)
    for concept in state.mappings.unresolved:
        if concept in deferred:
            console.print(
                f"  [yellow]{concept}[/yellow]: multi-source key — resolve via "
                "[cyan]resume --mappings[/cyan] (add a sources: list)"
            )
            continue
        evidence = _unresolved_evidence(state, concept)
        if evidence:
            console.print(f"  {concept}: {evidence}")
        while True:
            answer = _prompter.text(
                console, f"Source for {concept!r} (TABLE.COLUMN, Enter to skip)"
            ).strip()
            if not answer:
                break
            if "." not in answer:
                console.print("[red]expected TABLE.COLUMN[/red]")
                continue
            overrides[concept] = answer
            break
    return owners, overrides


def _pending_bridge_groups(state: VaultAgentState) -> dict[str, list[BridgeProposal]]:
    """WP144: the unanswered bridge paths by the decision they belong to, in proposal order."""
    from vault_agent.agents.business_vault_generator import bridge_group

    groups: dict[str, list[BridgeProposal]] = {}
    for proposal in state.bridge_proposals:
        if proposal.ratification_status == "proposed":
            groups.setdefault(bridge_group(proposal.path), []).append(proposal)
    return groups


def _bridge_path_line(state: VaultAgentState | None, path: str) -> str:
    """A proposed path as the terminal lists it — C92 (b): with the note where it enters a hub
    by one role and leaves it by another."""
    from vault_agent.agents.business_vault_generator import bridge_role_note

    note = bridge_role_note(path, state.dv_model) if state is not None else None
    return path + (f"  [dim]— {note}[/dim]" if note else "")


def _bridge_group_title(paths: list[BridgeProposal]) -> str:
    from vault_agent.agents.business_vault_generator import bridge_group_parts

    parts = bridge_group_parts(paths[0].path)
    if parts is None:
        return f"along {paths[0].path}"
    return f"over {parts[0]} and {parts[1]} through {parts[2]}"


def _collect_bridge_decision(console: Console, state: VaultAgentState) -> dict[str, bool]:
    """WP115: walk the proposed bridges, asking build/decline — default *no*, and the answer
    recorded either way, because a bridge is Business Vault logic the human ratifies (ADR-0007);
    the confirm that follows (`--accept`) would decline the unanswered ones. WP144: one question
    per group (the link pair and the hub they share), and on *yes* which of its paths — they
    differ in their ends. Parity with ``--bridge`` / ``--no-bridge``: the answers are per path,
    the same handles to the same applier."""
    answers: dict[str, bool] = {}
    groups = _pending_bridge_groups(state)
    if groups:
        console.print(
            f"\n[bold yellow]{len(groups)} bridge(s) proposed[/bold yellow] from links that "
            "cite the same requirement around a shared hub:"
        )
    for paths in groups.values():
        title = _bridge_group_title(paths)
        console.print(f"  [yellow]{title}[/yellow]")
        for line in paths[0].evidence:
            console.print(f"    [dim]{line}[/dim]")
        for number, proposal in enumerate(paths, start=1):
            console.print(f"    {number}. {_bridge_path_line(state, proposal.path)}")
        chosen: BridgeProposal | None = None
        if _prompter.confirm(console, f"Build a bridge {title}?", default=False):
            chosen = paths[0]
            while len(paths) > 1:
                answer = _prompter.text(
                    console, f"Which path (1–{len(paths)}; Enter for 1)"
                ).strip()
                if not answer:
                    break
                if answer.isdigit() and 1 <= int(answer) <= len(paths):
                    chosen = paths[int(answer) - 1]
                    break
                console.print(f"[red]a number from 1 to {len(paths)}[/red]")
        for proposal in paths:
            answers[proposal.path] = proposal is chosen
    return answers


# C91 (c): said once where an alias is typed — the check sees that the relation has the column,
# never what it means. The workbench's bindings section carries the same sentence.
ALIAS_CAUTION = (
    "An alias must name a column of the same meaning as the stage column — the hub's key under "
    "another name. An id where the hub is keyed on a number is accepted, builds, and joins no hub "
    "row; only the build's link-key tests (models/raw_vault/link_keys.yml) then warn. Where the "
    "relation carries only an id, leave the stage unbound: the remedy is the foreign key, "
    "declared in the source schema or inferred and allowed at the resolution checkpoint."
)


def _collect_binding_decision(
    console: Console, state: VaultAgentState
) -> dict[str, StageBinding]:
    """WP82: walk the stages no rule could bind, collecting what ``resume --bind`` takes.

    Capability parity with the flag, as :func:`_collect_decision`: the answer is parsed by the
    flag's parser and checked by the flag's check, so the prompt cannot bind what the flag could
    not. A refused answer is asked again with the refusal in the question; Enter skips the stage
    (it stays inferred, as the review queue says)."""
    answers: dict[str, StageBinding] = {}
    for n, pending in enumerate(pending_stage_bindings(state)):
        if n == 0:
            console.print(f"  [dim]{ALIAS_CAUTION}[/dim]", soft_wrap=True)
        stage = pending["stage"]
        why = (
            f"{pending['tried']} was refused: it lacks a column the stage hashes"
            if pending["reason"] == "rejected" else f"binding {pending['reason']}"
        )
        console.print(
            f"  [yellow]{stage}[/yellow] reads [red]{pending['reads']}[/red] ({why}); "
            f"the relation must carry: {', '.join(pending['expected_columns'])}"
        )
        question = (
            f"Relation for stage {stage!r} (RELATION, or RELATION(STAGE_COLUMN=column, …), "
            "Enter to skip)"
        )
        complaint = ""
        while True:
            answer = _prompter.text(console, f"{complaint}{question}").strip()
            if not answer:
                break
            try:
                _stage, binding = parse_bind(f"{stage}={answer}")
            except ValueError as exc:
                complaint = f"[red]{exc}[/red]\n"
                continue
            errors = check_stage_bindings(state, {stage: binding})
            if errors:
                complaint = "[red]" + "; ".join(errors) + "[/red]\n"
                continue
            answers[stage] = binding
            break
    return answers


def _interactive_checkpoint(
    console: Console, out: Path, thread_id: str, state: VaultAgentState, trace: bool = True
) -> VaultAgentState:
    """Answer a checkpoint in the terminal, then resume the same thread in-process.

    **Returns the state as of the last resume**, which the caller must use: the resumes here
    revise ``modeling_attempts`` and ``validation_report``, and ``_state_from_result`` builds a
    NEW state object rather than mutating the caller's. Returning ``None`` was harmless while
    sign-off was the only pause — a paused state there already carried the validator's final
    verdict — but WP29 pauses BEFORE the modeler, so the caller's copy says
    ``modeling_attempts == 0`` and ``passed == False`` no matter how the run ended, and
    :func:`_exit_unvalidated` would exempt it and report success for a model that never
    validated (review of PR #16).

    Two checkpoints reach this. At the WP29 resolution checkpoint (before modelling) it
    collects resolutions; at the sign-off checkpoint it collects owners/mappings and shows any
    (interactively-unfixable) validation errors. Either way it gates on a confirm that mirrors
    ``--accept`` exactly, assembles the decision via the existing ``_build_decision`` and
    resumes via ``_resume_pipeline``. On decline / skip-all / Ctrl-C it leaves the checkpoint
    intact — ``pending.json`` and the checkpointer thread survive and the flag-based ``resume``
    still works — and prints the resume instructions.

    The loop is load-bearing since WP29's second checkpoint: answering the resolution pause
    carries the run on to the sign-off pause, and both are answered in the one session."""
    while True:
        at_resolution = _paused_at_resolution(state)
        owners: list[str]
        overrides: dict[str, str]
        resolutions: dict[str, str]
        links: dict[str, bool]
        bindings: dict[str, StageBinding]
        bridges: dict[str, bool]
        keys: dict[str, dict[str, Any]] = {}
        try:
            if at_resolution:
                owners, overrides, bindings, bridges = [], {}, {}, {}
                resolutions = _collect_resolution_decision(console, state)
                links = _collect_link_decision(console, state)
                keys = _collect_key_decision(console, state)  # WP125
                confirm = "Ratify the remaining proposal(s) as shown and build the model?"
            else:
                owners, overrides = _collect_decision(console, state)
                bindings = _collect_binding_decision(console, state)  # WP82
                bridges = _collect_bridge_decision(console, state)  # WP115
                resolutions, links = {}, {}
                confirm = "Accept and finalize?"
                for issue in state.validation_report.issues:
                    if issue.severity == "error":
                        console.print(
                            f"[red]validation error[/red] {issue.code}: {issue.message}"
                        )
            if not _prompter.confirm(console, confirm, default=False):
                _report_paused(console, out, state=state)
                return state
        except KeyboardInterrupt:
            console.print("\n[yellow]Aborted — checkpoint kept.[/yellow]")
            _report_paused(console, out, state=state)
            return state

        decision = _build_decision(
            owners, True, overrides, {}, resolutions, links, bindings, bridges=bridges,
            keys=keys,
        )
        # C87: the prompt may have waited for minutes — another process may be at the thread.
        if (busy := _at_work(out)) is not None:
            _refuse_at_work(console, out, busy)
        # C82, follow-up: the answers typed here, as the flags that say the same.
        _record_terminal_resume(
            out, phase="resolution" if at_resolution else "signoff",
            owner=owners, accept=True,
            map_=[f"{concept}={target}" for concept, target in overrides.items()],
            resolve=[f"{concept}={answer}" for concept, answer in resolutions.items()],
            link=[k for k, build in links.items() if build],
            no_link=[k for k, build in links.items() if not build],
            bind=[format_bind(stage, binding) for stage, binding in bindings.items()],
            bridge=[path for path, build in bridges.items() if build],
            no_bridge=[path for path, build in bridges.items() if not build],
            key=[f"{table}={'+'.join(a['columns'])}" for table, a in keys.items()],
            key_reason=[f"{table}={a['reason']}" for table, a in keys.items() if a.get("reason")],
            trace=trace,
        )
        _mark_answering(out)  # C85: from here the thread is being worked on
        try:
            state, paused = asyncio.run(_resume_pipeline(out, thread_id, decision, trace))
        except Exception:
            _unmark_answering(out)  # as in `_resume_paused`
            raise
        _print_summary(console, state)
        counts = write_outputs(state, out)
        _report_written(console, counts, out)
        if not paused:
            _clear_pending(out)
            console.print("\n[bold green]Checkpoint cleared — run finalized.[/bold green]")
            return state
        # Paused again — the resolution checkpoint handing over to sign-off, in the normal
        # case. Loop with the new state and answer that one too.
        _unmark_answering(out)  # C85: the next checkpoint is there, its outputs are written


def _subtype_note(proposal: ResolutionProposal, state: VaultAgentState) -> str:
    """WP38: what accepting a same-as does when the schema declares the join — no hub."""
    if state.existing_model is None or not state.source_schemas:
        return ""
    from vault_agent.subtype_feed import subtype_feed

    feed = subtype_feed(proposal, state.existing_model, state.source_schemas)
    if feed is None:
        return ""
    t = feed.translation
    also = (
        f" (also {', '.join(name for name, _ in feed.referencing)})" if feed.referencing else ""
    )
    return (
        f"; a subtype feed — accepted, {feed.table} gets no hub and its satellites on "
        f"{feed.hub} join {t.natural_key_label} through {t.through_table}{also}"
    )


def _collect_resolution_decision(
    console: Console, state: VaultAgentState
) -> dict[str, str]:
    """Walk the pending entity resolutions, collecting per-concept answers (WP29).

    Capability-parity with the flags, like :func:`_collect_decision`: it collects the same
    strings ``resume --resolve "<concept>=<answer>"`` takes and hands them to the same
    ``_build_decision`` → ``apply_resolution_decision`` path — no decision semantics here. An
    empty answer leaves the proposal as proposed, which the following confirm then ratifies;
    the way to REJECT a proposed merge is to answer ``NEW``, and the prompt says so."""
    answers: dict[str, str] = {}
    for proposal in pending_resolution_decisions(state.resolutions):
        label, entity = split_concept_key(proposal.concept)
        origin = f" (from {entity})" if entity else ""
        claim = (
            f"equivalent to {proposal.same_as!r} but keyed differently"
            if proposal.resolution == RESOLUTION_SAME_AS
            else f"IS the existing {proposal.resolution!r}"
        ) + _subtype_note(proposal, state)
        console.print(
            f"  [yellow]{label}[/yellow]{origin}: proposed {claim} "
            f"[dim]({proposal.category}, confidence {proposal.confidence:.2f})[/dim]"
        )
        for line in proposal.evidence:
            console.print(f"    [dim]{line}[/dim]")
        answer = _prompter.text(
            console,
            f"Decision for {label!r} (a construct name, or NEW to reject the merge, "
            "Enter to keep as proposed)",
        ).strip()
        if answer:
            answers[proposal.concept] = answer
    return answers


def _collect_link_decision(console: Console, state: VaultAgentState) -> dict[str, bool]:
    """Walk the pending link proposals, collecting a build/decline answer each (WP34 §3.3).

    Capability-parity with ``--link`` / ``--no-link``, the same rule
    :func:`_collect_resolution_decision` follows: this collects the same handles the flags
    take and hands them to the same ``_build_decision`` → ``apply_link_decision`` path. No
    decision semantics live here.

    The default is deliberately *build it*. A proposal exists only because the source's own
    catalogue declares the foreign key and an existing hub is keyed on its target — declining
    is the exception, and the confirm that follows ratifies whatever was left untouched
    exactly as ``--accept`` does. The evidence is printed first so the answer is informed:
    which declaration was read, which hub it points at, and whether staging will have to
    rename a column."""
    answers: dict[str, bool] = {}
    for proposal in pending_link_decisions(state.link_proposals):
        key = proposal_key(proposal)
        target = _link_target(proposal)
        console.print(
            f"  [yellow]{key}[/yellow] → link to [cyan]{target}[/cyan] "
            f"[dim]({_link_category_note(proposal)})[/dim]"
        )
        for line in proposal.evidence:
            console.print(f"    [dim]{line}[/dim]")
        # WP99 (ADR-0018 §4): an inferred proposal defaults to *no*, and its answer is recorded
        # either way — the confirm that follows (`--accept`) would decline it otherwise.
        inferred = (
            isinstance(proposal, LinkProposal | KeyLicense) and proposal.provenance == "inferred"
        )
        question = (
            f"Allow the key license {key!r}" if isinstance(proposal, KeyLicense)
            else f"Build the link for {key!r}"
        ) + (" (inferred from data, not declared)?" if inferred else "?")
        answer = _prompter.confirm(console, question, default=not inferred)
        if inferred:
            answers[key] = answer
        elif not answer:
            answers[key] = False
    return answers


def _print_pending_key(console: Console, decision: KeyDecision) -> None:
    """One contested hub key with its evidence (WP125) — shared by the pause report and the
    prompt, so both show the same thing."""
    console.print(
        f"  [yellow]{decision.table}[/yellow] → key [cyan]{'+'.join(decision.columns)}[/cyan] "
        f"[dim](the declared natural key; primary key {'+'.join(decision.primary_key)})[/dim]"
    )
    for line in decision.evidence:
        console.print(f"    [dim]{line}[/dim]")


def _collect_key_decision(
    console: Console, state: VaultAgentState
) -> dict[str, dict[str, Any]]:
    """Walk the contested hub keys, collecting a named answer where the human gives one (WP125).

    Capability-parity with ``--key`` / ``--key-reason``: the same strings, the same check, the
    same ``_build_decision`` → ``apply_key_decision`` path. Enter keeps the default — the
    declared natural key — which the confirm that follows records. A refused answer is said
    and dropped, so the default stands; nothing here can produce the technical key without a
    reason."""
    from vault_agent.rules.key_decision import check_key_answer, pending_key_decisions

    answers: dict[str, dict[str, Any]] = {}
    for decision in pending_key_decisions(state):
        _print_pending_key(console, decision)
        answer = _prompter.text(
            console,
            f"Key for {decision.table!r} (Column or Column+Column; Enter keeps "
            f"{'+'.join(decision.columns)})",
        ).strip()
        if not answer:
            continue
        columns = [c.strip() for c in answer.split("+") if c.strip()]
        reason: str | None = None
        error = check_key_answer(state, decision.table, columns, None)
        if error is not None and error.code == "reason_required":
            console.print(f"    [yellow]{error.message}[/yellow]")
            reason = _prompter.text(console, f"Reason for {decision.table!r}").strip() or None
            error = check_key_answer(state, decision.table, columns, reason)
        if error is not None:
            console.print(
                f"    [red]{error.message}[/red] — not applied; "
                f"{'+'.join(decision.columns)} stands"
            )
            continue
        answers[decision.table] = {"columns": columns, "reason": reason}
    return answers


async def _paused_state(out: Path, thread_id: str) -> VaultAgentState:
    """Load an interrupted run's state from its checkpoint (for a flag-less interactive resume)."""
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    async with AsyncSqliteSaver.from_conn_string(_checkpoint_db(out)) as saver:
        saver.serde = _checkpoint_serde()
        compiled = build_graph().compile(checkpointer=saver)
        return await _state_from_checkpoint(compiled, config)


def _has_constructs(model: DVModel) -> bool:
    return bool(model.hubs or model.links or model.satellites)


def _construct_count(model: DVModel) -> int:
    return len(model.hubs) + len(model.links) + len(model.satellites)


def _route_line() -> str:
    settings = _settings_or_none()
    return settings.route_description() if settings is not None else "unknown (settings not loaded)"


def _link_target(proposal: LinkProposal | RelationshipLinkProposal | KeyLicense) -> str:
    if isinstance(proposal, LinkProposal):
        return proposal.target_hub
    if isinstance(proposal, KeyLicense):
        return f"{proposal.references_table} (no hub yet)"
    return f"{len(proposal.participations)} hubs"


def _link_category_note(proposal: LinkProposal | RelationshipLinkProposal | KeyLicense) -> str:
    """The category note, prefixed with the provenance when the key was inferred from data
    (WP99): every surface that shows a proposal — the prompt, the workbench, the console — must
    show that before the decision (ADR-0018)."""
    note = _category_note(proposal)
    if isinstance(proposal, LinkProposal | KeyLicense) and proposal.provenance == "inferred":
        return f"inferred from data, not declared — {note}"
    return note


def _category_note(proposal: LinkProposal | RelationshipLinkProposal | KeyLicense) -> str:
    """The category, and for a translation the join it implies — the reviewer must see that
    this link is reached through another relation, not by renaming a column (ADR-0013 §3).
    A relationship-table proposal (WP37) lists its participations and the condition."""
    if isinstance(proposal, KeyLicense):
        return (
            f"{proposal.category}: {proposal.source_table}.{proposal.source_column} → "
            f"{proposal.references_table}.{proposal.references_column}, no hub yet — licenses a "
            f"translation or alias for what the modeler builds from {proposal.source_table}; "
            f"builds nothing"
        )
    if isinstance(proposal, RelationshipLinkProposal):
        parts = ", ".join(
            p.target_hub if p.target_hub else f"({p.references_table}, pending)"
            for p in proposal.participations
        )
        return (
            f"relationship table → link {parts} — applies only if "
            f"{proposal.source_table} gets no hub of its own"
        )
    t = proposal.translation
    if t is None:
        return proposal.category
    through = f"{t.through_schema}.{t.through_table}" if t.through_schema else t.through_table
    return (
        f"{proposal.category}: {t.referencing_column} → {t.natural_key_label} "
        f"through {through}"
    )


def _print_summary(console: Console, state: VaultAgentState) -> None:
    model = state.dv_model
    report = state.validation_report
    verdict = "[bold green]PASSED[/bold green]" if report.passed else "[bold red]FAILED[/bold red]"
    n_schemas = len(state.source_schemas)
    grounding = f"on ({n_schemas} source table(s))" if n_schemas else "off"
    prior = state.existing_model
    mode = (
        f"extension ({_construct_count(prior)} existing construct(s))"
        if prior is not None
        else "greenfield"
    )
    console.print(
        f"  mode:          {mode}\n"
        f"  platform:      {state.target_platform}\n"
        f"  llm route:     {_route_line()}\n"
        f"  requirements:  {len(state.requirements)}\n"
        f"  business keys: {len(state.business_keys)}\n"
        f"  grounding:     {grounding}\n"
        f"  model:         {len(model.hubs)} hubs, {len(model.links)} links, "
        f"{len(model.satellites)} satellites\n"
        f"  dbt models:    {len(state.artifacts.dbt_models)} raw vault + "
        f"{len(state.artifacts.staging_models)} staging"
        + (f" + {len(state.artifacts.business_vault_models)} business vault"
           if state.artifacts.business_vault_models else "") + "\n"
        f"  contracts:     {len(state.artifacts.contracts)}\n"
        f"  validation:    {verdict} ({len(report.issues)} issue(s))"
    )
    _print_checkpoint(console, assemble_review_queue(state))


def _print_checkpoint(console: Console, queue: HumanReviewQueue) -> None:
    """Render the human-in-the-loop checkpoint, grouped blocking-first."""
    if not queue.items:
        return
    colour = "red" if queue.requires_signoff else "yellow"
    console.print(
        f"\n[bold]Human-in-the-loop checkpoint[/bold] — "
        f"[bold {colour}]{status_line(queue)}[/bold {colour}]:"
    )
    current_role: str | None = None
    for role, kind, group in review_queue_layout(queue):
        if role != current_role:
            console.print(f"  [bold]{ROLE_HEADINGS[role]}[/bold]")
            current_role = role
        console.print(f"    [bold]{KIND_HEADINGS[kind]}[/bold]")
        for item in group:
            detail = f" — {item.detail}" if item.detail else ""
            console.print(f"      - {item.summary}{detail}")


def _report_written(console: Console, counts: dict[str, int], out: Path) -> None:
    console.print(
        f"\n[bold]Wrote[/bold] {counts['models']} raw-vault model(s), "
        f"{counts['staging']} staging model(s), "
        + (f"{counts['business_vault']} business-vault model(s), "
           if counts.get('business_vault') else "")
        + f"{counts['scaffolding']} scaffolding "
        f"file(s), {counts['contracts']} contract(s), {counts['adrs']} ADR(s), "
        f"{counts['metadata']} metadata file(s), {counts['review_items']} review "
        f"item(s), and [cyan]report.html[/cyan] to [cyan]{out}/[/cyan]"
    )


def _report_paused(
    console: Console, out: Path, write: bool = True, state: VaultAgentState | None = None
) -> None:
    """Print how to answer the checkpoint — in terms of what actually blocks it.

    WP25 made the validation-error blocker reachable, and for it there is no owner to
    assign: telling the human to pass ``--owner`` would send them looking for an asset that
    does not exist. When no contract is waiting for an owner, the instructions name the two
    decisions that DO apply. Without a state (or with owners pending) the message is
    byte-identical to the pre-WP25 one.

    Since WP29 a run can also pause BEFORE modelling, where none of the above applies: that
    pause is reported by :func:`_report_paused_at_resolution` instead."""
    if state is not None and _paused_at_resolution(state):
        _report_paused_at_resolution(console, out, state)
        if not write:
            console.print(_NO_WRITE_RESUME_NOTE)
        return
    no_owner_to_assign = state is not None and not any(
        item.kind == "contract_owner" for item in assemble_review_queue(state).items
    )
    bridge_groups = _pending_bridge_groups(state) if state is not None else {}
    if bridge_groups:  # WP115: decisions, declined unless answered; WP144: one per link pair
        console.print(
            f"\n[bold yellow]{len(bridge_groups)} bridge(s) proposed[/bold yellow] "
            "(two links citing one requirement around a shared hub) — unanswered at --accept "
            "every path is declined:"
        )
        for paths in bridge_groups.values():
            console.print(f"  [yellow]{_bridge_group_title(paths)}[/yellow]")
            for proposal in paths:
                console.print(f"    {_bridge_path_line(state, proposal.path)}")
        console.print(
            f"  [cyan]vault-agent resume --out {out} --bridge \"<path>\"[/cyan]   (build one)\n"
            f"  [cyan]vault-agent resume --out {out} --no-bridge \"<path>\"[/cyan]  (decline one)"
        )
    if no_owner_to_assign:
        console.print(
            "\n[bold yellow]Paused at the human-in-the-loop checkpoint.[/bold yellow] "
            "Nothing here can be fixed by assigning an owner — decide on the model:\n"
            f"  [cyan]vault-agent resume --out {out} --accept[/cyan]   "
            "(keep it, errors and all — for diagnosis)\n"
            f"  [cyan]vault-agent resume --out {out} --discard[/cyan]  "
            "(throw the run away and start over)"
        )
    else:
        console.print(
            "\n[bold yellow]Paused at the human-in-the-loop checkpoint.[/bold yellow] "
            "Assign the contract owner(s) above and resume:\n"
            f"  [cyan]vault-agent resume --out {out} "
            '--owner "<asset>=<Name> <<email>>"[/cyan]\n'
            "  (repeat --owner per asset; add --accept to proceed once owners are set)"
        )
    if not write:
        # The pause was reached under --no-write, but resume defaults to writing: say so,
        # rather than letting the next command surprise the user with artifacts (WP21 §2.7).
        console.print(_NO_WRITE_RESUME_NOTE)


# WP21 §2.7, shared by both pause reports so the two cannot drift apart.
_NO_WRITE_RESUME_NOTE = (
    "  [dim]note: this run used --no-write; the resume above WILL write artifacts "
    "unless you pass --no-write again[/dim]"
)


def _paused_at_resolution(state: VaultAgentState) -> bool:
    """True when this pause is the WP29 resolution checkpoint, not the sign-off one.

    Both clauses are typed state, and together they are exact. ``modeling_attempts == 0`` says
    the modeler has not run, which is true only between the resolver and the modeler; the
    pending-decision clause says something is actually waiting there. At the sign-off
    checkpoint the first clause is false, and a resolution pause cannot reach sign-off
    undecided because the node re-executes and would simply pause again.

    WP34: link proposals pause the SAME node, and a run can pause for them with no
    resolution pending at all — the resolver answering only NEW/unresolved while the source
    declares foreign keys is the ordinary case, not an edge one. Without this clause such a
    pause was misread as sign-off, and the terminal asked for owners and mappings at a point
    where the model does not yet exist."""
    return state.modeling_attempts == 0 and bool(
        pending_resolution_decisions(state.resolutions)
        or pending_link_decisions(state.link_proposals)
        or pending_key_decisions(state)  # WP125: a contested hub key pauses the same node
    )


def _report_paused_at_resolution(
    console: Console, out: Path, state: VaultAgentState
) -> None:
    """Print the pending merges/same-as candidates and the three ways to answer them.

    Naming the concepts here matters more than at sign-off: this decision changes what gets
    BUILT, and the alternative to reading them is opening a YAML file to find out what the run
    is waiting for."""
    pending = pending_resolution_decisions(state.resolutions)
    links = pending_link_decisions(state.link_proposals)
    if pending:
        console.print(
            f"\n[bold yellow]Paused before modelling — {len(pending)} entity resolution(s) "
            f"need a decision.[/bold yellow] Each one says a concept the new source introduces "
            f"IS something the existing vault already holds:"
        )
    for proposal in pending:
        label, entity = split_concept_key(proposal.concept)
        origin = f" (from {entity})" if entity else ""
        target = (
            f"equivalent to [cyan]{proposal.same_as}[/cyan] but keyed differently"
            if proposal.resolution == RESOLUTION_SAME_AS
            else f"IS the existing [cyan]{proposal.resolution}[/cyan]"
        ) + _subtype_note(proposal, state)
        console.print(
            f"  [yellow]{label}[/yellow]{origin}: {target} "
            f"[dim]({proposal.category}, confidence {proposal.confidence:.2f})[/dim]"
        )
    # WP34: a run can pause here for links alone, so this section stands on its own rather
    # than hanging off the resolution one.
    if links:
        console.print(
            f"\n[bold yellow]{len(links)} link(s) proposed from the source's own declared "
            f"foreign keys.[/bold yellow] Each one relates what you are adding to a hub the "
            f"vault already has:"
        )
        for link_proposal in links:
            target = _link_target(link_proposal)
            console.print(
                f"  [yellow]{proposal_key(link_proposal)}[/yellow] → link to "
                f"[cyan]{target}[/cyan] "
                f"[dim]({_link_category_note(link_proposal)})[/dim]"
            )
    # WP125 (ADR-0021): the contested hub keys — a technical primary key against a declared
    # natural key the requirements did not choose. Their own section: a run can pause for them
    # alone.
    keys = pending_key_decisions(state)
    if keys:
        console.print(
            f"\n[bold yellow]{len(keys)} hub key(s) are contested.[/bold yellow] Each table "
            f"declares a natural key the requirements did not name first; unanswered, the hub "
            f"is keyed on the natural key shown:"
        )
        for key_decision in keys:
            _print_pending_key(console, key_decision)
        console.print(
            f"\n  [cyan]vault-agent resume --out {out} --key \"<Table>=<Column>\"[/cyan]   "
            "(key one hub otherwise; the technical primary key needs "
            "--key-reason \"<Table>=<why>\")"
        )
    console.print(
        "\n  [cyan]vault-agent resume --out "
        f"{out} --resolve \"<concept>=<construct>\"[/cyan]  (decide one; repeat per concept)\n"
        f"  [cyan]vault-agent resume --out {out} --resolutions "
        f"{out}/resolutions.review.yml[/cyan]  (edit the file, then ratify it)\n"
        f"  [cyan]vault-agent resume --out {out} --link \"<Table>.<Column>\"[/cyan]   "
        "(build one proposed link; --no-link declines it)\n"
        f"  [cyan]vault-agent resume --out {out} --accept[/cyan]   "
        "(ratify all of the above as proposed)"
    )


def _exit_unvalidated(console: Console, state: VaultAgentState, out: Path) -> None:
    """Exit 3 when the run ends carrying a model that did not validate (WP25 §2.2).

    Called at every point where a CLI invocation ENDS — finalized or paused. The
    discriminator is ``validation_report.passed``, not paused-ness: a pause for an
    unassigned contract owner is a normal outcome and keeps exit 0, while a run whose model
    never validated must not report success even after a human accepted it, because the
    artifacts on disk still carry the known errors. Exit 1 stays "the pipeline failed", 2
    stays Click's usage error, so 3 is unambiguous for a wrapper script.

    A run paused at the WP29 resolution checkpoint is exempt: it stopped BEFORE the modeler
    ever ran, so ``validation_report.passed`` is still its ``False`` default and there is no
    model that could have failed. Discriminated on ``modeling_attempts``, which is 0 on
    exactly that path and non-zero everywhere else this function is reached."""
    if state.validation_report.passed or state.modeling_attempts == 0:
        return
    errors = sum(1 for issue in state.validation_report.issues if issue.severity == "error")
    console.print(
        f"\n[bold red]The model did not validate[/bold red] after "
        f"{MAX_MODELING_ATTEMPTS} modeling attempt(s): {errors} validation error(s) remain. "
        f"They are listed in the review queue and in [cyan]{out}/report.html[/cyan]. These "
        f"artifacts are for diagnosis and remediation — not for deployment."
    )
    raise typer.Exit(code=EXIT_NOT_VALIDATED)


def _report_crashed(console: Console, out: Path) -> None:
    """What a crashed run leaves behind, and the two ways forward (WP17 §2.2).

    Silent unless a crashed pointer actually exists: a failure before the checkpointer opened
    (a bad input path, say) leaves nothing to resume, and promising recovery there would be a
    lie the user would waste a command discovering."""
    try:
        pending = _read_pending(out)
    except (OSError, ValueError):
        return
    if pending is None or _pending_phase(pending) != PENDING_CRASHED:
        return
    console.print(
        f"\n[yellow]The work completed before the failure is checkpointed[/yellow] and any "
        f"artifacts produced so far were written to [cyan]{out}/[/cyan]. Continue where it "
        f"stopped, or throw it away:\n"
        f"  [cyan]vault-agent resume --out {out}[/cyan]\n"
        f"  [cyan]vault-agent resume --out {out} --discard[/cyan]"
    )


@app.command()
def run(
    input_doc: Annotated[
        Path,
        typer.Argument(exists=True, readable=True, dir_okay=False,
                       help="Requirements document (.md, .txt, .pdf, or .docx)."),
    ],
    out: Annotated[
        Path,
        typer.Option(
            "--out", "-o",
            help="Output directory for generated artifacts (one unfinished run per directory).",
        ),
    ] = Path("output"),
    source_schema: Annotated[
        Path | None,
        typer.Option(
            "--source-schema", "-s", exists=True, dir_okay=False,
            help="Optional declared source schema (YAML/JSON) to ground keys/attributes against.",
        ),
    ] = None,
    profiling: Annotated[
        Path | None,
        typer.Option(
            "--profiling", exists=True, dir_okay=False,
            help="Optional profiling-evidence file (YAML/JSON) for the WP9 source mapper.",
        ),
    ] = None,
    existing: Annotated[
        Path | None,
        typer.Option(
            "--existing", "-e", exists=True,
            help="Extend a previously generated vault: its output directory (or its "
                 "metadata/dv_model.yml). Without this, the run is greenfield.",
        ),
    ] = None,
    target_platform: Annotated[
        TargetPlatform,
        typer.Option(
            "--target-platform",
            help="Warehouse the generated dbt project is aimed at: seed column types and "
                 "the README's profile hint. The vault SQL itself is platform-neutral "
                 "(AutomateDV dispatches per adapter).",
        ),
    ] = DEFAULT_TARGET_PLATFORM,
    primary_model: Annotated[
        str | None,
        typer.Option(
            "--primary-model",
            help="WP113: the model id for the lighter agents, over PRIMARY_MODEL in .env; "
                 "recorded in the run's pending pointer so resume uses the same.",
        ),
    ] = None,
    heavy_model: Annotated[
        str | None,
        typer.Option("--heavy-model", help="WP113: the modeler's model id, over HEAVY_MODEL."),
    ] = None,
    anthropic_base_url: Annotated[
        str | None,
        typer.Option(
            "--anthropic-base-url",
            help="WP113: an Anthropic-compatible endpoint for this run, over ANTHROPIC_BASE_URL.",
        ),
    ] = None,
    naming_profile: Annotated[
        Path | None,
        typer.Option(
            "--naming-profile", exists=True, dir_okay=False,
            help="WP114: a YAML naming profile (staging_prefix, hashkey_suffix, hashdiff_suffix, "
                 "load_datetime, record_source, applied_dts, technical_case) the generated names "
                 "follow; default the house style. An extension adopts its vault's profile and "
                 "refuses a different one.",
        ),
    ] = None,
    write: Annotated[
        bool,
        typer.Option(
            "--write/--no-write",
            help="Write ARTIFACTS to disk (run state — checkpoint, pending, trace — is "
                 "always written, or the run could not be resumed).",
        ),
    ] = True,
    trace: Annotated[
        bool,
        typer.Option(
            "--trace/--no-trace",
            help="Write the run's LLM transcript to .vault-agent/traces/ (default: on).",
        ),
    ] = True,
    interactive: Annotated[
        bool | None,
        typer.Option(
            "--interactive/--no-interactive",
            help="Answer the checkpoint in the terminal (default: auto — on when a TTY).",
        ),
    ] = None,
    pit: Annotated[
        bool,
        typer.Option(
            "--pit/--no-pit",
            help="Generate a point-in-time table per hub with two or more descriptive satellites "
                 "(Business Vault, ADR-0016); needs --as-of-start and --as-of-end.",
        ),
    ] = False,
    as_of_start: Annotated[
        datetime | None,
        typer.Option("--as-of-start", formats=["%Y-%m-%d"],
                     help="First as-of date of the PIT spine (inclusive, YYYY-MM-DD)."),
    ] = None,
    as_of_end: Annotated[
        datetime | None,
        typer.Option("--as-of-end", formats=["%Y-%m-%d"],
                     help="End of the PIT spine (exclusive, YYYY-MM-DD)."),
    ] = None,
    as_of_grain: Annotated[
        str, typer.Option("--as-of-grain", help="Spine grain: day (default) or month."),
    ] = "day",
    bridge: Annotated[
        list[str] | None,
        typer.Option(
            "--bridge",
            help="Generate a bridge along a path 'hub,link,hub[,link,hub…]' (a role as "
                 "'hub:role'; WP115, ADR-0016); repeatable; needs the as-of bounds.",
        ),
    ] = None,
    track_deliveries: Annotated[
        bool | None,
        typer.Option(
            "--track-deliveries/--no-track-deliveries",
            help="Generate a tracking table per satellite (AutomateDV's xts: which load "
                 "delivered which key) and a last-seen view per hub or link (ADR-0022). "
                 "Default: off; an extension keeps the choice of the vault it extends.",
        ),
    ] = None,
) -> None:
    """Run the full pipeline on a requirements document and write the artifacts."""
    console = Console()
    try:
        business_vault = BusinessVaultOptions(
            pit=pit,
            bridges=list(bridge or []),  # WP115
            as_of_start=as_of_start.date() if as_of_start else None,
            as_of_end=as_of_end.date() if as_of_end else None,
            as_of_grain=as_of_grain,  # type: ignore[arg-type]  # pydantic validates the literal
            track_deliveries=(  # C59: the flag, else the extended vault's choice
                track_deliveries if track_deliveries is not None
                else (load_existing_delivery_tracking(existing) if existing else False)
            ),
        )
    except ValidationError as exc:
        console.print(
            "[bold red]--pit and --bridge need --as-of-start and --as-of-end (YYYY-MM-DD, start "
            f"before end) and --as-of-grain day|month:[/bold red] {exc.errors()[0]['msg']}"
        )
        raise typer.Exit(code=2) from exc
    console.print(f"[bold]Running Vault-Agent pipeline[/bold] on {input_doc} …\n")
    try:
        schemas = load_source_schemas(source_schema) if source_schema else []
        profiles = load_profiling(profiling) if profiling else {}
        # WP23: brownfield mode. A malformed/pre-WP23 --existing is an attributable message
        # here, before any LLM token is spent — same reasoning as the other input loaders.
        prior_model = load_existing_model(existing) if existing else None
        carried = load_existing_catalogue(existing) if existing else []  # WP74
        bindings = load_carried_bindings(existing) if existing else {}  # WP77
        aliases = load_carried_aliases(existing) if existing else {}  # WP82
        declined = load_declined_bridges(existing) if existing else []  # WP122
        naming = _choose_naming(naming_profile, existing)  # WP114
    except (ValueError, OSError) as exc:
        console.print(f"[bold red]Could not load an input file:[/bold red] {exc}")
        raise typer.Exit(code=1) from exc
    llm = LLMOptions(  # WP113: the run's own route, recorded with the run
        primary_model=primary_model, heavy_model=heavy_model, anthropic_base_url=anthropic_base_url,
    )
    try:
        state, paused, thread_id = asyncio.run(
            _run_pipeline(
                input_doc, out, schemas, profiles, trace, write, prior_model,
                str(existing) if existing else None,
                target_platform=target_platform,
                carried_schemas=carried,
                carried_bindings=bindings,
                business_vault=business_vault,
                carried_aliases=aliases,
                llm=llm,  # WP113
                naming=naming,  # WP114
                declined_bridges=declined,  # WP122
            )
        )
    except Exception as exc:  # noqa: BLE001 - surface any runtime failure cleanly to the CLI
        # The run's checkpointed work is NOT lost: _run_pipeline's rescue already recorded a
        # crashed pending pointer and wrote the artifacts-so-far (WP17 §2.2).
        console.print(f"[bold red]Pipeline failed:[/bold red] {exc}")
        _report_crashed(console, out)
        if _DEBUG:
            raise  # --debug: full traceback on top of the recovery instructions
        raise typer.Exit(code=1) from exc

    _print_summary(console, state)

    if write:
        counts = write_outputs(state, out)
        _report_written(console, counts, out)
    else:
        console.print("\n[dim]--no-write: nothing written to disk.[/dim]")

    if paused:
        # Run state (checkpoint, pending pointer, trace) is not an artifact and is written
        # even under --no-write (WP21 §2.7): a paused run that could not be resumed would be
        # strictly worse than useless.
        _write_pending(out, thread_id, input_doc, llm=llm)
        # WP12: answer the checkpoint in-terminal when interactive (needs write, since the
        # in-process resume finalises to disk); otherwise print today's resume instructions.
        if write and _is_interactive(interactive):
            state = _interactive_checkpoint(console, out, thread_id, state, trace)
        else:
            _report_paused(console, out, write, state)
    else:
        _clear_pending(out)

    # Last statement on every path. The validator is the only writer of the report and no node
    # after it revises the verdict — but the STATE OBJECT is replaced by every resume, so this
    # must read the one the interactive checkpoint returned, not the one it was given. Before
    # WP29 the distinction did not bite: the only pause was sign-off, past the validator, so a
    # stale copy already carried the final verdict. A resolution pause is before the modeler.
    _exit_unvalidated(console, state, out)


def _resume_paused(
    console: Console,
    out: Path,
    pending: dict[str, str],
    *,
    owner: list[str] | None,
    accept: bool,
    mappings: Path | None,
    map_: list[str] | None,
    trace: bool,
    interactive: bool | None,
    write: bool = True,
    resolutions: Path | None = None,
    resolve: list[str] | None = None,
    link: list[str] | None = None,
    no_link: list[str] | None = None,
    bind: list[str] | None = None,
    bridge: list[str] | None = None,
    no_bridge: list[str] | None = None,
    key: list[str] | None = None,
    key_reason: list[str] | None = None,
) -> None:
    """Answer the HITL checkpoint of a paused run — the flag path and the WP12 prompt.

    Shared by ``resume`` on a paused pending file and by ``resume`` on a CRASHED one that
    reached the checkpoint after being continued: the capability-parity rule (WP12) says the
    two must offer exactly the same ways to decide, which they only do if it is one code
    path."""
    thread_id = pending["thread_id"]
    input_doc = Path(pending.get("input", "unknown"))

    # WP12: with no decision flags and a TTY, drive the checkpoint interactively — load the
    # paused state from its checkpoint, then prompt + resume in-process. Flags win (no prompt),
    # and a non-TTY keeps today's flag-based path byte-identical.
    if (
        not _has_decision_flags(
            owner, accept, mappings, map_, resolutions, resolve, link, no_link, bind,
            bridge, no_bridge, key,
        )
        and write
        and _is_interactive(interactive)
    ):
        try:
            state = asyncio.run(_paused_state(out, thread_id))
        except Exception as exc:  # noqa: BLE001 - surface any runtime failure cleanly
            if _DEBUG:
                raise
            console.print(f"[bold red]Resume failed:[/bold red] {exc}")
            raise typer.Exit(code=1) from exc
        console.print(f"[bold]Resuming[/bold] paused run in [cyan]{out}/[/cyan] (interactive) …\n")
        _print_checkpoint(console, assemble_review_queue(state))
        state = _interactive_checkpoint(console, out, thread_id, state, trace)
        _exit_unvalidated(console, state, out)
        return

    try:
        overrides = _mappings_from_file(mappings) if mappings else {}
        for spec in map_ or []:
            concept, target = _parse_map(spec)
            overrides[concept] = target
        multi = _mapping_sources_from_file(mappings) if mappings else {}
        ratified = _resolutions_from_file(resolutions) if resolutions else {}
        for spec in resolve or []:
            concept, answer = _parse_resolve(spec)
            ratified[concept] = answer
        # WP34: an explicit --no-link wins over --link for the same proposal, because a
        # deliberate refusal must never be overridden by a bulk answer given earlier.
        link_answers: dict[str, bool] = {spec: True for spec in link or []}
        link_answers.update({spec: False for spec in no_link or []})
        # WP82: a binding is checked against the paused state before anything resumes — a
        # relation that lacks a hashed column is refused here, named, not silently left inferred.
        bindings = dict(parse_bind(spec) for spec in bind or [])
        if bindings:
            errors = check_stage_bindings(asyncio.run(_paused_state(out, thread_id)), bindings)
            if errors:
                raise ValueError("cannot bind:\n  " + "\n  ".join(errors))
        # WP115: as for links, an explicit --no-bridge wins over --bridge for the same path.
        bridge_answers: dict[str, bool] = {spec: True for spec in bridge or []}
        bridge_answers.update({spec: False for spec in no_bridge or []})
        # WP125: a key answer is checked against the paused state before anything resumes —
        # an unknown table or column, or the technical key without its reason, is refused here.
        key_answers = _parse_key_answers(key, key_reason)
        if key_answers:
            errors = _check_key_answers(asyncio.run(_paused_state(out, thread_id)), key_answers)
            if errors:
                raise ValueError("cannot key:\n  " + "\n  ".join(errors))
        decision = _build_decision(
            owner or [], accept, overrides, multi, ratified, link_answers, bindings,
            bridges=bridge_answers, keys=key_answers,
        )
    except (ValueError, OSError) as exc:
        console.print(f"[bold red]{exc}[/bold red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[bold]Resuming[/bold] paused run in [cyan]{out}/[/cyan] …\n")
    if (out / WORKBENCH_RUN_FILE).is_file():  # C82, follow-up: the command, once it is valid
        _record_terminal_resume(
            out, phase=_paused_phase(out, thread_id),
            owner=owner, accept=accept, mappings=mappings, map_=map_, resolutions=resolutions,
            resolve=resolve, link=link, no_link=no_link, bind=bind, bridge=bridge,
            no_bridge=no_bridge, key=key, key_reason=key_reason, trace=trace,
            interactive=interactive, write=write,
        )
    _mark_answering(out)  # C85: from here the thread is being worked on
    try:
        state, paused = asyncio.run(
            _resume_pipeline(out, thread_id, decision, trace, input_doc, write)
        )
    except Exception as exc:  # noqa: BLE001 - surface any runtime failure cleanly to the CLI
        # C85: a crash's pointer is written anew and carries no mark; a failure before the
        # graph ran (no agents, no database) leaves the checkpoint as it was — unmarked again.
        _unmark_answering(out)
        console.print(f"[bold red]Resume failed:[/bold red] {exc}")
        _report_crashed(console, out)
        if _DEBUG:
            raise  # --debug: full traceback on top of the recovery instructions
        raise typer.Exit(code=1) from exc

    _print_summary(console, state)
    if write:
        counts = write_outputs(state, out)
        _report_written(console, counts, out)
    else:
        console.print("\n[dim]--no-write: nothing written to disk.[/dim]")

    if paused:
        # C85: only now — the checkpoint a reader finds next has its outputs on disk.
        _unmark_answering(out)
        _report_paused(console, out, write, state)
    else:
        # Finalised: the run state goes regardless of --no-write — it governs artifacts, and
        # a finished run has nothing left to resume (the thread is already pruned).
        _clear_pending(out)
        console.print("\n[bold green]Checkpoint cleared — run finalized.[/bold green]")

    # Accepting at the checkpoint does not make an invalid model valid (WP25 §2.2).
    _exit_unvalidated(console, state, out)


@app.command()
def ui(
    root: Annotated[
        Path, typer.Option("--root", help="Folder holding the workbench's projects.")
    ] = Path("workbench"),
    port: Annotated[int, typer.Option("--port", help="Port on 127.0.0.1.")] = 8765,
) -> None:
    """Serve the workbench API locally (WP66, ADR-0014): projects, runs, checkpoint, graphs."""
    import uvicorn

    from vault_agent.ui.app import create_app

    uvicorn.run(create_app(root), host="127.0.0.1", port=port)


@app.command()
def resume(
    out: Annotated[
        Path,
        typer.Option(
            "--out", "-o",
            help="Output directory of the paused or crashed run (one unfinished run each).",
        ),
    ] = Path("output"),
    owner: Annotated[
        list[str] | None,
        typer.Option("--owner", help="Assign a contract owner: 'asset=Name <email>'."),
    ] = None,
    accept: Annotated[
        bool, typer.Option("--accept/--no-accept", help="Accept and proceed past the checkpoint."),
    ] = False,
    mappings: Annotated[
        Path | None,
        typer.Option("--mappings", help="Edited mappings.review.yml to ratify (WP9)."),
    ] = None,
    map_: Annotated[
        list[str] | None,
        typer.Option("--map", help="Override one mapping: 'concept=TABLE.COLUMN' (WP9)."),
    ] = None,
    resolutions: Annotated[
        Path | None,
        typer.Option("--resolutions", help="Edited resolutions.review.yml to ratify (WP29)."),
    ] = None,
    resolve: Annotated[
        list[str] | None,
        typer.Option(
            "--resolve",
            help="Ratify one entity resolution: 'concept=hub_name' (or =NEW) (WP29).",
        ),
    ] = None,
    link: Annotated[
        list[str] | None,
        typer.Option(
            "--link",
            help="Build a proposed link: 'Table.Column' (WP34).",
        ),
    ] = None,
    no_link: Annotated[
        list[str] | None,
        typer.Option(
            "--no-link",
            help="Decline a proposed link: 'Table.Column' (WP34).",
        ),
    ] = None,
    bind: Annotated[
        list[str] | None,
        typer.Option(
            "--bind",
            help="Bind a staging model no rule could: 'STAGE=RELATION' or "
                 "'STAGE=RELATION(STAGE_COLUMN=column, …)' (WP82).",
        ),
    ] = None,
    bridge: Annotated[
        list[str] | None,
        typer.Option(
            "--bridge",
            help="Build a proposed bridge (or name one): 'hub,link,hub[,link,hub…]' (WP115).",
        ),
    ] = None,
    no_bridge: Annotated[
        list[str] | None,
        typer.Option(
            "--no-bridge",
            help="Decline a proposed bridge: its path (WP115).",
        ),
    ] = None,
    key: Annotated[
        list[str] | None,
        typer.Option(
            "--key",
            help="Key a hub whose key is contested: 'Table=Column' or 'Table=Column+Column' "
                 "(WP125); unanswered, it takes the declared natural key.",
        ),
    ] = None,
    key_reason: Annotated[
        list[str] | None,
        typer.Option(
            "--key-reason",
            help="Why a --key answer is the technical primary key, or columns the source does "
                 "not declare unique: 'Table=reason' (WP125); recorded in the ADR.",
        ),
    ] = None,
    trace: Annotated[
        bool,
        typer.Option(
            "--trace/--no-trace",
            help="Append the resume's LLM transcript to the run's trace (default: on).",
        ),
    ] = True,
    interactive: Annotated[
        bool | None,
        typer.Option(
            "--interactive/--no-interactive",
            help="Answer the checkpoint in the terminal (default: auto — on when a TTY).",
        ),
    ] = None,
    write: Annotated[
        bool,
        typer.Option(
            "--write/--no-write",
            help="Write ARTIFACTS to disk (run state — checkpoint, pending, trace — is "
                 "always written); repeat --no-write to keep a --no-write run dry.",
        ),
    ] = True,
    discard: Annotated[
        bool,
        typer.Option(
            "--discard",
            help="Throw the unfinished run away: delete its checkpoint thread and pending file.",
        ),
    ] = False,
) -> None:
    """Continue an unfinished run: paused at the checkpoint, or crashed mid-pipeline."""
    console = Console()
    try:
        pending = _read_pending(out)
    except (OSError, ValueError) as exc:
        # The pointer exists but is unusable — say which file and why, and offer the two ways
        # out. A raw traceback here would be the product's fault, not the user's (WP27 §2.3).
        # NOT offering --discard here on purpose: it reads the same pointer and would fail
        # with the same message. Deleting the file by hand is the only way through.
        console.print(
            f"[bold red]Cannot read the unfinished-run pointer:[/bold red] {exc}\n"
            f"  Repair that file, or delete it to abandon the run (its checkpoint thread "
            f"is then pruned by the next [cyan]vault-agent run[/cyan] into [cyan]{out}/[/cyan])."
        )
        raise typer.Exit(code=1) from exc
    if pending is None:
        console.print(f"[bold red]No unfinished run found[/bold red] under [cyan]{out}/[/cyan].")
        raise typer.Exit(code=1)
    thread_id = pending["thread_id"]
    phase = _pending_phase(pending)
    # C87: `resume` reads the mark too. A process at work keeps this command out — the discard
    # as well; a mark whose process is gone on a paused pointer is a run stopped at work.
    mark = _answering(pending)
    if mark is not None and not _answerer_gone(mark):
        _refuse_at_work(console, out, mark)
    stopped = mark if mark is not None and phase == PENDING_PAUSED else None

    if discard:
        # The escape hatch for a run not worth continuing (a deterministic failure, an input
        # that was wrong in the first place): drop the thread AND the pointer, and say so.
        _record_terminal_resume(out, extra=("--discard",))  # C82, follow-up
        asyncio.run(_discard_pending(out, thread_id))
        console.print(
            f"[bold]Discarded[/bold] the {phase} run (thread {thread_id}) in "
            f"[cyan]{out}/[/cyan]: checkpoint thread and pending.json deleted. Artifacts "
            f"already written are untouched."
        )
        return

    flagged = _has_decision_flags(
        owner, accept, mappings, map_, resolutions, resolve, link, no_link, bind,
        bridge, no_bridge, key,
    )
    if phase == PENDING_CRASHED or stopped is not None:
        if stopped is not None:
            # C87: the thread holds whatever the stopped process had done — the decision it
            # applied, perhaps a step or two — and waits at no checkpoint anyone has seen. An
            # answer given to such a thread continues it and is dropped (measured on the
            # installed LangGraph, 2026-11-28); so the run is continued, as a crashed one is,
            # and an answer given with this command is said not to be applied.
            console.print(
                f"[bold]Continuing[/bold] the run in [cyan]{out}/[/cyan]: {_marked_by(stopped)} "
                f"that was answering it (process {stopped['pid']}, since {stopped['since']}) "
                f"ended before the run reached its next checkpoint …"
            )
            if flagged:
                console.print(
                    "[yellow]The answer given with this command is not applied[/yellow]: it "
                    "was written for a checkpoint the run is no longer at. Answer the one the "
                    "run reaches."
                )
            console.print()
        else:
            error = pending.get("error", "unknown error")
            console.print(
                f"[bold]Continuing[/bold] crashed run in [cyan]{out}/[/cyan] "
                f"(it failed with: {error}) …\n"
            )
        # C82, follow-up: the continue — listed once, also where the workbench announced it
        _record_terminal_resume(out, continues=True, trace=trace, write=write)
        _mark_answering(out)  # C85: the thread is being worked on
        try:
            state, paused = asyncio.run(
                _continue_pipeline(
                    out, thread_id, trace, Path(pending.get("input", "unknown")), write
                )
            )
        except Exception as exc:  # noqa: BLE001 - surface any runtime failure cleanly
            _unmark_answering(out)  # C85: as in `_resume_paused`
            # The rescue already refreshed the crashed pending file with THIS error, so the
            # thread stays continuable; a deterministic failure simply repeats until the human
            # fixes the cause or discards the run.
            again = " again" if phase == PENDING_CRASHED else ""
            console.print(f"[bold red]The run failed{again}:[/bold red] {exc}")
            _report_crashed(console, out)
            if _DEBUG:
                raise
            raise typer.Exit(code=1) from exc

        _print_summary(console, state)
        if write:
            counts = write_outputs(state, out)
            _report_written(console, counts, out)
        else:
            console.print("\n[dim]--no-write: nothing written to disk.[/dim]")
        if not paused:
            _clear_pending(out)
            console.print("\n[bold green]Checkpoint cleared — run finalized.[/bold green]")
            _exit_unvalidated(console, state, out)
            return
        # The continued run reached the HITL checkpoint: it is a paused run from here on.
        # Record that first (so a hard kill right here still leaves a resumable pointer),
        # then handle the checkpoint exactly as `run` does — decision flags apply
        # immediately, a TTY prompts, a pipe prints the instructions. What must NOT happen
        # is deciding for the human: they have not seen this checkpoint yet.
        # The pointer is written anew: paused, without the mark of this continue (C85), and
        # with the models the run started with — they were dropped here until 2026-11-28, and
        # the answer that followed ran on the default models and endpoint.
        input_path = Path(pending.get("input", "unknown"))
        _write_pending(out, thread_id, input_path, llm=_pending_llm(pending))
        pending = {"thread_id": thread_id, "input": str(input_path)}
        # C87: after a stopped answer the flags of this command are never applied (said above).
        if stopped is not None or not flagged:
            if not flagged and write and _is_interactive(interactive):
                state = _interactive_checkpoint(console, out, thread_id, state, trace)
            else:
                _report_paused(console, out, write, state)
            _exit_unvalidated(console, state, out)
            return

    _resume_paused(
        console, out, pending,
        owner=owner, accept=accept, mappings=mappings, map_=map_,
        resolutions=resolutions, resolve=resolve, link=link, no_link=no_link, bind=bind,
        bridge=bridge, no_bridge=no_bridge,  # WP115
        key=key, key_reason=key_reason,  # WP125
        trace=trace, interactive=interactive, write=write,
    )


@app.command("draft-requirements")
def draft_requirements_command(
    source_schema: Annotated[
        Path,
        typer.Option("--source-schema", "-s", help="The declared source schema (the file `run "
                     "--source-schema` reads; `source-schema` writes it from a catalogue)."),
    ],
    out: Annotated[
        Path, typer.Option("--out", "-o", help="The requirements document to write."),
    ] = Path("requirements.md"),
    area: Annotated[
        str | None,
        typer.Option("--area", help="The subject area named in the title (default: the one "
                     "schema the tables share, else 'source')."),
    ] = None,
    technical: Annotated[
        list[str] | None,
        typer.Option("--technical", help="A column stated once per entity as technical, never "
                     "as an attribute (repeat); columns of a GUID type are technical anyway."),
    ] = None,
) -> None:
    """Draft a requirements document from the declared source schema (WP117, ADR-0019).

    Deterministic, no model call: tables, what identifies each, what each records, how they
    refer to one another — in the catalogue's words and nothing else. The document is marked
    as an unreviewed draft; correct it, set `status: reviewed` in its header, then `run` takes
    it as any document (an unreviewed one is flagged in the review queue, never refused)."""
    from datetime import date as _date

    from vault_agent.draft_requirements import draft_document

    console = Console()
    try:
        tables = load_source_schemas(source_schema)
    except (ValueError, OSError, yaml.YAMLError) as exc:
        console.print(
            f"[bold red]Cannot read the source schema {source_schema}:[/bold red] {exc}"
        )
        raise typer.Exit(code=1) from exc
    if not tables:
        console.print(f"[bold red]No tables in {source_schema}[/bold red] — nothing to draft.")
        raise typer.Exit(code=1)
    schemas = {t.schema_name for t in tables if t.schema_name}
    chosen_area = area or (schemas.pop() if len(schemas) == 1 else "source")
    text = draft_document(
        tables, chosen_area, source=str(source_schema), date=_date.today().isoformat(),
        technical=tuple(technical or ()),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    console.print(
        f"[bold]Drafted[/bold] {text.count('- **REQ-')} requirement(s) for {len(tables)} "
        f"table(s) into [cyan]{out}[/cyan] — status [yellow]unreviewed[/yellow]: correct it, set "
        f"`status: reviewed` in its header, then [cyan]vault-agent run {out} --source-schema "
        f"{source_schema}[/cyan]."
    )


@app.command("source-schema")
def source_schema_command(
    schema: Annotated[
        list[str] | None,
        typer.Option("--schema", "-s", help="A schema of the source database to read (repeat)."),
    ] = None,
    out: Annotated[
        Path, typer.Option("--out", "-o", help="The declared source schema file to write."),
    ] = Path("source_schema.yml"),
    url: Annotated[
        str | None,
        typer.Option(
            "--url",
            help="SQLAlchemy URL of the source database (dialect+driver://user:pass@host/db); "
                 f"default: ${SOURCE_URL_ENV}, where a password belongs.",
        ),
    ] = None,
    views: Annotated[
        bool, typer.Option("--views/--no-views", help="Read views as well as tables."),
    ] = False,
) -> None:
    """Read the declared source schema from the source system's catalogue (WP96, C27 stage 1).

    Metadata only — tables, columns with type and nullability, comments, primary and unique
    keys, foreign keys — transcribed into the file `run --source-schema` reads. No row is read.
    The driver for the dialect is yours to install (manual 6.1)."""
    console = Console()
    _require_catalogue_extra(console)
    from vault_agent.source_schema_reader import (
        SourceDriverMissingError,
        SourceError,
        UnknownSchemasError,
        hidden_url,
        produce_source_schema,
    )

    source_url = url or source_url_from_environment()
    if not source_url:
        console.print(
            f"[bold red]No source database:[/bold red] pass --url or set {SOURCE_URL_ENV}."
        )
        raise typer.Exit(code=2)
    try:
        produced = produce_source_schema(source_url, schema, views=views)
    except UnknownSchemasError as exc:
        _print_unknown_schemas(console, exc)
        raise typer.Exit(code=2) from exc
    except SourceDriverMissingError as exc:
        _print_source_error(console, exc, f"The driver for {exc.url} is not installed:",
                            f"{exc.module} — install it into this environment (manual 6.1).")
        raise typer.Exit(code=1) from exc
    except SourceError as exc:
        _print_source_error(console, exc)
        raise typer.Exit(code=1) from exc
    for warning in produced.warnings:
        print(warning, file=sys.stderr)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(produced.text, encoding="utf-8")
    console.print(
        f"[bold]{out}[/bold]: {produced.tables} tables, {produced.columns} columns "
        f"({produced.comments} with a comment), {produced.foreign_keys} foreign keys — from "
        f"{hidden_url(source_url)}, schemas {', '.join(schema or [])}."
    )


def _print_unknown_schemas(console: Console, exc: Any) -> None:
    """The schema refusal as the commands always printed it (WP96/WP98)."""
    what, _, sees = str(exc).partition(". This connection sees: ")
    console.print(f"[bold red]{what}.[/bold red] This connection sees: {sees}")


def _require_catalogue_extra(console: Console) -> None:
    """The three commands that read a source database need SQLAlchemy, the `catalogue` extra;
    every other command runs without it. Asked before the readers are imported, so a wheel
    installed without the extra gets this line, not a traceback (2026-12-14)."""
    if importlib.util.find_spec("sqlalchemy") is None:
        console.print(
            "[bold red]This command needs the `catalogue` extra (SQLAlchemy):[/bold red] "
            "pip install 'vault-agent\\[catalogue]', or uv sync --extra catalogue in a checkout "
            "(manual 4)."
        )
        raise typer.Exit(code=1)


def _print_source_error(
    console: Console, exc: Any, head: str | None = None, tail: str | None = None
) -> None:
    """A producer's refusal in the commands' red-head form; the message is already free of
    the password (`without_password`)."""
    if head is None:
        verb_and_url, _, detail = str(exc).partition(": ")
        console.print(f"[bold red]{verb_and_url}:[/bold red] {detail}")
        return
    console.print(f"[bold red]{head}[/bold red] {tail}")


@app.command("infer-keys")
def infer_keys_command(
    source_schema: Annotated[
        Path,
        typer.Option(
            "--source-schema", "-s", exists=True, dir_okay=False,
            help="The declared source schema file whose tables are read from the database.",
        ),
    ],
    out: Annotated[
        Path, typer.Option("--out", "-o", help="The schema file to write, inferences attached."),
    ] = Path("source_schema.yml"),
    url: Annotated[
        str | None,
        typer.Option(
            "--url",
            help="SQLAlchemy URL of the source database (dialect+driver://user:pass@host/db); "
                 f"default: ${SOURCE_URL_ENV}, where a password belongs.",
        ),
    ] = None,
    candidates: Annotated[
        str,
        typer.Option(
            "--candidates",
            help="Which column pairs the inclusion check tries: `name` (the same name, a name "
                 "ending in the key's, or the key table's name plus ID) or `type` (every pair "
                 "of the same type family — complete, expensive, noisy).",
        ),
    ] = "name",
) -> None:
    """Infer keys from the data of the tables a declared schema names (WP99, C27 stage 3,
    ADR-0018): unique columns, and inclusion dependencies — written beside the declared keys
    under `inferred_keys`, never inside them.

    This command reads rows. The proposer reads the inferences as proposals with provenance
    `inferred`; `--accept` declines them, `--link Table.Column` builds one. Manual 6.1, 7."""
    console = Console()
    _require_catalogue_extra(console)
    from vault_agent.key_inference import (
        CANDIDATE_TIERS,
        produce_inferred_keys,
        schema_file_header,
        warn_on_stderr,
    )
    from vault_agent.source_schema_reader import (
        SourceDriverMissingError,
        SourceError,
        hidden_url,
    )

    source_url = url or source_url_from_environment()
    if not source_url:
        console.print(
            f"[bold red]No source database:[/bold red] pass --url or set {SOURCE_URL_ENV}."
        )
        raise typer.Exit(code=2)
    if candidates not in CANDIDATE_TIERS:
        console.print(
            f"[bold red]Unknown candidate tier {candidates!r}.[/bold red] "
            f"Known: {', '.join(CANDIDATE_TIERS)}."
        )
        raise typer.Exit(code=2)
    try:
        tables = load_source_schemas(source_schema)
    except ValueError as exc:
        console.print(f"[bold red]Cannot read {source_schema}:[/bold red] {exc}")
        raise typer.Exit(code=2) from exc
    try:
        produced = produce_inferred_keys(
            source_url, tables, schema_file_header(source_schema.read_text(encoding="utf-8")),
            candidates=candidates, warn=warn_on_stderr,
        )
    except SourceDriverMissingError as exc:
        _print_source_error(console, exc, f"The driver for {exc.url} is not installed:",
                            f"{exc.module} — install it into this environment (manual 6.1).")
        raise typer.Exit(code=1) from exc
    except SourceError as exc:
        _print_source_error(console, exc)
        raise typer.Exit(code=1) from exc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(produced.text, encoding="utf-8")
    console.print(
        f"[bold]{out}[/bold]: {produced.tables_read} of {produced.tables} tables read, "
        f"{produced.unique} inferred unique keys, {produced.foreign} inferred foreign keys "
        f"(candidates: {candidates}) — from "
        f"{hidden_url(source_url)}. An inference, not a declaration: the checkpoint asks."
    )


@app.command("profile")
def profile_command(
    schema: Annotated[
        list[str] | None,
        typer.Option("--schema", "-s", help="A schema of the source database to profile (repeat)."),
    ] = None,
    table: Annotated[
        list[str] | None,
        typer.Option(
            "--table", "-t",
            help="Narrow to these tables (repeat; `Schema.Table` or a bare name in the schemas).",
        ),
    ] = None,
    out: Annotated[
        Path, typer.Option("--out", "-o", help="The profiling file to write (`run --profiling`)."),
    ] = Path("profiling.yml"),
    url: Annotated[
        str | None,
        typer.Option(
            "--url",
            help="SQLAlchemy URL of the source database (dialect+driver://user:pass@host/db); "
                 f"default: ${SOURCE_URL_ENV}, where a password belongs.",
        ),
    ] = None,
    check: Annotated[
        list[str] | None,
        typer.Option(
            "--check", "-c",
            help="A check beyond the counts (repeat): range, lengths, patterns, examples; "
                 "`all`, or `none` for counts only. Default: range, lengths, patterns.",
        ),
    ] = None,
    sample: Annotated[
        int,
        typer.Option("--sample", help="Rows sampled for shapes and examples (never the counts)."),
    ] = 10_000,
    examples: Annotated[
        int,
        typer.Option(
            "--examples",
            help="Example values per column — the one check that writes a character column's "
                 "values; 0 (the default) writes none.",
        ),
    ] = 0,
) -> None:
    """Profile the tables of the source database into the file `run --profiling` reads (WP98,
    C27 stage 2 — ADR-0008 #4's explicitly invoked, read-only, scoped step).

    This command reads rows; the pipeline never does. Counts, null and distinct ratios are exact
    over all rows; `range` (numeric and temporal columns only), `lengths` and `patterns` (character
    columns) are selectable; `--examples` is off by default. A column the database refuses is
    omitted and named, never zeroed. The driver for the dialect is yours to install (manual 6.1);
    the data boundary is manual 10.7."""
    console = Console()
    _require_catalogue_extra(console)
    from vault_agent.profiler import (
        UnknownChecksError,
        UnknownTablesError,
        _stderr,
        produce_profiling,
    )
    from vault_agent.source_schema_reader import (
        SourceDriverMissingError,
        SourceError,
        UnknownSchemasError,
        hidden_url,
    )

    source_url = url or source_url_from_environment()
    if not source_url:
        console.print(
            f"[bold red]No source database:[/bold red] pass --url or set {SOURCE_URL_ENV}."
        )
        raise typer.Exit(code=2)
    try:
        produced = produce_profiling(
            source_url, schema, table, checks=check, sample=sample, examples=examples,
            warn=_stderr,
        )
    except (UnknownChecksError, UnknownTablesError) as exc:
        head, _, tail = str(exc).partition(". ")
        console.print(f"[bold red]{head}.[/bold red] {tail}")
        raise typer.Exit(code=2) from exc
    except UnknownSchemasError as exc:
        _print_unknown_schemas(console, exc)
        raise typer.Exit(code=2) from exc
    except SourceDriverMissingError as exc:
        _print_source_error(console, exc, f"The driver for {exc.url} is not installed:",
                            f"{exc.module} — install it into this environment (manual 6.1).")
        raise typer.Exit(code=1) from exc
    except SourceError as exc:
        _print_source_error(console, exc)
        raise typer.Exit(code=1) from exc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(produced.text, encoding="utf-8")
    tables_word = "table" if produced.tables == 1 else "tables"
    console.print(
        f"[bold]{out}[/bold]: {produced.tables} {tables_word}, {produced.columns} columns, "
        f"{produced.rows} rows counted; checks {', '.join(produced.checks) or 'none'} — from "
        f"{hidden_url(source_url)}, schemas {', '.join(schema or [])}."
    )


if __name__ == "__main__":
    app()
