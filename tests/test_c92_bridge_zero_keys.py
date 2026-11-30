"""C92 — a bridge that walks through a hub joined every row sitting on the hub's zero key with
every other such row: a missing participant is zero-keyed so that its link row survives (WP83,
WP86), and the bridge's link-to-link join read two missing participants as one instance.

* (a) the join through a hub leaves out that hub's zero keys — read from the hub's own zero-key
  stage, so a hub without one is rendered as before; a missing participant ends a path.
* (b) where a path enters a hub by one role and leaves it by another, every place that offers
  the path says so.

Committed red before the change; the tests named *pin* are green before and after. Keyless."""
from __future__ import annotations

import hashlib
import io
from datetime import date
from typing import Any

import pytest
from rich.console import Console

from tests.test_wp83_zero_keys import BOM, BUSINESS_ENTITY, PRODUCT, _cols
from tests.test_wp83_zero_keys import _model as _wp83_model
from tests.test_wp86_zero_key_hubs import CUSTOMER_FK
from tests.test_wp144_bridge_groups import AB_C, AC_T, AC_T_ROLE, G_AC_T
from tests.test_wp144_bridge_groups import _model as _bank
from vault_agent import cli
from vault_agent.agents import business_vault_generator as bv
from vault_agent.agents.business_vault_generator import (
    parse_bridge_path,
    propose_bridge_paths,
    render_bridge,
)
from vault_agent.agents.code_generator import CodeGeneratorAgent, bridge_proposal_flags
from vault_agent.agents.source_mapper import rebind_staging
from vault_agent.state import (
    BusinessVaultOptions,
    DVModel,
    FlagKind,
    ForeignKeyRef,
    SourceTable,
    VaultAgentState,
)
from vault_agent.ui.runs import _pending_bridges

BOUNDS: dict[str, Any] = {"as_of_start": date(2026, 1, 1), "as_of_end": date(2026, 3, 1)}

# The measured shape: a customer's person and an order's sales person are two roles of one hub,
# and either may be missing.
ORDERS = SourceTable(
    table="Orders", schema="Sales",
    columns=_cols(("OrderID", "int"), ("OrderDate", "datetime"), ("SalesPersonID", "int")),
    foreign_keys=[ForeignKeyRef(columns=["SalesPersonID"], references_table="BusinessEntity",
                                references_columns=["BusinessEntityID"])],
)
THROUGH = ("hub_customer,link_customer_business_entity,hub_business_entity:person,"
           "link_order_sales_person,hub_order")
ONE_LINK = "hub_customer,link_customer_business_entity,hub_business_entity:person"
BRIDGE = "bridge_customer_business_entity_order"
ZERO_STAGE = "stg_business_entity_zero_keys"
LEFT_OUT = (
    "  and l1.PERSON_BUSINESSENTITY_HK not in "
    "(select z.BUSINESSENTITY_HK from {{ ref('stg_business_entity_zero_keys') }} z)"
)
NOTE = "enters hub_business_entity as person, leaves as sales_person"


def _model() -> DVModel:
    model = _wp83_model().model_dump()
    model["links"].append({
        "name": "link_order_sales_person", "description": "who sold the order",
        "connected_hubs": [
            {"hub": "hub_order"},
            {"hub": "hub_business_entity", "role": "sales_person",
             "source_key_column": "SalesPersonID"},
        ],
    })
    for link in model["links"]:
        link["requirement_ids"] = ["REQ-007"]
    return DVModel.model_validate(model)


async def _generated(*bridges: str) -> VaultAgentState:
    """The generator's own pass — the links are bound by offer only in the re-bind (WP86), so
    no hub is zero-keyed yet."""
    state = VaultAgentState(
        source_schemas=[CUSTOMER_FK, BUSINESS_ENTITY, PRODUCT, BOM, ORDERS], dv_model=_model(),
        target_platform="postgres",
        business_vault=BusinessVaultOptions(bridges=list(bridges), **BOUNDS),
    )
    return await CodeGeneratorAgent().run(state)


async def _rebound(*bridges: str) -> VaultAgentState:
    state = await _generated(*bridges)
    rebind_staging(state)
    return state


def _generated_flag(state: VaultAgentState, asset: str = BRIDGE) -> Any:
    [flag] = [f for f in state.flags if f.kind == FlagKind.BRIDGE_GENERATED and f.asset == asset]
    return flag


# ── (a) the join through a hub leaves its zero keys out ───────────────────────────────────
async def test_the_fixture_zero_keys_the_hub_in_the_middle() -> None:
    """Pin: the shape under test — after the re-bind the hub reads its zero-key stage."""
    state = await _rebound(THROUGH)
    hubs = state.artifacts.automatedv_yaml["hubs"]
    assert hubs["hub_business_entity"]["source_model"][-1] == ZERO_STAGE


async def test_a_join_through_a_zero_keyed_hub_leaves_the_zero_keys_out() -> None:
    state = await _rebound(THROUGH)
    sql = state.artifacts.business_vault_models[BRIDGE]
    lines = sql.splitlines()
    on = next(i for i, ln in enumerate(lines)
              if ln.startswith("  on l2.SALES_PERSON_BUSINESSENTITY_HK = l1.PERSON_"))
    assert lines[on + 1] == LEFT_OUT, lines[on:on + 2]
    assert sql.count("not in (select") == 1, "the first hub's own join is not a walk through it"


async def test_the_bridge_follows_the_rebind_that_zero_keys_its_hub() -> None:
    """The set of zero-keyed hubs is final only in the re-bind; a bridge named at start was
    rendered before it."""
    state = await _generated(THROUGH)
    assert ZERO_STAGE not in state.artifacts.staging_models
    assert "not in (select" not in state.artifacts.business_vault_models[BRIDGE]
    rebind_staging(state)
    assert LEFT_OUT in state.artifacts.business_vault_models[BRIDGE]


async def test_the_bridges_metadata_names_the_zero_key_stage_of_the_hub_it_walks_through() -> None:
    state = await _rebound(THROUGH)
    steps = state.artifacts.automatedv_yaml["bridge"][BRIDGE]["steps"]
    assert [s["construct"] for s in steps if s["kind"] == "hub"] == [
        "hub_customer", "hub_business_entity", "hub_order"]
    assert steps[2]["zero_key_stage"] == ZERO_STAGE
    assert "zero_key_stage" not in steps[0] and "zero_key_stage" not in steps[4]


async def test_the_review_says_which_hubs_zero_keys_a_built_bridge_leaves_out() -> None:
    state = await _rebound(THROUGH)
    message = _generated_flag(state).message
    assert "hub_business_entity" in message and "zero key" in message
    assert len([f for f in state.flags if f.kind == FlagKind.BRIDGE_GENERATED]) == 1


async def test_a_bridge_over_one_link_is_rendered_as_before() -> None:
    """Nothing is walked through: the far hub's zero key is a link row's own missing end."""
    state = await _rebound(ONE_LINK)
    sql = state.artifacts.business_vault_models["bridge_customer_business_entity"]
    assert "zero_keys" not in sql and "not in (select" not in sql
    assert "zero key" not in _generated_flag(state, "bridge_customer_business_entity").message


async def test_pin_a_bridge_through_a_hub_without_zero_keys_is_byte_identical() -> None:
    state = await CodeGeneratorAgent().run(VaultAgentState(
        dv_model=_bank(), business_vault=BusinessVaultOptions(bridges=[AB_C], **BOUNDS)))
    sql = state.artifacts.business_vault_models["bridge_branch_account_customer"]
    assert hashlib.sha256(sql.encode()).hexdigest() == (
        "af40bdb217298924ca9dd5bbd4cc247cbc1b6137c9e31da2c4691c5c7fa0e675")
    assert _generated_flag(state, "bridge_branch_account_customer").message == (
        "bridge bridge_branch_account_customer generated along hub_branch,link_account_branch,"
        "hub_account,link_account_customer,hub_customer: 2 link(s), validity by load date; "
        "rebuilt whole over the as-of spine (ADR-0016)")
    steps = state.artifacts.automatedv_yaml["bridge"]["bridge_branch_account_customer"]["steps"]
    assert all("zero_key_stage" not in step for step in steps)


def test_only_the_hubs_that_are_zero_keyed_are_left_out_on_a_longer_path() -> None:
    """Three links, two hubs walked through, one of them zero-keyed — from hand-made metadata."""
    model = DVModel.model_validate({
        "hubs": [{"name": f"hub_{n}", "business_key": f"{n}_id", "source_entity": n,
                  "description": ""} for n in ("a", "b", "c", "d")],
        "links": [{"name": f"link_{x}_{y}", "description": "",
                   "connected_hubs": [f"hub_{x}", f"hub_{y}"]}
                  for x, y in (("a", "b"), ("b", "c"), ("c", "d"))],
    })
    metadata: dict[str, Any] = {
        "hubs": {
            "hub_a": {"source_model": "stg_a", "src_pk": "A_HK"},
            "hub_b": {"source_model": "stg_b", "src_pk": "B_HK"},
            "hub_c": {"source_model": ["stg_c", "stg_c_zero_keys"], "src_pk": "C_HK"},
            "hub_d": {"source_model": ["stg_d", "stg_d_zero_keys"], "src_pk": "D_HK"},
        },
        "links": {
            f"link_{x}_{y}": {"src_pk": f"LINK_{x}_{y}_HK".upper(),
                              "src_fk": [f"{x}_HK".upper(), f"{y}_HK".upper()]}
            for x, y in (("a", "b"), ("b", "c"), ("c", "d"))
        },
        "staging": {
            "stg_c": {"source_binding": "declared"},
            "stg_c_zero_keys": {"source_binding": "generated"},
            "stg_d": {"source_binding": "declared"},
            "stg_d_zero_keys": {"source_binding": "generated"},
        },
    }
    path = "hub_a,link_a_b,hub_b,link_b_c,hub_c,link_c_d,hub_d"
    sql, meta = render_bridge(path, parse_bridge_path(path, model), model, metadata)
    assert sql.count("not in (select") == 1
    assert ("  and l2.C_HK not in (select z.C_HK from {{ ref('stg_c_zero_keys') }} z)"
            in sql.splitlines())
    hubs = [s for s in meta["steps"] if s["kind"] == "hub"]
    assert [s.get("zero_key_stage") for s in hubs] == [None, None, "stg_c_zero_keys", None]


# ── (b) a path that changes role inside a hub says so ─────────────────────────────────────
def test_a_path_that_enters_a_hub_by_one_role_and_leaves_by_another_has_a_note() -> None:
    assert bv.bridge_role_note(THROUGH, _model()) == NOTE
    assert bv.bridge_role_note(AC_T, _bank()) == (
        "enters hub_account without a role, leaves as counterparty")


def test_a_path_that_keeps_its_role_has_no_note() -> None:
    assert bv.bridge_role_note(AB_C, _bank()) is None
    assert bv.bridge_role_note(AC_T_ROLE, _bank()) is None  # leaves hub_account as it entered
    assert bv.bridge_role_note(ONE_LINK, _model()) is None  # one link: no hub is walked through
    assert bv.bridge_role_note("hub_customer,link_nope,hub_account", _bank()) is None


def test_the_decisions_line_says_it_beside_the_path() -> None:
    proposals = propose_bridge_paths(_bank())
    flags = {f.asset: f for f in bridge_proposal_flags(proposals, _bank())}
    message = flags[G_AC_T].message
    assert f'"{AC_T}" (enters hub_account without a role, leaves as counterparty)' in message
    assert message.count("(enters") == 1, "the sibling path keeps its role"


def test_pin_without_the_model_the_decisions_line_is_as_it_was() -> None:
    proposals = propose_bridge_paths(_bank())
    assert all("enters" not in f.message for f in bridge_proposal_flags(proposals))


async def test_the_generator_and_the_sign_off_carry_the_note_into_the_review() -> None:
    state = await CodeGeneratorAgent().run(VaultAgentState(
        dv_model=_model(), business_vault=BusinessVaultOptions(pit=True, **BOUNDS)))
    proposed = [f for f in state.flags if f.kind == FlagKind.BRIDGE_PROPOSED]
    assert any(f'"{THROUGH}" ({NOTE})' in f.message for f in proposed)
    from vault_agent.agents.orchestrator import apply_human_decision

    other = next(p.path for p in state.bridge_proposals if p.path != THROUGH)
    apply_human_decision(state, {"bridges": {other: False}})  # re-renders the decisions
    proposed = [f for f in state.flags if f.kind == FlagKind.BRIDGE_PROPOSED]
    assert any(f'"{THROUGH}" ({NOTE})' in f.message for f in proposed)


def test_the_pages_pending_list_carries_the_note_per_path() -> None:
    state = VaultAgentState(dv_model=_bank(), bridge_proposals=propose_bridge_paths(_bank()))
    pending = {entry["path"]: entry for entry in _pending_bridges(state)}
    assert pending[AC_T]["role_change"] == (
        "enters hub_account without a role, leaves as counterparty")
    assert pending[AC_T_ROLE]["role_change"] is None and pending[AB_C]["role_change"] is None


class _Declines:
    def confirm(self, console: Any, message: str, *, default: bool = False) -> bool:
        return False

    def text(self, console: Any, message: str) -> str:
        return ""


def test_the_terminals_question_shows_the_note_beside_the_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = VaultAgentState(dv_model=_bank(), bridge_proposals=propose_bridge_paths(_bank()))
    monkeypatch.setattr(cli, "_prompter", _Declines())
    out = io.StringIO()
    cli._collect_bridge_decision(Console(file=out, width=400), state)
    lines = out.getvalue().splitlines()
    [noted] = [ln for ln in lines if ln.strip().startswith("1. " + AC_T)
               and not ln.strip().startswith("1. " + AC_T_ROLE)]
    assert "enters hub_account without a role, leaves as counterparty" in noted
    assert all("enters" not in ln for ln in lines if AB_C in ln)


def test_the_zero_keys_are_left_out_beside_a_links_effectivity() -> None:
    """Added with the change: the clause belongs to the link's own `on`, before the join to the
    effectivity satellite's valid rows."""
    model = DVModel.model_validate({
        "hubs": [{"name": f"hub_{n}", "business_key": f"{n}_id", "source_entity": n,
                  "description": ""} for n in ("a", "b", "c")],
        "links": [{"name": f"link_{x}_{y}", "description": "",
                   "connected_hubs": [f"hub_{x}", f"hub_{y}"]}
                  for x, y in (("a", "b"), ("b", "c"))],
        "satellites": [{"name": "sat_b_c_eff", "parent": "link_b_c", "sat_type": "effectivity",
                        "attributes": ["effective from", "effective to"], "description": ""}],
    })
    metadata: dict[str, Any] = {
        "hubs": {"hub_a": {"source_model": "stg_a", "src_pk": "A_HK"},
                 "hub_b": {"source_model": ["stg_b", "stg_b_zero_keys"], "src_pk": "B_HK"},
                 "hub_c": {"source_model": "stg_c", "src_pk": "C_HK"}},
        "links": {"link_a_b": {"src_pk": "LINK_A_B_HK", "src_fk": ["A_HK", "B_HK"]},
                  "link_b_c": {"src_pk": "LINK_B_C_HK", "src_fk": ["B_HK", "C_HK"]}},
        "satellites": {"sat_b_c_eff": {"src_pk": "LINK_B_C_HK", "src_start_date": "EFFECTIVE_FROM",
                                       "src_end_date": "EFFECTIVE_TO"}},
        "staging": {"stg_b_zero_keys": {"source_binding": "generated"}},
    }
    path = "hub_a,link_a_b,hub_b,link_b_c,hub_c"
    sql, _ = render_bridge(path, parse_bridge_path(path, model), model, metadata)
    lines = sql.splitlines()
    at = lines.index("join {{ ref('link_b_c') }} l2")
    assert lines[at + 1:at + 5] == [
        "  on l2.B_HK = l1.B_HK",
        "  and l1.B_HK not in (select z.B_HK from {{ ref('stg_b_zero_keys') }} z)",
        "join valid_2 v2",
        "  on v2.LINK_PK = l2.LINK_B_C_HK and v2.AS_OF_DATE = b.AS_OF_DATE",
    ]
