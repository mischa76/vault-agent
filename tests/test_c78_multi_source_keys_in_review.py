"""C78 — the Review perspective's section „Unresolved concepts (entity resolution)" listed
*mapping* concepts: business keys that are a column of two or more declared source tables, which
need a `sources:` list (`resume --mappings`). Its field sent an entity-resolution answer, and the
applier takes one only for a resolution proposal — the answer reached nothing. The page now says
what such a key needs, with the command the checkpoint hands it. Keyless."""
from __future__ import annotations

from pathlib import Path

import pytest
import typer
from fastapi.testclient import TestClient

from tests.test_cli import _sqlite_stub_agents
from tests.test_wp66_workbench_api import _project_with_inputs
from vault_agent import cli
from vault_agent.agents.orchestrator import (
    REVIEW_FLAG_GROUPS,
    _apply_resolution_decision,
    assemble_review_queue,
)
from vault_agent.graph import build_graph
from vault_agent.state import (
    FlagKind,
    ProposedMapping,
    SourceTable,
    VaultAgentState,
    concept_key,
)
from vault_agent.ui.app import create_app
from vault_agent.ui.runs import _mappings_command


def _table(name: str, *columns: str) -> SourceTable:
    return SourceTable.model_validate(
        {"table": name, "columns": [{"name": c, "type": "int"} for c in columns]}
    )


def _state() -> VaultAgentState:
    return VaultAgentState(
        source_schemas=[_table("Customer", "customer_number", "name"),
                        _table("Partner", "customer_number"),
                        _table("Account", "iban")],
        mappings=ProposedMapping(unresolved=["customer number", "iban"]),
    )


def test_the_section_lists_mapping_concepts_keyed_in_several_tables() -> None:
    assert cli._multi_source_unresolved(_state()) == {"customer number"}


def test_a_concept_stored_with_its_entity_is_recognised_by_its_label() -> None:
    """Since WP32 an unresolved concept is stored by its key (`entity::label`). The whole key was
    normalised and compared with the column names, so no concept with an entity ever counted."""
    state = _state()
    keyed = concept_key("customer number", "customer")
    state.mappings = ProposedMapping(unresolved=[keyed, concept_key("iban", "account")])
    assert cli._multi_source_unresolved(state) == {keyed}


def test_the_queue_hands_an_unresolved_mapping_as_a_review_flag_of_its_group() -> None:
    """What the Review page branches on to offer the `--map` field: typed fields of the item.
    The page asked for a kind `mapping_unresolved`, which the queue never gives."""
    state = _state()
    state.flag("source_mapper", "concept 'iban' could not be resolved",
               kind=FlagKind.MAPPING_UNRESOLVED, asset="iban")
    items = [i for i in assemble_review_queue(state).items if i.asset == "iban"]
    assert [(i.kind, i.group, i.role) for i in items] == [
        ("review_flag", REVIEW_FLAG_GROUPS[FlagKind.MAPPING_UNRESOLVED], "decision")
    ]
    assert REVIEW_FLAG_GROUPS[FlagKind.MAPPING_UNRESOLVED] == "mapping-unresolved"


def test_an_entity_resolution_answer_for_such_a_concept_reaches_nothing() -> None:
    state = _state()
    before = state.model_dump(mode="json")
    _apply_resolution_decision(state, {"customer number": "NEW"}, accept=False)
    assert state.model_dump(mode="json") == before


def test_the_command_ratifies_the_runs_own_mappings_file_with_flags_the_cli_has() -> None:
    command = _mappings_command(Path("/runs/bank 1"))
    assert command == ("vault-agent resume --out '/runs/bank 1' "
                       "--mappings '/runs/bank 1/mappings.review.yml'")
    resume = typer.main.get_command(cli.app).commands["resume"]  # type: ignore[attr-defined]
    flags = {opt for param in resume.params for opt in param.opts}
    assert {"--out", "--mappings"} <= flags


def test_the_checkpoint_hands_the_command_only_where_a_key_needs_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    client = TestClient(create_app(tmp_path / "projects"))
    pid = _project_with_inputs(client)
    run = client.post(f"/api/projects/{pid}/runs?wait=true",
                      json={"requirements": "req.md", "schema": "schema.yml"}).json()
    checkpoint = client.get(f"/api/runs/{run['id']}/checkpoint").json()
    assert checkpoint["unresolved"] == [] and checkpoint["mappings_command"] is None

    async def with_a_multi_source_key(out_dir: Path, thread_id: str) -> VaultAgentState:
        return _state()

    monkeypatch.setattr(cli, "_paused_state", with_a_multi_source_key)
    fresh = TestClient(create_app(tmp_path / "projects"))  # no state cached in this process
    checkpoint = fresh.get(f"/api/runs/{run['id']}/checkpoint").json()
    assert [u["concept"] for u in checkpoint["unresolved"]] == ["customer number"]
    assert checkpoint["mappings_command"] == _mappings_command(Path(run["out_dir"]))
