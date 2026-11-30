"""C82, follow-up — `vault-agent resume` records its own command in a workbench's run folder.
The workbench followed a run answered in a terminal (C82) but could not know the command: the
run's list of CLI equivalents ended before it and no longer replayed the run. Where the folder
holds a workbench's `run.json`, `resume` now adds what it is about to do — the flags as given,
or, for answers typed at the prompt, the flags that say the same — to `cli_equivalents`, to
`terminal_commands` and, for a checkpoint's answer, to `checkpoints`. A folder without the
record gets nothing. Keyless: the CLI tests' stub agents, the CLI through its runner."""
from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.test_c82_workbench_follows_terminal import _OWNER, _paused_run, _terminal
from tests.test_cli import _sqlite_stub_agents
from tests.test_wp71_resolution_checkpoint import LICENSE_KEY, _agents_with_a_pending_license
from vault_agent import cli
from vault_agent.graph import build_graph
from vault_agent.state import VaultAgentState
from vault_agent.ui.app import create_app


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    return tmp_path / "projects"


def _record(run: dict[str, Any]) -> dict[str, Any]:
    text = (Path(run["out_dir"]) / "run.json").read_text(encoding="utf-8")
    return dict(json.loads(text))


def _resume(run: dict[str, Any], *flags: str) -> str:
    return shlex.join(["vault-agent", "resume", "--out", run["out_dir"], *flags])


# ── the flags as given ────────────────────────────────────────────────────────────────────
def test_a_sign_off_answered_by_flags_is_in_the_runs_record(root: Path) -> None:
    client = TestClient(create_app(root))
    run = _paused_run(client)

    assert _terminal("--out", run["out_dir"], "--owner", _OWNER, "--no-trace").exit_code == 0

    command = _resume(run, "--owner", _OWNER, "--no-trace")
    record = _record(run)
    assert record["cli_equivalents"] == [*run["cli_equivalents"], command]
    [written] = record["terminal_commands"]
    assert written["command"] == command and written["at"]
    assert record["checkpoints"] == [{"phase": "signoff", "command": command}]
    # the workbench takes the status over and keeps what the terminal wrote
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "finished"
    assert meta["cli_equivalents"] == [*run["cli_equivalents"], command]
    assert meta["terminal_commands"] == [written]


def test_both_checkpoints_are_listed_in_the_order_they_were_answered(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)

    assert _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept").exit_code == 0
    done = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                       json={"accept": True, "owners": {"customer": "Jane <j@example.com>"}})
    assert done.status_code == 200 and done.json()["status"] == "finished"

    first = _resume(run, "--no-link", LICENSE_KEY, "--accept")
    meta = done.json()
    assert meta["cli_equivalents"][1] == first and len(meta["cli_equivalents"]) == 3
    assert [c["phase"] for c in meta["checkpoints"]] == ["resolution", "signoff"]
    assert meta["checkpoints"][0]["command"] == first
    assert [t["command"] for t in meta["terminal_commands"]] == [first]   # the workbench's is not


def test_a_discard_is_recorded_and_is_no_checkpoint_answer(root: Path) -> None:
    client = TestClient(create_app(root))
    run = _paused_run(client)

    assert _terminal("--out", run["out_dir"], "--discard", "--owner", _OWNER).exit_code == 0

    record = _record(run)
    assert record["cli_equivalents"][-1] == _resume(run, "--discard")
    assert [t["command"] for t in record["terminal_commands"]] == [_resume(run, "--discard")]
    assert "checkpoints" not in record
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "discarded"


def test_a_continue_the_workbench_announced_is_not_listed_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing() -> dict[str, object]:
        stubs = _sqlite_stub_agents(block_signoff=True)

        async def fail(state: VaultAgentState) -> VaultAgentState:
            raise RuntimeError("the ADR author fell over")

        stubs["adr_author"].run = fail  # type: ignore[attr-defined]
        return stubs

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(failing()))  # type: ignore[arg-type]
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    assert _terminal("--out", run["out_dir"], "--owner", _OWNER).exit_code == 1
    # the workbench notices the crash and lists the command that continues the run
    crashed = client.get(f"/api/runs/{run['id']}").json()
    assert crashed["status"] == "crashed"
    assert crashed["cli_equivalents"][1:] == [_resume(run, "--owner", _OWNER), _resume(run)]

    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    assert _terminal("--out", run["out_dir"]).exit_code == 0

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "finished"
    assert meta["cli_equivalents"] == crashed["cli_equivalents"]         # not a second time
    assert [t["command"] for t in meta["terminal_commands"]] == [
        _resume(run, "--owner", _OWNER), _resume(run)]


def test_a_relative_out_is_written_as_the_record_names_the_folder(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(root))
    run = _paused_run(client)
    monkeypatch.chdir(Path(run["out_dir"]).parent)

    assert _terminal("--out", Path(run["out_dir"]).name, "--owner", _OWNER).exit_code == 0

    assert _record(run)["cli_equivalents"][-1] == _resume(run, "--owner", _OWNER)


# ── answers typed at the prompt ───────────────────────────────────────────────────────────
class _Typing:
    """Stands for the terminal's prompt: one owner typed, every other question left empty."""

    def __init__(self, confirm: bool) -> None:
        self._texts = ["Jane Doe <jane@example.com>"]
        self._confirm = confirm

    def text(self, console: object, message: str) -> str:
        return self._texts.pop(0) if self._texts else ""

    def confirm(self, console: object, message: str, *, default: bool = False) -> bool:
        return self._confirm


def test_answers_typed_at_the_prompt_are_recorded_as_the_flags_that_say_the_same(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(root))
    run = _paused_run(client)
    monkeypatch.setattr(cli, "_prompter", _Typing(confirm=True))

    typed = _terminal("--out", run["out_dir"], "--interactive")
    assert typed.exit_code == 0, typed.output

    command = _resume(run, "--owner", _OWNER, "--accept")
    record = _record(run)
    assert record["cli_equivalents"][-1] == command
    assert record["checkpoints"] == [{"phase": "signoff", "command": command}]
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "finished"
    # and the recorded command is one the CLI takes: it parses to the same decision
    replay = CliRunner().invoke(cli.app, shlex.split(command)[1:])
    assert "No unfinished run found" in replay.output   # parsed, and the run is finished


def test_a_prompt_left_without_an_answer_records_nothing(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = _paused_run(TestClient(create_app(root)))
    before = _record(run)
    monkeypatch.setattr(cli, "_prompter", _Typing(confirm=False))

    assert _terminal("--out", run["out_dir"], "--interactive").exit_code == 0

    assert _record(run) == before


# ── what is not recorded ──────────────────────────────────────────────────────────────────
def test_a_refused_command_records_nothing(root: Path) -> None:
    run = _paused_run(TestClient(create_app(root)))
    before = _record(run)

    refused = _terminal("--out", run["out_dir"], "--owner", "no equals sign")
    assert refused.exit_code == 1

    assert _record(run) == before


def test_a_folder_without_the_record_gets_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    doc = tmp_path / "req.md"
    doc.write_text("# Requirements\n", encoding="utf-8")
    out = tmp_path / "out"
    assert CliRunner().invoke(cli.app, ["run", str(doc), "--out", str(out)]).exit_code == 0

    assert _terminal("--out", str(out), "--owner", _OWNER).exit_code == 0

    assert not (out / "run.json").exists()


def test_a_record_that_cannot_be_read_is_left_alone_and_the_run_goes_on(root: Path) -> None:
    run = _paused_run(TestClient(create_app(root)))
    record = Path(run["out_dir"]) / "run.json"
    record.write_text("{ not json", encoding="utf-8")

    done = _terminal("--out", run["out_dir"], "--owner", _OWNER)

    assert done.exit_code == 0 and "run finalized" in done.output
    assert record.read_text(encoding="utf-8") == "{ not json"


# ── the command line itself ───────────────────────────────────────────────────────────────
def test_every_flag_of_resume_has_its_place_in_the_recorded_command() -> None:
    command = cli._resume_command(
        "runs/x", owner=["customer=Jane <j@example.com>"], accept=True,
        mappings=Path("/tmp/m.yml"), map_=["customer id=Customer.CustomerID"],
        resolutions=Path("/tmp/r.yml"), resolve=["customer=NEW"], link=["A.b"], no_link=["C.d"],
        bind=["STG_X=Customer"], bridge=["hub_a,link_ab,hub_b"], no_bridge=["hub_c,link_cd,hub_d"],
        key=["Customer=Name"], key_reason=["Customer=the business asks by name"],
        trace=False, write=False, interactive=False,
    )
    assert command == [
        "vault-agent", "resume", "--out", "runs/x",
        "--owner", "customer=Jane <j@example.com>",
        "--resolutions", "/tmp/r.yml", "--resolve", "customer=NEW",
        "--link", "A.b", "--no-link", "C.d",
        "--bridge", "hub_a,link_ab,hub_b", "--no-bridge", "hub_c,link_cd,hub_d",
        "--mappings", "/tmp/m.yml", "--map", "customer id=Customer.CustomerID",
        "--bind", "STG_X=Customer",
        "--key", "Customer=Name", "--key-reason", "Customer=the business asks by name",
        "--accept", "--no-trace", "--no-write", "--no-interactive",
    ]
    assert cli._resume_command("runs/x") == ["vault-agent", "resume", "--out", "runs/x"]
    # every option of the command is one the formatter knows (a new flag fails here)
    import inspect

    known = set(inspect.signature(cli._resume_command).parameters) - {"out"}
    assert known == set(inspect.signature(cli.resume).parameters) - {"out", "discard"}


# ── a crashed run continued in the terminal is followed as a paused one is ────────────────
def _crashed_run(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A run that crashed in the workbench itself, before the checkpoint; the agents repaired."""
    from tests.test_wp66_workbench_api import _project_with_inputs

    def failing() -> dict[str, object]:
        stubs = _sqlite_stub_agents(block_signoff=True)

        async def fail(state: VaultAgentState) -> VaultAgentState:
            raise RuntimeError("the modeler fell over")

        stubs["dv2_modeler"].run = fail  # type: ignore[attr-defined]
        return stubs

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(failing()))  # type: ignore[arg-type]
    pid = _project_with_inputs(client)
    run = client.post(f"/api/projects/{pid}/runs?wait=true",
                      json={"requirements": "req.md", "schema": "schema.yml"}).json()
    assert run["status"] == "crashed", run
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    return dict(run)


def test_a_crashed_run_continued_in_the_terminal_is_paused_at_its_checkpoint(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(root))
    run = _crashed_run(client, monkeypatch)

    continued = _terminal("--out", run["out_dir"])
    assert continued.exit_code == 0 and "Paused at the human-in-the-loop" in continued.output

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["error"] is None and meta["finished"] is None
    assert [t["status"] for t in meta["terminal"]] == ["paused"]
    assert meta["cli_equivalents"] == [*run["cli_equivalents"], _resume(run)]
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"
    [summary] = client.get(f"/api/projects/{run['project']}").json()["runs"]
    assert summary["status"] == "paused"
    # and the workbench answers it
    done = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                       json={"accept": True, "owners": {"customer": "Jane <j@example.com>"}})
    assert done.status_code == 200 and done.json()["status"] == "finished"


def test_a_crashed_run_discarded_in_the_terminal_is_discarded(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(root))
    run = _crashed_run(client, monkeypatch)

    assert _terminal("--out", run["out_dir"], "--discard").exit_code == 0

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "discarded"
    assert meta["cli_equivalents"][-1] == _resume(run, "--discard")
    assert client.post(f"/api/runs/{run['id']}/continue?wait=true").status_code == 400


def test_a_crashed_run_nobody_touched_stays_as_it_is(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(root))
    run = _crashed_run(client, monkeypatch)
    before = _record(run)

    for _ in range(3):
        assert client.get(f"/api/runs/{run['id']}").json()["status"] == "crashed"
        client.get(f"/api/projects/{run['project']}")

    assert _record(run) == before
    assert client.post(f"/api/runs/{run['id']}/continue?wait=true").json()["status"] == "paused"
