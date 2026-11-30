"""C87 — `resume` reads the mark too, and the workbench sets it for its own work.
C85 closed one side of a window: a workbench no longer answers a run a terminal's `resume` works
on. From the other side it stood open — while the workbench's own modeler worked, the pointer
said `paused` and carried no mark, and a `vault-agent resume` in a terminal was taken, ran the
modeler a second time in its own process and lost its answer; two terminals on one run were the
same case. And where a mark's process was gone, `resume` continued the thread and said nothing
about the answer it could not apply. Now a mark whose process lives refuses the command (the
discard too), naming who is at work and since when; a mark whose process is gone is announced,
the run continues to its next checkpoint, the answer given with the command is not applied, and
the record lists a continue; the workbench marks the pointer while its own answer or continue
works. Keyless: the CLI tests' stub agents, the real checkpoints — the "other side at work" is a
stub agent that runs the terminal's command from a thread while it runs."""
from __future__ import annotations

import asyncio
import json
import os
import socket
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.test_c82_terminal_command_recorded import _crashed_run, _Typing
from tests.test_c82_workbench_follows_terminal import _OWNER, _paused_run, _terminal
from tests.test_c85_answering_mark import _gone_pid, _mark_pointer, _pointer
from tests.test_cli import _sqlite_stub_agents
from tests.test_wp71_resolution_checkpoint import LICENSE_KEY, _agents_with_a_pending_license
from vault_agent import cli
from vault_agent.graph import build_graph
from vault_agent.state import VaultAgentState
from vault_agent.ui.app import create_app

_OWNERS = {"customer": "Jane <j@example.com>"}


def _from_a_thread(
    agents: dict[str, object], node: str, ask: Callable[[], None], calls: list[str]
) -> dict[str, object]:
    """`agents` with `node` running `ask` once from a thread of its own while it works — a
    second process's command arriving in the middle of the first one's step."""
    inner = agents[node].run  # type: ignore[attr-defined]

    async def run(state: VaultAgentState) -> VaultAgentState:
        calls.append(node)
        if len(calls) == 1:
            await asyncio.to_thread(ask)
        return await inner(state)  # type: ignore[no-any-return]

    agents[node].run = run  # type: ignore[attr-defined]
    return agents


def _record(run: dict[str, Any]) -> dict[str, Any]:
    return dict(json.loads((Path(run["out_dir"]) / "run.json").read_text(encoding="utf-8")))


# ── the window C87 measured: the workbench has answered, its modeler works ─────────────────
def test_while_the_workbench_builds_the_model_a_terminals_resume_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    seen: dict[str, Any] = {}
    calls: list[str] = []

    def ask() -> None:
        seen["pointer"] = _pointer(run["out_dir"])
        seen["answer"] = _terminal("--out", run["out_dir"], "--owner", _OWNER, "--accept")
        seen["discard"] = _terminal("--out", run["out_dir"], "--discard")
        seen["after"] = _pointer(run["out_dir"])

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _from_a_thread(_agents_with_a_pending_license(), "dv2_modeler", ask, calls)))  # type: ignore[arg-type]
    run = _paused_run(client)

    answered = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                           json={"accept": True, "links": {LICENSE_KEY: False}})
    assert answered.status_code == 200, answered.text

    mark = seen["pointer"]["answering"]
    assert mark == {"since": mark["since"], "pid": os.getpid(), "host": socket.gethostname(),
                    "by": "workbench"}
    for refused in (seen["answer"], seen["discard"]):
        assert refused.exit_code == 1, refused.output
        assert "The workbench is at work on the run" in refused.output
        assert str(mark["pid"]) in refused.output and "pending.json" in refused.output
    assert seen["after"] == seen["pointer"]   # the refused commands changed nothing
    assert calls == ["dv2_modeler"]           # no second pass over the thread
    # the workbench has reached the sign-off: its mark is gone, the record holds its own answer
    meta = answered.json()
    assert meta["status"] == "paused" and meta["answering"] is None
    assert "answering" not in _pointer(run["out_dir"])
    assert "terminal_commands" not in meta
    assert [c["phase"] for c in meta["checkpoints"]] == ["resolution"]
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"
    # and now the terminal's answer is taken
    done = _terminal("--out", run["out_dir"], "--owner", _OWNER, "--accept")
    assert done.exit_code == 0 and "run finalized" in done.output


def test_while_the_workbench_continues_a_crashed_run_a_terminals_resume_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    run = _crashed_run(client, monkeypatch)
    seen: dict[str, Any] = {}
    calls: list[str] = []

    def ask() -> None:
        seen["pointer"] = _pointer(run["out_dir"])
        seen["continue"] = _terminal("--out", run["out_dir"])
        seen["discard"] = _terminal("--out", run["out_dir"], "--discard")

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _from_a_thread(_sqlite_stub_agents(block_signoff=True), "dv2_modeler", ask, calls)))

    continued = client.post(f"/api/runs/{run['id']}/continue?wait=true")
    assert continued.status_code == 200, continued.text

    assert seen["pointer"]["phase"] == "crashed"
    assert seen["pointer"]["answering"]["by"] == "workbench"
    for refused in (seen["continue"], seen["discard"]):
        assert refused.exit_code == 1 and "The workbench is at work on the run" in refused.output
    assert calls == ["dv2_modeler"]
    assert continued.json()["status"] == "paused" and continued.json()["answering"] is None
    assert "answering" not in _pointer(run["out_dir"])


def test_a_second_terminal_is_refused_while_the_first_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outside a workbench: one folder, two terminals."""
    out = tmp_path / "out"
    seen: dict[str, Any] = {}
    calls: list[str] = []

    def ask() -> None:
        seen["second"] = _terminal("--out", str(out), "--no-link", LICENSE_KEY, "--accept")

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _from_a_thread(_agents_with_a_pending_license(), "dv2_modeler", ask, calls)))  # type: ignore[arg-type]
    doc = tmp_path / "req.md"
    doc.write_text("# Requirements\n", encoding="utf-8")
    assert CliRunner().invoke(cli.app, ["run", str(doc), "--out", str(out)]).exit_code == 0

    first = _terminal("--out", str(out), "--no-link", LICENSE_KEY, "--accept")

    assert first.exit_code == 0, first.output
    assert seen["second"].exit_code == 1
    assert "Another `vault-agent resume` is at work on the run" in seen["second"].output
    assert calls == ["dv2_modeler"]
    assert "answering" not in _pointer(out)


def test_the_prompt_takes_no_answer_while_another_process_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A prompt that waited while the run was answered elsewhere: its answer, given into the
    other one's work, is refused — the mark is read again when the answer is there."""
    calls: list[str] = []
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _from_a_thread(_sqlite_stub_agents(block_signoff=True), "adr_author", lambda: None, calls)))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    mark = {"since": "2026-11-28T10:00:00+00:00", "pid": os.getppid(),
            "host": socket.gethostname(), "by": "workbench"}

    class Meanwhile(_Typing):
        def confirm(self, console: object, message: str, *, default: bool = False) -> bool:
            _mark_pointer(run["out_dir"], mark)   # the other side starts while this one types
            return True

    monkeypatch.setattr(cli, "_prompter", Meanwhile(confirm=True))
    refused = _terminal("--out", run["out_dir"], "--interactive")

    assert refused.exit_code == 1, refused.output
    assert "The workbench is at work on the run" in refused.output
    assert calls == [] and _pointer(run["out_dir"])["answering"] == mark
    assert "terminal_commands" not in _record(run)


# ── a mark nobody stands behind, met in the terminal ───────────────────────────────────────
def _stopped_at_work(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, passes: list[str]
) -> dict[str, Any]:
    """A run whose resolution checkpoint a terminal answered, the terminal stopped while its
    modeler worked, its process gone: the pointer says paused and carries that mark; the thread
    holds the decision and no model. `passes` gets a word for every later pass of the modeler."""
    stopped = {"once": False}
    paused: dict[str, Any] = {}

    def agents() -> dict[str, object]:
        stubs = _agents_with_a_pending_license()
        inner = stubs["dv2_modeler"].run  # type: ignore[attr-defined]

        async def run(state: VaultAgentState) -> VaultAgentState:
            if not stopped["once"]:
                stopped["once"] = True
                for _ in range(500):  # until the step before — the decision applied — is saved
                    saved = await cli._paused_state(Path(paused["out_dir"]), paused["thread_id"])
                    if not cli._paused_at_resolution(saved):
                        break
                    await asyncio.sleep(0.01)
                raise KeyboardInterrupt
            passes.append("modeler")
            return await inner(state)  # type: ignore[no-any-return]

        stubs["dv2_modeler"].run = run  # type: ignore[attr-defined]
        return stubs

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(agents()))  # type: ignore[arg-type]
    paused.update(_paused_run(client))
    stopped_command = _terminal("--out", paused["out_dir"], "--no-link", LICENSE_KEY, "--accept")
    assert stopped_command.exit_code != 0
    left = _pointer(paused["out_dir"])
    assert left["phase"] == "paused"
    _mark_pointer(paused["out_dir"], {**left["answering"], "pid": _gone_pid()})
    return paused


def test_an_answer_after_a_stopped_resume_continues_the_run_and_is_not_applied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until now the command was taken as an answer, the thread continued, the answer dropped
    without a word, and the record filed the line under a sign-off nobody had seen."""
    client = TestClient(create_app(tmp_path / "projects"))
    passes: list[str] = []
    run = _stopped_at_work(client, monkeypatch, passes)
    gone = _pointer(run["out_dir"])["answering"]["pid"]

    said = _terminal("--out", run["out_dir"], "--owner", _OWNER, "--accept")

    assert said.exit_code == 0, said.output
    assert "Continuing" in said.output and str(gone) in said.output
    assert "The answer given with this command is not applied" in said.output
    assert passes == ["modeler"]
    pointer = _pointer(run["out_dir"])
    assert pointer["phase"] == "paused" and "answering" not in pointer
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["answering"] is None
    cp = client.get(f"/api/runs/{run['id']}/checkpoint").json()
    assert cp["phase"] == "signoff" and cp["blocked"]   # no contract owner was assigned
    # the record: the stopped answer under its checkpoint, then one continue — no flags
    proceed = f"vault-agent resume --out {run['out_dir']}"
    assert [c["phase"] for c in meta["checkpoints"]] == ["resolution"]
    assert meta["cli_equivalents"][-1] == proceed
    assert meta["cli_equivalents"].count(proceed) == 1
    assert [t["command"] == proceed for t in meta["terminal_commands"]] == [False, True]


def test_the_continue_the_workbench_listed_is_not_listed_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    run = _stopped_at_work(client, monkeypatch, [])
    noticed = client.get(f"/api/runs/{run['id']}").json()
    proceed = f"vault-agent resume --out {run['out_dir']}"
    assert noticed["status"] == "interrupted" and noticed["cli_equivalents"][-1] == proceed

    assert _terminal("--out", run["out_dir"]).exit_code == 0

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["cli_equivalents"].count(proceed) == 1
    assert [t["status"] for t in meta["terminal"]] == ["interrupted", "paused"]


def test_a_prompt_after_a_stopped_resume_asks_at_the_checkpoint_the_run_reaches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until now the prompt read the thread's half-way state as a sign-off — decisions of a
    model that did not exist — before anything had run."""
    client = TestClient(create_app(tmp_path / "projects"))
    order: list[str] = []
    run = _stopped_at_work(client, monkeypatch, order)

    class Asked(_Typing):
        def confirm(self, console: object, message: str, *, default: bool = False) -> bool:
            order.append(message)
            return False

    monkeypatch.setattr(cli, "_prompter", Asked(confirm=False))
    said = _terminal("--out", run["out_dir"], "--interactive")

    assert said.exit_code == 0, said.output
    assert order == ["modeler", "Accept and finalize?"]
    assert "answering" not in _pointer(run["out_dir"])
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"


def test_a_stopped_resume_that_never_started_leaves_the_checkpoint_to_be_answered_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The process ended between its mark and its first step. Whether it did cannot be told
    from the mark, so the rule is the same: continue, apply nothing — the run pauses where it
    waited, and the answer is given again to a checkpoint that is shown."""
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    _mark_pointer(run["out_dir"], {"since": "2026-11-28T10:00:00+00:00", "pid": _gone_pid(),
                                   "host": socket.gethostname(), "by": "workbench"})

    said = _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept")

    assert said.exit_code == 0, said.output
    assert "the workbench that was answering it" in said.output
    assert "The answer given with this command is not applied" in said.output
    cp = client.get(f"/api/runs/{run['id']}/checkpoint").json()
    assert cp["phase"] == "resolution" and [link["key"] for link in cp["links"]] == [LICENSE_KEY]
    again = _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept")
    assert again.exit_code == 0 and "not applied" not in again.output
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"


def test_a_stopped_resume_does_not_keep_a_run_from_being_discarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    run = _stopped_at_work(client, monkeypatch, [])

    assert _terminal("--out", run["out_dir"], "--discard").exit_code == 0

    assert not (Path(run["out_dir"]) / ".vault-agent" / "pending.json").exists()
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "discarded"


def test_a_mark_from_another_machine_refuses_and_says_the_way_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    run = _paused_run(TestClient(create_app(tmp_path / "projects")))
    _mark_pointer(run["out_dir"], {"since": "2026-11-28T10:00:00+00:00", "pid": _gone_pid(),
                                   "host": "another-machine"})
    before = _pointer(run["out_dir"])

    refused = _terminal("--out", run["out_dir"], "--owner", _OWNER, "--accept")

    assert refused.exit_code == 1
    assert "Another `vault-agent resume` is at work on the run" in refused.output
    assert "another-machine" in refused.output and '"answering"' in refused.output
    assert _pointer(run["out_dir"]) == before


# ── the workbench's own mark ───────────────────────────────────────────────────────────────
def test_a_workbench_answer_that_fails_before_the_graph_runs_leaves_no_mark(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    before = _pointer(run["out_dir"])

    def no_agents() -> Any:
        raise RuntimeError("no key to build the agents with")

    monkeypatch.setattr(cli, "build_graph", no_agents)
    failed = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                         json={"accept": True, "owners": _OWNERS})

    assert failed.json()["status"] == "failed", failed.text
    assert _pointer(run["out_dir"]) == before


def test_a_cancel_while_the_workbench_answers_is_an_interrupted_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until now the cancelled answer left the record at `running` for as long as the server
    lived; with a mark of the server's own it would also have kept every terminal out."""
    def slow_after_the_answer() -> dict[str, object]:
        agents = _sqlite_stub_agents(block_signoff=True)
        inner = agents["adr_author"].run  # type: ignore[attr-defined]

        async def slow(state: VaultAgentState) -> VaultAgentState:
            await asyncio.sleep(3)
            return await inner(state)  # type: ignore[no-any-return]

        agents["adr_author"].run = slow  # type: ignore[attr-defined]
        return agents

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(slow_after_the_answer()))
    with TestClient(create_app(tmp_path / "projects")) as client:
        run = _paused_run(client)
        answered = client.post(f"/api/runs/{run['id']}/checkpoint",
                               json={"accept": True, "owners": _OWNERS})
        assert answered.json()["status"] == "running"
        time.sleep(1.0)  # past the checkpoint's node, inside the slow one
        assert _pointer(run["out_dir"])["answering"]["by"] == "workbench"

        cancelled = client.post(f"/api/runs/{run['id']}/cancel")

        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["status"] == "interrupted"
        pointer = _pointer(run["out_dir"])
        assert pointer["phase"] == "crashed" and "answering" not in pointer
        monkeypatch.setattr(
            cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
        )
        done = _terminal("--out", run["out_dir"])
        assert done.exit_code == 0 and "run finalized" in done.output
        assert client.get(f"/api/runs/{run['id']}").json()["status"] == "finished"


def test_another_workbenchs_mark_is_shown_and_this_ones_own_is_not_a_terminals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    other = {"since": "2026-11-28T10:00:00+00:00", "pid": os.getppid(),
             "host": socket.gethostname(), "by": "workbench"}
    _mark_pointer(run["out_dir"], other)

    assert client.get(f"/api/runs/{run['id']}").json()["answering"] == other
    refused = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                          json={"accept": True, "owners": _OWNERS})
    assert refused.status_code == 409
    assert "another workbench is at work on run" in refused.json()["detail"]

    _mark_pointer(run["out_dir"], {**other, "pid": os.getpid()})
    assert client.get(f"/api/runs/{run['id']}").json()["answering"] is None


def test_a_mark_says_who_set_it_and_one_that_does_not_is_a_terminals() -> None:
    plain = {"since": "2026-11-28T10:00:00+00:00", "pid": 7, "host": "here"}
    assert cli._answering({"answering": plain}) == {**plain, "by": "terminal"}
    assert cli._answering({"answering": {**plain, "by": "workbench"}})["by"] == "workbench"  # type: ignore[index]
    assert cli._answering({"answering": {**plain, "by": "someone"}})["by"] == "terminal"  # type: ignore[index]
