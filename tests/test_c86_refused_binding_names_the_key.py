"""C86 — a link bound by its name and refused for a hub key's column is told which key is missing.
WP136 tells a link no relation offers which key its relation lacks. A link named like its table
never got there: the name rule bound its stage to `WorkOrderRouting`, the binding was refused
because the table carries no `PRODUCTNUMBER` (`hub_product` is keyed on the natural key, and
nothing leads from `WorkOrderRouting.ProductID` to `Product`), and the review said what the stage
lacks but not what would supply it — on the chain of 2026-11-27 at three sign-offs, with one hand
view for the build. Replayed at zero cost on that chain's stored runs, the declared key and the
inferred key accepted by one yes each let the binding stand. The disclosure is now told for a
refused binding too, where every column the refusal names is the key of a hub the relation
declares no key into and carries a column named like. Written first. Keyless."""
from __future__ import annotations

from typing import Any

from tests.test_wp136_link_key_not_declared import (
    _flags,
    _joins,
    _payload,
    _relation,
    _run,
    _schemas,
    _stage,
    _state,
)
from vault_agent.agents.orchestrator import apply_link_decision
from vault_agent.link_proposal import collect_link_proposals
from vault_agent.state import FlagKind, VaultAgentState

LINK = "link_work_order_routing"   # named like its table: the name rule binds its stage
STAGE = "stg_work_order_routing"
HUBS = ["hub_work_order", "hub_product", "hub_location"]


def _routing() -> dict[str, Any]:
    return _payload(LINK, HUBS)


async def test_a_link_bound_by_its_name_and_refused_is_told_which_key_is_missing() -> None:
    state = await _run(_state(_schemas()), _routing())

    [refused] = _flags(state, FlagKind.BINDING_REJECTED)
    assert (refused.asset, refused.reason) == (STAGE, "WorkOrderRouting")
    assert _stage(state, STAGE)["source_binding"] == "inferred"
    [gap] = _flags(state, FlagKind.LINK_KEY_MISSING)
    assert (gap.asset, gap.reason) == (LINK, "WorkOrderRouting")
    assert "hub_product" in gap.message and "PRODUCTNUMBER" in gap.message
    assert "WorkOrderRouting.ProductID is named like Product.ProductID" in gap.message
    assert "infer-keys" in gap.message and "declare the foreign key" in gap.message
    assert "hub_location" not in gap.message.split("declares no foreign key into")[1]


async def test_the_key_it_names_lets_the_binding_stand_declared_or_accepted() -> None:
    for state in (
        await _run(_state(_schemas(declared=True)), _routing()),
        await _run(_state(_schemas(inferred=True), yes=True), _routing()),
    ):
        stage = _stage(state, STAGE)
        assert (stage["source_binding"], _relation(stage)) == ("declared", "WorkOrderRouting")
        assert _joins(stage) == {"Product": "PRODUCTID", "Location": "LOCATIONID"}
        assert not _flags(state, FlagKind.BINDING_REJECTED)
        assert not _flags(state, FlagKind.LINK_KEY_MISSING)


async def test_a_refusal_that_names_a_column_the_key_would_not_supply_is_told_nothing() -> None:
    """The location's declared key was declined at the checkpoint: the relation still offers
    the hub, nothing translates its key, and the refusal names `NAME` beside `PRODUCTNUMBER`.
    The product's key alone would not let the binding stand — so nothing promises that."""
    state = VaultAgentState.model_validate(_state(_schemas()).model_dump())
    state.link_proposals = type(state.link_proposals)()
    collect_link_proposals(state)
    apply_link_decision(state, {"accept": True, "links": {"WorkOrderRouting.LocationID": False}})

    state = await _run(state, _routing())

    [refused] = _flags(state, FlagKind.BINDING_REJECTED)
    assert refused.asset == STAGE and "NAME" in refused.message
    assert not _flags(state, FlagKind.LINK_KEY_MISSING)


async def test_a_refused_link_whose_relation_carries_no_such_column_is_told_nothing() -> None:
    schemas = _schemas()
    routing = schemas[3]
    schemas[3] = routing.model_copy(update={
        "columns": [c for c in routing.columns if c.name != "ProductID"],
    })

    state = await _run(_state(schemas), _routing())

    assert [f.asset for f in _flags(state, FlagKind.BINDING_REJECTED)] == [STAGE]
    assert not _flags(state, FlagKind.LINK_KEY_MISSING)


async def test_the_unoffered_link_is_told_as_before() -> None:
    """WP136's own case — a link named apart from every table — in the words it had."""
    state = await _run(_state(_schemas()))
    [gap] = _flags(state, FlagKind.LINK_KEY_MISSING)
    assert gap.asset == "link_work_order_operation"
    assert "and no declared relation offers that" in gap.message
