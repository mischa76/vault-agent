"""C85 — a run a terminal is answering is shown as that, and takes no second answer.
While `vault-agent resume` worked on a paused run — the modeler building, for minutes — the
pending pointer still said `paused`, and the workbench read the thread's half-way state as a
sign-off checkpoint: decisions of a model that did not exist yet, with the buttons to answer
them. An answer given there started a second pass over the same thread. `resume` now marks the
pointer for as long as it works (`answering`: since when, which process, which machine) and
takes the mark away once the outputs of the next pause are written; the workbench shows a marked
run as being answered and refuses a decision, a continue and a delete with a `409` that carries
the mark. A mark whose process is gone is an interrupted run, continuable as a crashed one is.
Keyless: the CLI tests' stub agents, the real checkpoints, the CLI through its runner — the
"terminal at work" is a stub agent that asks the workbench while it runs."""
from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.test_c82_terminal_command_recorded import _crashed_run, _Typing
from tests.test_c82_workbench_follows_terminal import _OWNER, _paused_run, _terminal
from tests.test_cli import _sqlite_stub_agents
from tests.test_wp66_workbench_api import _project_with_inputs
from tests.test_wp71_resolution_checkpoint import LICENSE_KEY, _agents_with_a_pending_license
from vault_agent import cli
from vault_agent.graph import build_graph
from vault_agent.state import VaultAgentState
from vault_agent.ui.app import create_app

_OWNERS = {"customer": "Jane <j@example.com>"}


def _pointer(out_dir: str | Path) -> dict[str, Any]:
    path = Path(out_dir) / ".vault-agent" / "pending.json"
    return dict(json.loads(path.read_text(encoding="utf-8")))


def _mark_pointer(out_dir: str | Path, mark: object) -> None:
    path = Path(out_dir) / ".vault-agent" / "pending.json"
    path.write_text(json.dumps({**_pointer(out_dir), "answering": mark}), encoding="utf-8")


def _gone_pid() -> int:
    """The number of a process that has ended and been collected."""
    done = subprocess.Popen([sys.executable, "-c", "pass"])
    done.wait()
    return done.pid


def _asking(
    agents: dict[str, object], node: str, ask: Callable[[], None], calls: list[str]
) -> dict[str, object]:
    """`agents` with `node` asking the workbench once, while it runs — the terminal at work."""
    inner = agents[node].run  # type: ignore[attr-defined]

    async def run(state: VaultAgentState) -> VaultAgentState:
        calls.append(node)
        if len(calls) == 1:
            ask()
        return await inner(state)  # type: ignore[no-any-return]

    agents[node].run = run  # type: ignore[attr-defined]
    return agents


# ── the window C85 measured: the terminal has answered, its modeler works ──────────────────
def test_while_a_terminal_builds_the_model_the_workbench_offers_no_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    seen: dict[str, Any] = {}
    calls: list[str] = []

    def ask() -> None:
        url = f"/api/runs/{run['id']}"
        seen["run"] = client.get(url).json()
        seen["checkpoint"] = client.get(f"{url}/checkpoint")
        seen["accept"] = client.post(f"{url}/checkpoint?wait=true",
                                     json={"accept": True, "owners": _OWNERS})
        seen["discard"] = client.post(f"{url}/checkpoint", json={"discard": True})
        seen["pointer"] = _pointer(run["out_dir"])

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _asking(_agents_with_a_pending_license(), "dv2_modeler", ask, calls)))  # type: ignore[arg-type]
    run = _paused_run(client)
    assert client.get(f"/api/runs/{run['id']}").json()["answering"] is None

    answered = _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept")
    assert answered.exit_code == 0, answered.output

    mark = seen["run"]["answering"]
    assert seen["run"]["status"] == "paused"
    assert mark == {"since": mark["since"], "pid": os.getpid(), "host": socket.gethostname(),
                    "by": "terminal"}   # C87: the mark says who set it
    assert mark["since"] and seen["pointer"]["answering"] == mark
    for refused in (seen["checkpoint"], seen["accept"], seen["discard"]):
        assert refused.status_code == 409, refused.text
        assert refused.json()["answering"] == mark
        assert "is at work on run" in refused.json()["detail"]
    assert calls == ["dv2_modeler"]   # no second pass over the thread
    # the terminal has reached the sign-off: the mark is gone, the checkpoint is the real one
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["answering"] is None
    assert "answering" not in _pointer(run["out_dir"])
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"
    done = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                       json={"accept": True, "owners": _OWNERS})
    assert done.status_code == 200 and done.json()["status"] == "finished"
    assert [c["phase"] for c in done.json()["checkpoints"]] == ["resolution", "signoff"]


def test_the_mark_stays_until_the_outputs_of_the_next_pause_are_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    run = _paused_run(TestClient(create_app(tmp_path / "projects")))
    marked: list[bool] = []
    plain = cli.write_outputs

    def write(state: VaultAgentState, out_dir: Path) -> dict[str, int]:
        marked.append("answering" in _pointer(out_dir))
        return plain(state, out_dir)

    monkeypatch.setattr(cli, "write_outputs", write)
    assert _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept").exit_code == 0

    assert marked == [True]
    assert "answering" not in _pointer(run["out_dir"])


def test_a_terminal_finalising_a_run_is_shown_until_the_run_is_finished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    seen: dict[str, Any] = {}

    def ask() -> None:
        seen["run"] = client.get(f"/api/runs/{run['id']}").json()
        seen["accept"] = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                                     json={"accept": True, "owners": _OWNERS})

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _asking(_sqlite_stub_agents(block_signoff=True), "adr_author", ask, [])))
    run = _paused_run(client)

    assert _terminal("--out", run["out_dir"], "--owner", _OWNER).exit_code == 0

    assert seen["run"]["status"] == "paused" and seen["run"]["answering"]["pid"] == os.getpid()
    assert seen["accept"].status_code == 409 and seen["accept"].json()["answering"]
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "finished" and meta["answering"] is None


def test_answers_typed_at_the_prompt_mark_the_run_while_the_pipeline_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    seen: dict[str, Any] = {}

    def ask() -> None:
        seen["run"] = client.get(f"/api/runs/{run['id']}").json()

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _asking(_sqlite_stub_agents(block_signoff=True), "adr_author", ask, [])))
    run = _paused_run(client)
    monkeypatch.setattr(cli, "_prompter", _Typing(confirm=True))

    assert _terminal("--out", run["out_dir"], "--interactive").exit_code == 0

    assert seen["run"]["answering"]["pid"] == os.getpid()
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "finished"


def test_a_crashed_run_a_terminal_continues_is_not_continued_discarded_or_deleted_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(tmp_path / "projects"))
    run = _crashed_run(client, monkeypatch)
    seen: dict[str, Any] = {}

    def ask() -> None:
        url = f"/api/runs/{run['id']}"
        seen["run"] = client.get(url).json()
        seen["continue"] = client.post(f"{url}/continue?wait=true")
        seen["discard"] = client.post(f"{url}/checkpoint", json={"discard": True})
        seen["delete"] = client.delete(url)

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _asking(_sqlite_stub_agents(block_signoff=True), "dv2_modeler", ask, [])))

    assert _terminal("--out", run["out_dir"]).exit_code == 0

    assert seen["run"]["status"] == "crashed" and seen["run"]["answering"]["pid"] == os.getpid()
    for refused in (seen["continue"], seen["discard"], seen["delete"]):
        assert refused.status_code == 409, refused.text
        assert refused.json()["answering"] == seen["run"]["answering"]
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["answering"] is None
    assert "answering" not in _pointer(run["out_dir"])


def test_a_run_outside_a_workbench_carries_the_mark_while_it_is_answered_and_not_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    seen: dict[str, Any] = {}

    def ask() -> None:
        seen["pointer"] = _pointer(out)

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(
        _asking(_agents_with_a_pending_license(), "dv2_modeler", ask, [])))  # type: ignore[arg-type]
    doc = tmp_path / "req.md"
    doc.write_text("# Requirements\n", encoding="utf-8")
    assert CliRunner().invoke(cli.app, ["run", str(doc), "--out", str(out)]).exit_code == 0
    before = _pointer(out)
    assert "answering" not in before

    assert _terminal("--out", str(out), "--no-link", LICENSE_KEY, "--accept").exit_code == 0

    assert seen["pointer"]["answering"]["pid"] == os.getpid()
    assert _pointer(out) == before   # paused again, at the sign-off: the pointer as it was


# ── a mark nobody stands behind ────────────────────────────────────────────────────────────
def test_a_mark_whose_process_is_gone_is_an_interrupted_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A `resume` stopped while its modeler worked — Ctrl-C, a closed terminal, a kill: the
    thread holds work and nobody is at it. Until now the workbench went on showing a sign-off."""
    stopped = {"once": False}

    def agents() -> dict[str, object]:
        stubs = _agents_with_a_pending_license()
        inner = stubs["dv2_modeler"].run  # type: ignore[attr-defined]

        async def run(state: VaultAgentState) -> VaultAgentState:
            if not stopped["once"]:
                stopped["once"] = True
                # stopped at work: once the step before this one — the decision applied — is
                # in the checkpoint database (it is written beside the running step)
                for _ in range(500):
                    saved = await cli._paused_state(Path(paused["out_dir"]), paused["thread_id"])
                    if not cli._paused_at_resolution(saved):
                        break
                    await asyncio.sleep(0.01)
                raise KeyboardInterrupt
            return await inner(state)  # type: ignore[no-any-return]

        stubs["dv2_modeler"].run = run  # type: ignore[attr-defined]
        return stubs

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(agents()))  # type: ignore[arg-type]
    client = TestClient(create_app(tmp_path / "projects"))
    run = paused = _paused_run(client)

    assert _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept").exit_code != 0
    left = _pointer(run["out_dir"])
    assert left["phase"] == "paused" and left["answering"]["pid"] == os.getpid()
    # the process that left the mark is gone (here: its number replaced by one that has ended)
    _mark_pointer(run["out_dir"], {**left["answering"], "pid": _gone_pid()})

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "interrupted" and meta["answering"] is None
    assert "ended before the run reached its next checkpoint" in meta["error"]
    assert meta["cli_equivalents"][-1] == f"vault-agent resume --out {run['out_dir']}"
    assert [t["status"] for t in meta["terminal"]] == ["interrupted"]
    assert client.get(f"/api/runs/{run['id']}").json() == meta   # taken over once
    refused = client.get(f"/api/runs/{run['id']}/checkpoint")
    assert refused.status_code == 400 and "interrupted, not paused" in refused.json()["detail"]
    # continued from the workbench, as its own interrupted run is: the modeler runs, sign-off
    continued = client.post(f"/api/runs/{run['id']}/continue?wait=true")
    assert continued.status_code == 200 and continued.json()["status"] == "paused"
    assert "answering" not in _pointer(run["out_dir"])
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"


def test_a_gone_mark_on_a_run_that_waits_at_its_checkpoint_continues_to_that_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The process ended between the mark and the first step: nothing was worked on."""
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    _mark_pointer(run["out_dir"], {"since": "2026-11-28T10:00:00+00:00", "pid": _gone_pid(),
                                   "host": socket.gethostname()})

    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "interrupted"
    continued = client.post(f"/api/runs/{run['id']}/continue?wait=true")

    assert continued.status_code == 200 and continued.json()["status"] == "paused"
    cp = client.get(f"/api/runs/{run['id']}/checkpoint").json()
    assert cp["phase"] == "resolution" and [link["key"] for link in cp["links"]] == [LICENSE_KEY]


def test_a_terminal_that_takes_an_interrupted_run_up_again_is_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    _mark_pointer(run["out_dir"], {"since": "2026-11-28T10:00:00+00:00", "pid": _gone_pid(),
                                   "host": socket.gethostname()})
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "interrupted"

    # C87: the terminal continues the run and applies no answer — it pauses where it waited
    assert _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept").exit_code == 0

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["error"] is None and meta["answering"] is None
    assert [t["status"] for t in meta["terminal"]] == ["interrupted", "paused"]
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "resolution"
    assert _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept").exit_code == 0
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"


def test_a_mark_from_another_machine_counts_and_is_not_judged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    mark = {"since": "2026-11-28T10:00:00+00:00", "pid": _gone_pid(), "host": "another-machine"}
    _mark_pointer(run["out_dir"], mark)

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["answering"] == {**mark, "by": "terminal"}
    refused = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                          json={"accept": True, "owners": _OWNERS})
    assert refused.status_code == 409 and "another-machine" in refused.json()["detail"]


@pytest.mark.parametrize("mark", [
    "yes", {}, {"since": "2026-11-28T10:00:00+00:00"}, {"since": 1, "pid": "x", "host": None},
    {"since": "2026-11-28T10:00:00+00:00", "pid": True, "host": "here"},
])
def test_an_entry_that_is_no_mark_is_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mark: object
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    _mark_pointer(run["out_dir"], mark)

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["answering"] is None
    assert client.get(f"/api/runs/{run['id']}/checkpoint").status_code == 200


def test_who_can_be_asked_whether_it_still_runs() -> None:
    here = {"since": "2026-11-28T10:00:00+00:00", "host": socket.gethostname()}
    assert cli._answerer_gone({**here, "pid": os.getpid()}) is False
    assert cli._answerer_gone({**here, "pid": _gone_pid()}) is True
    assert cli._answerer_gone({**here, "pid": _gone_pid(), "host": "another-machine"}) is False
    # the system's first process: there, and (outside a container) another user's
    assert cli._answerer_gone({**here, "pid": 1}) is False


def test_a_pointer_that_cannot_be_read_says_nothing_about_who_is_at_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    (Path(run["out_dir"]) / ".vault-agent" / "pending.json").write_text("{ not", encoding="utf-8")

    meta = client.get(f"/api/runs/{run['id']}").json()

    assert meta["status"] == "paused" and meta["answering"] is None


# ── a resume that does not get to work leaves no mark ──────────────────────────────────────
def test_a_resume_that_fails_before_the_graph_runs_leaves_the_checkpoint_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    before = _pointer(run["out_dir"])

    def no_agents() -> Any:
        raise RuntimeError("no key to build the agents with")

    monkeypatch.setattr(cli, "build_graph", no_agents)
    failed = _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept")
    assert failed.exit_code == 1 and "no key to build the agents with" in failed.output

    assert _pointer(run["out_dir"]) == before
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and meta["answering"] is None
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "resolution"


def test_a_refused_command_leaves_no_mark(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    run = _paused_run(TestClient(create_app(tmp_path / "projects")))
    before = _pointer(run["out_dir"])

    assert _terminal("--out", run["out_dir"], "--owner", "no equals sign").exit_code == 1

    assert _pointer(run["out_dir"]) == before


def test_a_crash_in_the_terminal_leaves_the_crashed_pointer_without_a_mark(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def agents() -> dict[str, object]:
        stubs = _sqlite_stub_agents(block_signoff=True)

        async def fail(state: VaultAgentState) -> VaultAgentState:
            raise RuntimeError("the ADR author fell over")

        stubs["adr_author"].run = fail  # type: ignore[attr-defined]
        return stubs

    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(agents()))  # type: ignore[arg-type]
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)

    assert _terminal("--out", run["out_dir"], "--owner", _OWNER).exit_code == 1

    left = _pointer(run["out_dir"])
    assert left["phase"] == "crashed" and "answering" not in left
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "crashed" and meta["answering"] is None


# ── the pointer as a file ──────────────────────────────────────────────────────────────────
def test_the_pointer_is_never_half_written_for_a_reader(tmp_path: Path) -> None:
    """The workbench reads the pointer on every read of a run a terminal may be writing."""
    out = tmp_path / "out"
    cli._write_pending(out, "thread-1", tmp_path / "req.md")
    stop = threading.Event()
    torn: list[BaseException] = []

    def reader() -> None:
        while not stop.is_set():
            try:
                cli._read_pending(out)
            except ValueError as exc:   # the file caught between truncation and the last byte
                torn.append(exc)
                return

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        for n in range(300):
            cli._write_pending(out, "thread-1", tmp_path / "req.md",
                               phase=cli.PENDING_CRASHED, error="x" * (n % 7) * 40_000)
            cli._mark_answering(out)
            cli._unmark_answering(out)
    finally:
        stop.set()
        thread.join()

    assert torn == []
    assert [p.name for p in (out / ".vault-agent").iterdir()] == ["pending.json"]


def test_only_the_process_that_set_a_mark_takes_it_away(tmp_path: Path) -> None:
    out = tmp_path / "out"
    cli._write_pending(out, "thread-1", tmp_path / "req.md")
    other = {"since": "2026-11-28T10:00:00+00:00", "pid": os.getpid() + 1,
             "host": socket.gethostname()}
    _mark_pointer(out, other)

    cli._unmark_answering(out)
    assert _pointer(out)["answering"] == other

    cli._mark_answering(out)   # a resume that starts takes the run over
    assert _pointer(out)["answering"]["pid"] == os.getpid()
    cli._unmark_answering(out)
    assert "answering" not in _pointer(out)
    cli._clear_pending(out)
    cli._mark_answering(out)   # nothing to mark, and no pointer made of it
    assert not (out / ".vault-agent" / "pending.json").exists()


# ── seen beside it: a crashed run continued in a terminal lost its pinned models ────────────
def test_a_crashed_run_continued_in_the_terminal_keeps_its_models_at_the_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pointer written where the continued run reaches its checkpoint dropped `llm`: the
    answer that followed ran on the default models and the default endpoint."""
    repaired = {"yes": False}

    def agents(*_a: object, **_k: object) -> dict[str, object]:
        stubs = _sqlite_stub_agents(block_signoff=True)
        if not repaired["yes"]:
            async def fail(state: VaultAgentState) -> VaultAgentState:
                raise RuntimeError("the modeler fell over")

            stubs["dv2_modeler"].run = fail  # type: ignore[attr-defined]
        return stubs

    monkeypatch.setattr(cli, "default_agents", agents)
    monkeypatch.setattr(cli, "build_graph", lambda agents_=None: build_graph(agents()))  # type: ignore[arg-type]
    client = TestClient(create_app(tmp_path / "projects"))
    pid = _project_with_inputs(client)
    run = client.post(f"/api/projects/{pid}/runs?wait=true", json={
        "requirements": "req.md", "schema": "schema.yml", "primary_model": "stub-primary",
        "anthropic_base_url": "http://proxy.local:8080",
    }).json()
    assert run["status"] == "crashed", run
    pinned = _pointer(run["out_dir"])["llm"]
    assert pinned["primary_model"] == "stub-primary"
    repaired["yes"] = True

    continued = _terminal("--out", run["out_dir"])
    assert continued.exit_code == 0 and "Paused at the human-in-the-loop" in continued.output

    assert _pointer(run["out_dir"])["llm"] == pinned
