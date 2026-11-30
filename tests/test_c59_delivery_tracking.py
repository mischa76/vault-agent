"""C59 (ADR-0022) — delivery tracking: with `--track-deliveries` every rendered satellite that has
a hashdiff gets a tracking table on AutomateDV's `xts`, its stage one constant column holding the
satellite's name, and every hub or link with a tracked satellite a „last seen" view. Off by
default, and then nothing changes. Committed red before the change. Keyless."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.test_c89_rebind_keeps_naming_and_scaffolding import _customer_table
from tests.test_cli import _sqlite_stub_agents
from tests.test_target_platform import _bank_model, _typed_contracts
from tests.test_wp66_workbench_api import _project_with_inputs
from tests.test_wp114_naming_profile import LOWER
from vault_agent import cli
from vault_agent.agents.code_generator import CodeGeneratorAgent
from vault_agent.agents.orchestrator import REVIEW_FLAG_ROLES, rebuild_business_vault
from vault_agent.agents.source_mapper import rebind_staging
from vault_agent.agents.staging_generator import unresolved_raw_vault_refs
from vault_agent.bindings import stage_key_needs
from vault_agent.cli import write_outputs
from vault_agent.existing_model import load_existing_delivery_tracking
from vault_agent.graph import build_graph
from vault_agent.rules.catalogue import FLAGS
from vault_agent.rules.naming import NamingProfile
from vault_agent.state import (
    BusinessVaultOptions,
    DVModel,
    FlagKind,
    Hub,
    HubSource,
    Satellite,
    StageBinding,
    VaultAgentState,
)
from vault_agent.ui.app import create_app

ON = BusinessVaultOptions(track_deliveries=True)


async def _generated(
    model: DVModel | None = None, options: BusinessVaultOptions | None = None,
    naming: NamingProfile | None = None,
) -> VaultAgentState:
    state = VaultAgentState(
        dv_model=model or _bank_model(), source_schemas=[_customer_table()],
        business_vault=options or BusinessVaultOptions(),
        **({"naming": naming} if naming is not None else {}),
    )
    state.artifacts.contracts = _typed_contracts()
    return await CodeGeneratorAgent().run(state)


def _tracked(state: VaultAgentState) -> list[str]:
    return sorted(n for n in state.artifacts.dbt_models if n.startswith("xts_"))


# ── off: nothing changes ──────────────────────────────────────────────────────────────────
async def test_off_by_default_and_then_the_output_is_what_it_was() -> None:
    """Never red: the default run carries no trace of the feature."""
    assert BusinessVaultOptions().track_deliveries is False
    assert BusinessVaultOptions(track_deliveries=True).enabled is False  # no spine, no bounds
    state = await _generated()
    assert _tracked(state) == []
    assert not state.artifacts.business_vault_models
    assert "delivery_tracking" not in state.artifacts.automatedv_yaml
    assert all("_SAT_NAME" not in sql for sql in state.artifacts.staging_models.values())
    assert not [f for f in state.flags if f.kind == FlagKind.DELIVERIES_TRACKED]
    assert "Delivery tracking" not in state.artifacts.scaffolding["README.md"]


async def test_switched_on_everything_else_is_byte_identical() -> None:
    off, on = await _generated(), await _generated(options=ON)
    for name, sql in off.artifacts.dbt_models.items():
        assert on.artifacts.dbt_models[name] == sql, name
    assert on.artifacts.staging_models["stg_account_customer"] == (
        off.artifacts.staging_models["stg_account_customer"]
    )  # the effectivity satellite's stage: nothing tracked on it
    for path in ("dbt_project.yml", "packages.yml", "models/staging/sources.yml"):
        assert on.artifacts.scaffolding[path] == off.artifacts.scaffolding[path], path


# ── the tracking table ────────────────────────────────────────────────────────────────────
async def test_a_tracking_table_per_satellite_with_a_hashdiff() -> None:
    state = await _generated(options=ON)
    assert _tracked(state) == ["xts_account_details", "xts_customer_details"]
    sql = state.artifacts.dbt_models["xts_customer_details"]
    assert "{{ config(materialized='incremental') }}" in sql
    assert '{%- set source_model = "stg_customer" -%}' in sql
    assert '{%- set src_pk = "CUSTOMER_HK" -%}' in sql
    assert '"sat_name": {"SATELLITE_NAME": "CUSTOMER_DETAILS_SAT_NAME"}' in sql
    assert '"hashdiff": {"HASHDIFF": "CUSTOMER_DETAILS_HASHDIFF"}' in sql
    assert '{%- set src_ldts = "LOAD_DATETIME" -%}' in sql
    assert '{%- set src_source = "RECORD_SOURCE" -%}' in sql
    assert "automate_dv.xts(src_pk=src_pk, src_satellite=src_satellite" in sql
    assert "automate_dv.sat(" not in sql


async def test_an_effectivity_satellite_is_not_tracked_and_the_disclosure_says_so() -> None:
    state = await _generated(options=ON)
    assert "xts_account_customer_eff" not in state.artifacts.dbt_models
    [flag] = [f for f in state.flags if f.kind == FlagKind.DELIVERIES_TRACKED]
    assert flag.agent == "code_generator"
    assert "xts_account_details" in flag.message and "xts_customer_details" in flag.message
    assert "link_account_customer" in flag.message  # a link without a satellite that has one
    assert "delivers in full" in flag.message


async def test_the_stage_carries_the_satellites_name_as_a_constant() -> None:
    state = await _generated(options=ON)
    stage = state.artifacts.staging_models["stg_customer"]
    assert "  CUSTOMER_DETAILS_SAT_NAME: '!sat_customer_details'" in stage
    meta = state.artifacts.automatedv_yaml["staging"]["stg_customer"]
    assert meta["derived_columns"]["CUSTOMER_DETAILS_SAT_NAME"] == "!sat_customer_details"
    # a constant reads no column of the relation: the binding checks see none (WP130's field)
    assert meta["expression_reads"]["CUSTOMER_DETAILS_SAT_NAME"] == []
    off = (await _generated()).artifacts.automatedv_yaml["staging"]["stg_customer"]
    assert stage_key_needs(meta) == stage_key_needs(off)
    assert meta["expected_source_columns"] == off["expected_source_columns"]


async def test_every_tracking_table_reads_a_rendered_stage() -> None:
    state = await _generated(options=ON)
    assert unresolved_raw_vault_refs(
        state.artifacts.dbt_models, state.artifacts.staging_models
    ) == []


# ── the view ──────────────────────────────────────────────────────────────────────────────
async def test_a_last_seen_view_per_parent_with_a_tracked_satellite() -> None:
    state = await _generated(options=ON)
    views = state.artifacts.business_vault_models
    assert sorted(views) == ["last_seen_hub_account", "last_seen_hub_customer"]
    sql = views["last_seen_hub_customer"]
    assert "{{ config(materialized='view') }}" in sql
    assert "{{ ref('xts_customer_details') }}" in sql
    for column in ("CUSTOMER_HK", "SATELLITE_NAME", "FIRST_SEEN", "LAST_SEEN", "LOADS_SEEN",
                   "LATEST_LOAD", "NOT_DELIVERED_SINCE"):
        assert column in sql, column
    assert "deleted" not in sql.lower().replace("not a deleted", "")  # says what it knows


async def test_the_metadata_records_tables_and_views() -> None:
    state = await _generated(options=ON)
    tracking = state.artifacts.automatedv_yaml["delivery_tracking"]
    assert tracking["tables"]["xts_customer_details"] == {
        "satellite": "sat_customer_details", "parent": "hub_customer",
        "source_model": "stg_customer", "src_pk": "CUSTOMER_HK",
        "src_hashdiff": "CUSTOMER_DETAILS_HASHDIFF", "name_column": "CUSTOMER_DETAILS_SAT_NAME",
        "src_ldts": "LOAD_DATETIME", "src_source": "RECORD_SOURCE",
    }
    assert tracking["views"]["last_seen_hub_customer"] == {
        "parent": "hub_customer", "src_pk": "CUSTOMER_HK", "tables": ["xts_customer_details"],
    }
    yaml.safe_dump(state.artifacts.automatedv_yaml)  # plain data, as the rest of the file


async def test_the_readme_explains_the_tables_and_their_limits() -> None:
    state = await _generated(options=ON)
    readme = state.artifacts.scaffolding["README.md"]
    assert readme.count("## Delivery tracking") == 1
    assert "delivers in full" in readme and "last_seen_" in readme


# ── a multi-source hub, another naming profile ────────────────────────────────────────────
async def test_a_satellite_split_per_source_is_tracked_per_source() -> None:
    model = DVModel(
        hubs=[Hub(name="hub_customer", business_key="customer number", source_entity="customer",
                  description="", sources=[
                      HubSource(source_table="crm_customer", business_key_column="customer_no"),
                      HubSource(source_table="erp_customer", business_key_column="kunden_nr"),
                  ])],
        satellites=[Satellite(name="sat_customer_details", parent="hub_customer",
                              attributes=["name"], description="")],
    )
    state = await _generated(model=model, options=ON)
    sats = sorted(n for n in state.artifacts.dbt_models if n.startswith("sat_"))
    assert sats == ["sat_customer_details_crm_customer", "sat_customer_details_erp_customer"]
    assert _tracked(state) == ["xts_customer_details_crm_customer",
                               "xts_customer_details_erp_customer"]
    tables = state.artifacts.automatedv_yaml["delivery_tracking"]["tables"]
    for sat in sats:
        table = tables["xts_" + sat.removeprefix("sat_")]
        assert table["satellite"] == sat and table["parent"] == "hub_customer"
        stage = state.artifacts.staging_models[table["source_model"]]
        assert f"  {table['name_column']}: '!{sat}'" in stage
    view = state.artifacts.business_vault_models["last_seen_hub_customer"]
    assert view.count("union all") == 1 and all(f"ref('xts_{s[4:]}')" in view for s in sats)


async def test_another_naming_profile_names_the_columns() -> None:
    state = await _generated(options=ON, naming=LOWER)
    sql = state.artifacts.dbt_models["xts_customer_details"]
    assert '{%- set source_model = "stage_customer" -%}' in sql
    assert '{%- set src_pk = "customer_hk" -%}' in sql and '"load_dts"' in sql
    assert '"customer_details_sat_name"' in sql and '"customer_details_hashdiff"' in sql
    stage = state.artifacts.staging_models["stage_customer"]
    assert "  customer_details_sat_name: '!sat_customer_details'" in stage
    view = state.artifacts.business_vault_models["last_seen_hub_customer"]
    assert "customer_hk" in view and "load_dts" in view and "LOAD_DATETIME" not in view


# ── it survives what regenerates around it ────────────────────────────────────────────────
async def test_a_rebind_keeps_the_constant_the_tables_and_the_views() -> None:
    state = await _generated(options=ON)
    tables, views = _tracked(state), dict(state.artifacts.business_vault_models)
    readme_sections = state.artifacts.scaffolding["README.md"].count("## Delivery tracking")
    state.ratified_bindings = {"stg_customer": StageBinding(relation="Customer", columns={})}
    rebind_staging(state)
    meta = state.artifacts.automatedv_yaml["staging"]["stg_customer"]
    assert meta["source_binding"] == "declared"
    assert meta["derived_columns"]["CUSTOMER_DETAILS_SAT_NAME"] == "!sat_customer_details"
    assert "CUSTOMER_DETAILS_SAT_NAME" in state.artifacts.staging_models["stg_customer"]
    assert _tracked(state) == tables and state.artifacts.business_vault_models == views
    assert state.artifacts.scaffolding["README.md"].count("## Delivery tracking") == readme_sections
    assert len([f for f in state.flags if f.kind == FlagKind.DELIVERIES_TRACKED]) == 1


async def test_rebuilding_the_business_vault_keeps_the_views() -> None:
    state = await _generated(options=ON)
    views = dict(state.artifacts.business_vault_models)
    rebuild_business_vault(state)
    assert state.artifacts.business_vault_models == views
    assert len([f for f in state.flags if f.kind == FlagKind.DELIVERIES_TRACKED]) == 1


async def test_a_name_column_the_relation_already_carries_is_not_shadowed() -> None:
    """The stage passes every source column through; a constant of the same name would replace
    it. The table is then not generated and the gap is flagged — never a guess."""
    state = await _generated(options=ON)
    table = _customer_table()
    taken = table.model_copy(update={"columns": [
        *table.columns, table.columns[0].model_copy(update={"name": "customer_details_sat_name"}),
    ]})
    state.source_schemas = [taken]
    state.ratified_bindings = {"stg_customer": StageBinding(relation="Customer", columns={})}
    rebind_staging(state)
    assert "xts_customer_details" not in state.artifacts.dbt_models
    assert "last_seen_hub_customer" not in state.artifacts.business_vault_models
    assert "!sat_customer_details" not in state.artifacts.staging_models["stg_customer"]
    gaps = [f for f in state.flags
            if f.kind == FlagKind.GENERATION_GAP and f.asset == "xts_customer_details"]
    assert len(gaps) == 1 and "CUSTOMER_DETAILS_SAT_NAME" in gaps[0].message
    assert "xts_account_details" in state.artifacts.dbt_models  # the others stand


async def test_a_tracking_table_whose_name_is_too_long_is_flagged_not_truncated() -> None:
    long_sat = "sat_customer_" + "x" * 30
    model = _bank_model()
    model.satellites[0] = model.satellites[0].model_copy(update={"name": long_sat})
    model.hubs[0] = model.hubs[0].model_copy(update={"sources": [
        HubSource(source_table="crm_customer_master_data", business_key_column="customer_id"),
        HubSource(source_table="erp_customer_master_data", business_key_column="customer_id"),
    ]})
    state = await _generated(model=model, options=ON)
    too_long = [n for n in state.artifacts.dbt_models if len(n) > 63 and n.startswith("xts_")]
    assert too_long == []
    gaps = [f for f in state.flags if f.kind == FlagKind.GENERATION_GAP
            and (f.asset or "").startswith("xts_")]
    assert len(gaps) == 2 and all("63" in f.message for f in gaps)


async def test_the_disclosure_names_a_few_and_counts_the_rest() -> None:
    """83 tracking tables of a replayed chain made one sentence of 83 names (2026-11-29)."""
    sats = [Satellite(name=f"sat_customer_part_{n:02d}", parent="hub_customer",
                      attributes=[f"attribute {n}"], description="") for n in range(9)]
    model = _bank_model()
    model.satellites.extend(sats)
    state = await _generated(model=model, options=ON)
    assert len(_tracked(state)) == 11
    [flag] = [f for f in state.flags if f.kind == FlagKind.DELIVERIES_TRACKED]
    assert "11 tracking table(s)" in flag.message and "and 5 more" in flag.message
    assert flag.message.count("xts_") == 6
    assert "metadata/automatedv.yml" in flag.message


# ── the review, the files ─────────────────────────────────────────────────────────────────
def test_the_disclosure_is_a_disclosure_and_is_described() -> None:
    assert REVIEW_FLAG_ROLES[FlagKind.DELIVERIES_TRACKED] == "disclosure"
    assert "delivers in full" in FLAGS[FlagKind.DELIVERIES_TRACKED]


async def test_the_files_are_written_where_dbt_reads_them(tmp_path: Path) -> None:
    state = await _generated(options=ON)
    write_outputs(state, tmp_path)
    assert (tmp_path / "models/raw_vault/xts_customer_details.sql").is_file()
    assert (tmp_path / "models/business_vault/last_seen_hub_customer.sql").is_file()
    stored = yaml.safe_load((tmp_path / "metadata/automatedv.yml").read_text())
    assert sorted(stored["delivery_tracking"]["tables"]) == ["xts_account_details",
                                                             "xts_customer_details"]


# ── the command line: the flag, and an extension adopts its vault's choice ────────────────
def test_the_flag_switches_it_on_and_an_extension_adopts_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stubs = lambda *_a, **_k: _sqlite_stub_agents(block_signoff=False)  # noqa: E731
    monkeypatch.setattr(cli, "build_graph", lambda agents=None: build_graph(stubs()))
    asked: list[bool] = []
    pipeline = cli._run_pipeline

    async def spy(*args: Any, **kwargs: Any) -> Any:
        asked.append(kwargs["business_vault"].track_deliveries)
        return await pipeline(*args, **kwargs)

    monkeypatch.setattr(cli, "_run_pipeline", spy)
    doc = tmp_path / "req.md"
    doc.write_text("# Requirements\n\nA customer has a name.\n", encoding="utf-8")

    def tracking(out: str, *flags: str) -> bool:
        result = CliRunner().invoke(
            cli.app, ["run", str(doc), "--out", str(tmp_path / out), *flags]
        )
        assert result.exit_code == 0, result.output
        return asked[-1]

    assert not tracking("plain")
    assert tracking("first", "--track-deliveries")
    # the stub agents generate nothing, and an extension reads its vault: a minimal one stands in
    first = tmp_path / "first"
    (first / "metadata").mkdir(exist_ok=True)
    (first / "metadata" / "dv_model.yml").write_text(
        yaml.safe_dump(_bank_model().model_dump(mode="json"), sort_keys=True), encoding="utf-8"
    )
    (first / "metadata" / "automatedv.yml").write_text(
        yaml.safe_dump({"hubs": {}, "delivery_tracking": {"tables": {}, "views": {}}}),
        encoding="utf-8",
    )
    assert load_existing_delivery_tracking(first) is True
    assert load_existing_delivery_tracking(tmp_path / "plain") is False
    assert tracking("second", "--existing", str(first))  # adopted from the vault it extends
    assert not tracking("third", "--existing", str(first), "--no-track-deliveries")
    (first / "metadata" / "automatedv.yml").write_text(yaml.safe_dump({"hubs": {}}),
                                                       encoding="utf-8")
    assert not tracking("fourth", "--existing", str(first))
    assert tracking("fifth", "--existing", str(first), "--track-deliveries")


# ── the workbench: a project setting, recorded with the run and in its command ────────────
@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    stubs = lambda *_a, **_k: _sqlite_stub_agents(block_signoff=True)  # noqa: E731
    monkeypatch.setattr(cli, "default_agents", stubs)
    monkeypatch.setattr(cli, "build_graph", lambda agents=None: build_graph(stubs()))
    return TestClient(create_app(tmp_path / "projects"))


def test_a_project_pins_delivery_tracking_for_its_runs(client: TestClient) -> None:
    project = _project_with_inputs(client)
    body = {"requirements": "req.md", "schema": "schema.yml"}
    plain = client.post(f"/api/projects/{project}/runs?wait=true", json=body).json()
    assert plain["business_vault"]["track_deliveries"] is False
    assert "--track-deliveries" not in plain["cli_equivalents"][0]
    saved = client.put(f"/api/projects/{project}/settings", json={"track_deliveries": True})
    assert saved.status_code == 200, saved.text
    view = client.get(f"/api/projects/{project}/settings").json()
    assert view["settings"] == {"track_deliveries": True}
    assert view["effective"]["track_deliveries"] is True
    pinned = client.post(f"/api/projects/{project}/runs?wait=true", json=body).json()
    assert pinned["business_vault"]["track_deliveries"] is True
    assert "--track-deliveries" in pinned["cli_equivalents"][0].split()
    off = client.post(f"/api/projects/{project}/runs?wait=true",
                      json={**body, "track_deliveries": False}).json()
    assert off["business_vault"]["track_deliveries"] is False  # the start's own word wins
    assert "--no-track-deliveries" in off["cli_equivalents"][0].split()
