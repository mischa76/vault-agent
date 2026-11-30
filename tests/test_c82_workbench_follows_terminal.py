"""C82 — the workbench follows a run that is answered in the terminal.
A run paused in the workbench and answered with `vault-agent resume` stayed `paused` in `run.json`
(only the workbench wrote it), and the serving process kept showing the state it had read before.
On every read of a paused run the workbench now asks the run folder: the pending pointer gone with
the final state beside the trace is `finished`, gone without it `discarded`, a crashed pointer
`crashed`; a paused run's state is the checkpoint database's, re-read when that file changed.
Keyless: the CLI tests' stub agents, the real checkpoints, the CLI through its runner."""
from __future__ import annotations

import contextlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from tests.test_cli import _sqlite_stub_agents
from tests.test_wp66_workbench_api import _project_with_inputs
from tests.test_wp71_resolution_checkpoint import LICENSE_KEY, _agents_with_a_pending_license
from vault_agent import cli
from vault_agent.graph import build_graph
from vault_agent.state import VaultAgentState
from vault_agent.ui.app import create_app

_OWNER = "customer=Jane Doe <jane@example.com>"


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    return tmp_path / "projects"


def _paused_run(client: TestClient) -> dict[str, Any]:
    pid = _project_with_inputs(client)
    run = client.post(f"/api/projects/{pid}/runs?wait=true",
                      json={"requirements": "req.md", "schema": "schema.yml"}).json()
    assert run["status"] == "paused"
    # the page has read the checkpoint: the serving process holds the paused state
    assert client.get(f"/api/runs/{run['id']}/checkpoint").status_code == 200
    return dict(run)


def _terminal(*args: str) -> Any:
    return CliRunner().invoke(cli.app, ["resume", *args])


def _listed_status(client: TestClient, run: dict[str, Any]) -> str:
    [summary] = client.get(f"/api/projects/{run['project']}").json()["runs"]
    return str(summary["status"])


def test_a_run_finalised_in_the_terminal_is_finished_in_the_serving_workbench(root: Path) -> None:
    client = TestClient(create_app(root))
    run = _paused_run(client)

    done = _terminal("--out", run["out_dir"], "--owner", _OWNER)
    assert done.exit_code == 0 and "run finalized" in done.output

    assert _listed_status(client, run) == "finished"          # the project's list, read first
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "finished" and meta["finished"] and meta["error"] is None
    [seen] = meta["terminal"]
    assert seen["status"] == "finished" and seen["noticed"]
    refused = client.get(f"/api/runs/{run['id']}/checkpoint")
    assert refused.status_code == 400 and "finished, not paused" in refused.json()["detail"]
    late = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true", json={"accept": True})
    assert late.status_code == 400 and "finished, not paused" in late.json()["detail"]
    # the final state is served: the terminal's answer is in it
    assert client.get(f"/api/runs/{run['id']}/model").status_code == 200
    state = VaultAgentState.model_validate_json(
        (Path(run["out_dir"]) / ".vault-agent" / "state.json").read_text(encoding="utf-8")
    )
    assert {"agent": "adr_author"} in state.decisions   # the node after the checkpoint ran
    # and a second read changes nothing
    assert client.get(f"/api/runs/{run['id']}").json() == meta


def test_a_workbench_started_later_reads_the_same(root: Path) -> None:
    run = _paused_run(TestClient(create_app(root)))
    assert _terminal("--out", run["out_dir"], "--owner", _OWNER).exit_code == 0

    fresh = TestClient(create_app(root))
    assert fresh.get(f"/api/runs/{run['id']}").json()["status"] == "finished"
    assert fresh.get(f"/api/runs/{run['id']}/model").status_code == 200
    assert fresh.get(f"/api/runs/{run['id']}/checkpoint").status_code == 400


def test_a_run_answered_in_the_terminal_and_paused_again_shows_its_new_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_graph", lambda: build_graph(_agents_with_a_pending_license()))
    client = TestClient(create_app(tmp_path / "projects"))
    run = _paused_run(client)
    assert client.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "resolution"

    again = _terminal("--out", run["out_dir"], "--no-link", LICENSE_KEY, "--accept")
    assert again.exit_code == 0, again.output

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "paused" and "terminal" not in meta
    cp = client.get(f"/api/runs/{run['id']}/checkpoint").json()
    assert cp["phase"] == "signoff" and cp["links"] == []
    assert any(i["kind"] == "contract_owner" for i in cp["items"])
    # and the workbench answers the checkpoint the terminal left
    done = client.post(f"/api/runs/{run['id']}/checkpoint?wait=true",
                       json={"accept": True, "owners": {"customer": "Jane <j@example.com>"}})
    assert done.status_code == 200 and done.json()["status"] == "finished"


def test_a_run_discarded_in_the_terminal_is_discarded(root: Path) -> None:
    client = TestClient(create_app(root))
    run = _paused_run(client)

    gone = _terminal("--out", run["out_dir"], "--discard")
    assert gone.exit_code == 0 and "Discarded" in gone.output

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "discarded" and meta["finished"]
    assert [t["status"] for t in meta["terminal"]] == ["discarded"]
    assert client.get(f"/api/runs/{run['id']}/checkpoint").status_code == 400
    assert _listed_status(client, run) == "discarded"
    fresh = TestClient(create_app(root))
    assert fresh.get(f"/api/runs/{run['id']}").json()["status"] == "discarded"


def test_a_run_that_crashed_in_the_terminal_is_crashed_and_continuable(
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

    crashed = _terminal("--out", run["out_dir"], "--owner", _OWNER)
    assert crashed.exit_code == 1

    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "crashed" and "the ADR author fell over" in meta["error"]
    assert meta["cli_equivalents"][-1] == f"vault-agent resume --out {run['out_dir']}"
    assert [t["status"] for t in meta["terminal"]] == ["crashed"]
    # continuable from the workbench, as its own crash is
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )
    resumed = client.post(f"/api/runs/{run['id']}/continue?wait=true")
    assert resumed.status_code == 200 and resumed.json()["status"] == "finished"


def test_an_untouched_paused_run_is_read_from_its_checkpoint_once(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(create_app(root))
    loads: list[str] = []
    plain = cli._paused_state

    async def counted(out: Path, thread_id: str) -> VaultAgentState:
        loads.append(thread_id)
        return await plain(out, thread_id)

    monkeypatch.setattr(cli, "_paused_state", counted)
    run = _paused_run(client)
    before = json.loads((Path(run["out_dir"]) / "run.json").read_text(encoding="utf-8"))

    for _ in range(3):
        assert client.get(f"/api/runs/{run['id']}/checkpoint").status_code == 200
        assert client.get(f"/api/runs/{run['id']}").json()["status"] == "paused"

    assert loads == []   # the state the run itself left is still the checkpoint's
    assert json.loads((Path(run["out_dir"]) / "run.json").read_text(encoding="utf-8")) == before


async def test_a_terminal_run_outside_a_workbench_leaves_no_state_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=False))
    )
    doc = tmp_path / "req.md"
    doc.write_text("# Requirements\n", encoding="utf-8")
    out = tmp_path / "out"

    _state, paused, _thread = await cli._run_pipeline(doc, out)

    assert not paused
    assert not (out / ".vault-agent" / "state.json").exists()


def test_the_workbenchs_own_answers_are_not_taken_for_a_terminals(root: Path) -> None:
    client = TestClient(create_app(root))
    first = _paused_run(client)
    done = client.post(f"/api/runs/{first['id']}/checkpoint?wait=true",
                       json={"accept": True, "owners": {"customer": "Jane <j@example.com>"}})
    assert done.json()["status"] == "finished" and "terminal" not in done.json()
    assert "terminal" not in client.get(f"/api/runs/{first['id']}").json()

    pid = first["project"]
    second = client.post(f"/api/projects/{pid}/runs?wait=true",
                         json={"requirements": "req.md", "schema": "schema.yml"}).json()
    gone = client.post(f"/api/runs/{second['id']}/checkpoint", json={"discard": True})
    assert gone.json()["status"] == "discarded" and "terminal" not in gone.json()


async def test_a_read_during_the_workbenchs_own_discard_does_not_follow_it(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vault_agent.ui.projects import ProjectStore
    from vault_agent.ui.runs import RunManager

    store = ProjectStore(root)
    pid = store.create("Bank demo")["id"]
    store.add_file(pid, "requirements", "req.md", "# Requirements\n\nA customer has a name.\n")
    manager = RunManager(store)
    run = await manager.start(pid, "req.md", None, None, wait=True)
    assert run["status"] == "paused"
    plain = cli._discard_pending
    seen: list[str] = []

    async def discard_with_a_read_behind_it(out_dir: Path, thread_id: str) -> None:
        await plain(out_dir, thread_id)
        seen.append(manager.read(run["id"])["status"])   # another request, pointer already gone

    monkeypatch.setattr(cli, "_discard_pending", discard_with_a_read_behind_it)
    meta = await manager.decide(run["id"], accept=False, discard=True, resolutions={},
                                owners={}, wait=True)

    assert seen == ["paused"]
    assert meta["status"] == "discarded" and "terminal" not in meta


async def _paused_in_a_manager(root: Path) -> tuple[Any, dict[str, Any]]:
    from vault_agent.ui.projects import ProjectStore
    from vault_agent.ui.runs import RunManager

    store = ProjectStore(root)
    pid = store.create("Bank demo")["id"]
    store.add_file(pid, "requirements", "req.md", "# Requirements\n\nA customer has a name.\n")
    manager = RunManager(store)
    run = await manager.start(pid, "req.md", None, None, wait=True)
    assert run["status"] == "paused"
    return manager, run


async def test_two_readers_at_once_follow_the_terminal_once(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The API's plain routes run in a thread pool: the page asks for the run and for its
    project at the same moment (seen in the browser walk as a 500)."""
    import threading
    from concurrent.futures import ThreadPoolExecutor

    manager, run = await _paused_in_a_manager(root)
    await cli._discard_pending(Path(run["out_dir"]), run["thread_id"])   # what `--discard` does
    both_inside = threading.Barrier(2)
    plain = cli._read_pending

    def read_pending_when_both_are_here(out_dir: Path) -> Any:
        with contextlib.suppress(threading.BrokenBarrierError):
            both_inside.wait(timeout=0.5)
        return plain(out_dir)

    monkeypatch.setattr(cli, "_read_pending", read_pending_when_both_are_here)
    writes: list[str] = []
    update = manager._update

    def counted(run_id: str, **fields: Any) -> dict[str, Any]:
        writes.append(fields["status"])
        return dict(update(run_id, **fields))

    monkeypatch.setattr(manager, "_update", counted)
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(manager.read, [run["id"], run["id"]])

    assert first["status"] == second["status"] == "discarded"
    assert writes == ["discarded"]   # the change is taken over once
    assert [t["status"] for t in manager.read(run["id"])["terminal"]] == ["discarded"]


async def test_the_record_is_never_half_written_for_a_reader(root: Path) -> None:
    import threading

    manager, run = await _paused_in_a_manager(root)
    stop = threading.Event()
    torn: list[BaseException] = []

    def reader() -> None:
        while not stop.is_set():
            try:
                manager._load(run["id"])
            except ValueError as exc:   # a JSONDecodeError: the file caught between two writes
                torn.append(exc)
                return

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        for n in range(400):
            manager._update(run["id"], note="x" * (n % 7) * 4000)
    finally:
        stop.set()
        thread.join()

    assert torn == []
