"""C89, C90 — the source mapper's re-bind regenerates staging, and two things the code generator
had decided did not survive it:

* C89: the run's naming profile. The re-bind called the staging pass without it, so a run under
  another profile than the house style got its stages back under `stg_…` and the house style's
  columns while every raw-vault model still read `stage_…` — a project that does not parse.
* C90: what the generator adds to the staging pass's scaffolding from the raw vault's own
  metadata — the two load-order tests per effectivity satellite and the README section that
  explains them (WP124). The re-bind replaced the scaffolding with the staging pass's alone.

Both need a re-bind that does something: a mapped hub key, an offer, or a stage bound at
sign-off. Committed red before the change. Keyless."""
from __future__ import annotations

from tests.test_target_platform import _bank_model, _typed_contracts
from tests.test_wp114_naming_profile import LOWER
from vault_agent.agents.code_generator import CodeGeneratorAgent
from vault_agent.agents.source_mapper import rebind_staging
from vault_agent.rules.naming import NamingProfile
from vault_agent.state import SourceColumn, SourceTable, StageBinding, VaultAgentState


def _customer_table() -> SourceTable:
    names = ["national_customer_id", "customer_name", "date_of_birth", "load_dts", "rec_src",
             "LOAD_DATETIME", "RECORD_SOURCE"]
    return SourceTable(table="Customer", schema="bank",
                       columns=[SourceColumn(name=n, type="text") for n in names])


async def _generated(naming: NamingProfile | None = None) -> VaultAgentState:
    state = VaultAgentState(dv_model=_bank_model(), source_schemas=[_customer_table()],
                            **({"naming": naming} if naming is not None else {}))
    state.artifacts.contracts = _typed_contracts()
    return await CodeGeneratorAgent().run(state)


def _bind_the_customer_stage(state: VaultAgentState) -> None:
    """A re-bind that is not a no-op: the customer hub's stage bound at sign-off."""
    stage = state.naming.stage("hub_customer")
    assert stage in state.artifacts.staging_models
    state.ratified_bindings = {stage: StageBinding(relation="Customer", columns={})}
    rebind_staging(state)
    bound = state.artifacts.automatedv_yaml["staging"].get(stage, {})
    if bound:  # C89 red: the stage is not there under its name
        assert bound["source_binding"] == "declared", bound


# ── C89 ───────────────────────────────────────────────────────────────────────────────────
async def test_a_rebind_keeps_the_stages_under_the_runs_naming_profile() -> None:
    state = await _generated(LOWER)
    before = sorted(state.artifacts.staging_models)
    assert all(name.startswith("stage_") for name in before)
    _bind_the_customer_stage(state)
    assert sorted(state.artifacts.staging_models) == before
    assert sorted(state.artifacts.automatedv_yaml["staging"]) == before


async def test_after_a_rebind_every_raw_vault_model_still_reads_a_rendered_stage() -> None:
    state = await _generated(LOWER)
    _bind_the_customer_stage(state)
    for name, sql in state.artifacts.dbt_models.items():
        line = next(ln for ln in sql.splitlines() if "set source_model" in ln)
        stage = line.split('"')[1]
        assert stage in state.artifacts.staging_models, (name, stage)


async def test_a_rebind_keeps_the_profiles_technical_columns_in_the_stage() -> None:
    state = await _generated(LOWER)
    _bind_the_customer_stage(state)
    stage = state.artifacts.staging_models["stage_customer"]
    assert "customer_hk:" in stage and "CUSTOMER_HK" not in stage
    readme = state.artifacts.scaffolding["README.md"]
    assert "`load_dts`" in readme and "`LOAD_DATETIME`" not in readme


async def test_the_house_style_is_rebound_as_before() -> None:
    """Never red: the default profile's names are what the re-bind wrote all along."""
    state = await _generated()
    before = sorted(state.artifacts.staging_models)
    _bind_the_customer_stage(state)
    assert sorted(state.artifacts.staging_models) == before
    assert before == ["stg_account", "stg_account_customer", "stg_customer"]


# ── C90 ───────────────────────────────────────────────────────────────────────────────────
async def test_a_rebind_keeps_the_effectivity_load_order_tests() -> None:
    state = await _generated()
    tests = sorted(p for p in state.artifacts.scaffolding if p.startswith("tests/"))
    assert tests == ["tests/sat_account_customer_eff__end_after_start.sql",
                     "tests/sat_account_customer_eff__one_open_per_driving_key.sql"]
    contents = {p: state.artifacts.scaffolding[p] for p in tests}
    _bind_the_customer_stage(state)
    assert {p: state.artifacts.scaffolding.get(p) for p in tests} == contents


async def test_a_rebind_keeps_the_readmes_effectivity_section_once() -> None:
    state = await _generated()
    heading = "## Effectivity satellites: load in load order"
    assert state.artifacts.scaffolding["README.md"].count(heading) == 1
    _bind_the_customer_stage(state)
    assert state.artifacts.scaffolding["README.md"].count(heading) == 1
    rebind_staging(state)  # a second re-bind (sign-off after the mapper) adds no second section
    assert state.artifacts.scaffolding["README.md"].count(heading) == 1


async def test_a_rebind_changes_the_scaffolding_only_where_the_binding_shows() -> None:
    """The re-bind's own work stays: the bound relation reaches `sources.yml`; every other
    scaffolding file a project without a re-bind has is still there."""
    state = await _generated()
    before = set(state.artifacts.scaffolding)
    _bind_the_customer_stage(state)
    assert set(state.artifacts.scaffolding) == before
    assert "Customer" in state.artifacts.scaffolding["models/staging/sources.yml"]
