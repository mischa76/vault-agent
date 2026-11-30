"""C91 (c) — the sentence beside the alias. A sign-off alias maps a stage column onto a column of
the bound relation; the check sees that the relation has the column, not what it means. An alias
onto an id where the hub is keyed on a number was accepted and every row of the link joined no
hub (67 131 of 67 131). Since C91 (b) the build warns; this says it where the alias is typed —
the prompt here, the workbench's bindings section in the frontend's test. Committed red before
the change. Keyless."""
from __future__ import annotations

import io

import pytest
from rich.console import Console

from tests.test_wp82_bindings_at_sign_off import _generated, _Prompter
from vault_agent import cli


async def test_the_prompt_says_what_an_alias_must_mean_before_it_asks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    state = await _generated()
    monkeypatch.setattr("vault_agent.cli._prompter", _Prompter([]))
    out = io.StringIO()
    cli._collect_binding_decision(Console(file=out, width=400), state)
    text = out.getvalue()
    assert text.count(cli.ALIAS_CAUTION) == 1, "once, not per stage"
    assert text.index(cli.ALIAS_CAUTION) < text.index("stg_store")
    for phrase in ("same meaning", "joins no hub", "foreign key", "link_keys.yml"):
        assert phrase in cli.ALIAS_CAUTION, phrase


async def test_a_run_with_no_stage_to_bind_says_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    state = await _generated()
    state.flags = []
    state.artifacts.automatedv_yaml["staging"] = {}
    monkeypatch.setattr("vault_agent.cli._prompter", _Prompter([]))
    out = io.StringIO()
    assert cli._collect_binding_decision(Console(file=out, width=400), state) == {}
    assert out.getvalue() == ""
