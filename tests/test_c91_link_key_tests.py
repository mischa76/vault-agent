"""C91 (b) — a dbt `relationships` test per link participation: the link's hub key against the
hub, severity `warn`. A link key that is no row of its hub joins nothing — C91 (a sign-off alias
onto a column of another meaning, 67 131 of 67 131 rows) and C93 (two hubs hashed from one
column, 4 rows for 37) both built green; this is the check that looks at the result.

One file, `models/raw_vault/link_keys.yml`, from the model and the raw vault's own metadata;
a project without links is unchanged. Committed red before the change. Keyless."""
from __future__ import annotations

from typing import Any

import yaml

from tests.test_c89_rebind_keeps_naming_and_scaffolding import (
    _bind_the_customer_stage,
    _customer_table,
)
from tests.test_target_platform import _bank_model, _typed_contracts
from tests.test_wp114_naming_profile import LOWER
from vault_agent.agents.code_generator import CodeGeneratorAgent
from vault_agent.rules.naming import NamingProfile
from vault_agent.state import DVModel, Link, LinkHubRef, VaultAgentState

PATH = "models/raw_vault/link_keys.yml"
HEADING = "## Link keys against their hubs"


async def _generated(model: DVModel | None = None,
                     naming: NamingProfile | None = None) -> VaultAgentState:
    state = VaultAgentState(dv_model=model or _bank_model(), source_schemas=[_customer_table()],
                            **({"naming": naming} if naming is not None else {}))
    state.artifacts.contracts = _typed_contracts()
    return await CodeGeneratorAgent().run(state)


def _tests(state: VaultAgentState) -> dict[tuple[str, str], dict[str, Any]]:
    """(link, column) -> the relationships test's arguments."""
    loaded = yaml.safe_load(state.artifacts.scaffolding[PATH])
    assert loaded["version"] == 2
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for model in loaded["models"]:
        for column in model["columns"]:
            [test] = column["tests"]
            out[(model["name"], column["name"])] = test["relationships"]
    return out


async def test_every_participation_of_a_link_is_tested_against_its_hub() -> None:
    state = await _generated()
    assert _tests(state) == {
        ("link_account_customer", "ACCOUNT_HK"): {
            "to": "ref('hub_account')", "field": "ACCOUNT_HK", "config": {"severity": "warn"}},
        ("link_account_customer", "CUSTOMER_HK"): {
            "to": "ref('hub_customer')", "field": "CUSTOMER_HK", "config": {"severity": "warn"}},
    }


async def test_a_role_qualified_participation_tests_its_own_column_against_the_hubs_key() -> None:
    model = _bank_model()
    model.links.append(Link(name="link_transfer", description="a transfer between two accounts",
                            connected_hubs=[LinkHubRef(hub="hub_account"),
                                            LinkHubRef(hub="hub_account", role="counterparty")]))
    tests = _tests(await _generated(model))
    assert tests[("link_transfer", "COUNTERPARTY_ACCOUNT_HK")] == {
        "to": "ref('hub_account')", "field": "ACCOUNT_HK", "config": {"severity": "warn"}}
    assert ("link_transfer", "ACCOUNT_HK") in tests and len(tests) == 4


async def test_a_transactional_link_is_tested_too() -> None:
    model = _bank_model()
    model.links.append(Link(
        name="link_payment", description="a payment", link_type="transactional",
        connected_hubs=["hub_account", "hub_customer"], event_timestamp="paid at",
        payload=["amount"]))
    tests = _tests(await _generated(model))
    assert ("link_payment", "ACCOUNT_HK") in tests and ("link_payment", "CUSTOMER_HK") in tests


async def test_a_link_that_is_not_generated_has_no_test() -> None:
    model = _bank_model()
    model.links.append(Link(name="link_nowhere", description="",
                            connected_hubs=["hub_account", "hub_branch"]))
    state = await _generated(model)
    assert "link_nowhere" not in state.artifacts.dbt_models
    assert {link for link, _ in _tests(state)} == {"link_account_customer"}


async def test_a_project_without_links_has_no_file_and_no_readme_section() -> None:
    model = _bank_model()
    model.links.clear()
    model.satellites = [s for s in model.satellites if s.parent != "link_account_customer"]
    state = await _generated(model)
    assert PATH not in state.artifacts.scaffolding
    assert HEADING not in state.artifacts.scaffolding["README.md"]


async def test_the_columns_are_the_naming_profiles() -> None:
    tests = _tests(await _generated(naming=LOWER))
    assert tests[("link_account_customer", "customer_hk")]["field"] == "customer_hk"


async def test_the_readme_says_what_a_warning_means_once() -> None:
    state = await _generated()
    readme = state.artifacts.scaffolding["README.md"]
    assert readme.count(HEADING) == 1
    section = readme.split(HEADING)[1]
    assert PATH in section and "warn" in section


async def test_a_rebind_keeps_the_file_and_the_section() -> None:
    state = await _generated()
    before = state.artifacts.scaffolding[PATH]
    _bind_the_customer_stage(state)
    assert state.artifacts.scaffolding[PATH] == before
    assert state.artifacts.scaffolding["README.md"].count(HEADING) == 1
