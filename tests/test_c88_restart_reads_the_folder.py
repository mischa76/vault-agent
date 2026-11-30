"""C88 — a workbench started again reads the run folder before it calls a run interrupted.
A server that goes down while a run works leaves the record at `running`. The next start took
that for a run nobody had touched since: it wrote a crashed pointer and called the run
`interrupted`. But a terminal's `resume` may have taken the run up meanwhile (C87 announces
exactly that) — and where it finalised the run, the restarted workbench showed the finished run
as interrupted, wrote a pointer for a thread that no longer exists, and its *Continue* failed
(„EmptyInputError"). Now a record at `running` whose folder holds no pointer and the final
state is a finished run. A run the terminal only brought to a checkpoint goes through
*Continue* once, as before. Beside it: the pointer the restart writes keeps the models the run
was started with. Keyless; the server's death is a record set back to `running` and a mark
whose process is gone."""
from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.test_c82_workbench_follows_terminal import _OWNER, _paused_run, _terminal
from tests.test_c85_answering_mark import _gone_pid, _mark_pointer, _pointer
from tests.test_cli import _sqlite_stub_agents
from vault_agent import cli
from vault_agent.graph import build_graph
from vault_agent.ui.app import create_app


def _died_while_answering(root: Path, **record: Any) -> dict[str, Any]:
    """A run whose sign-off the workbench was answering when its server went down: the record
    says `running`, the pointer carries the dead server's mark."""
    run = _paused_run(TestClient(create_app(root)))
    path = Path(run["out_dir"]) / "run.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**meta, "status": "running", **record}), encoding="utf-8")
    _mark_pointer(run["out_dir"], {"since": "2026-11-28T10:00:00+00:00", "pid": _gone_pid(),
                                   "host": socket.gethostname(), "by": "workbench"})
    return run


@pytest.fixture(autouse=True)
def _stub_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=True))
    )


def test_a_run_a_terminal_finalised_meanwhile_is_finished_after_the_restart(
    tmp_path: Path,
) -> None:
    root = tmp_path / "projects"
    run = _died_while_answering(root)
    assert _terminal("--out", run["out_dir"]).exit_code == 0   # takes the run up: the sign-off
    done = _terminal("--out", run["out_dir"], "--owner", _OWNER, "--accept")
    assert done.exit_code == 0 and "run finalized" in done.output

    restarted = TestClient(create_app(root))

    meta = restarted.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "finished" and meta["error"] is None and meta["finished"]
    assert [t["status"] for t in meta["terminal"]] == ["finished"]
    assert not (Path(run["out_dir"]) / ".vault-agent" / "pending.json").exists()
    assert restarted.get(f"/api/runs/{run['id']}/model").status_code == 200
    refused = restarted.post(f"/api/runs/{run['id']}/continue?wait=true")
    assert refused.status_code == 400 and "finished" in refused.json()["detail"]


def test_a_run_a_terminal_brought_to_a_checkpoint_is_continued_to_it_once(tmp_path: Path) -> None:
    """Unchanged, and pinned: the restart calls it interrupted, *Continue* reaches the
    checkpoint the terminal had reached."""
    root = tmp_path / "projects"
    run = _died_while_answering(root)
    assert _terminal("--out", run["out_dir"]).exit_code == 0

    restarted = TestClient(create_app(root))

    assert restarted.get(f"/api/runs/{run['id']}").json()["status"] == "interrupted"
    continued = restarted.post(f"/api/runs/{run['id']}/continue?wait=true")
    assert continued.status_code == 200 and continued.json()["status"] == "paused"
    assert restarted.get(f"/api/runs/{run['id']}/checkpoint").json()["phase"] == "signoff"


def test_a_run_nobody_touched_is_interrupted_as_before(tmp_path: Path) -> None:
    root = tmp_path / "projects"
    run = _died_while_answering(root)

    restarted = TestClient(create_app(root))

    meta = restarted.get(f"/api/runs/{run['id']}").json()
    assert meta["status"] == "interrupted" and "server stopped" in meta["error"]
    pointer = _pointer(run["out_dir"])
    assert pointer["phase"] == "crashed" and "answering" not in pointer


def test_the_pointer_the_restart_writes_keeps_the_runs_models(tmp_path: Path) -> None:
    """It dropped them: the continue that followed built its agents from the defaults."""
    root = tmp_path / "projects"
    pinned = {"primary_model": "a-pinned-model", "heavy_model": None,
              "anthropic_base_url": "https://gateway.example/v1"}
    run = _died_while_answering(root, llm=pinned)

    TestClient(create_app(root))

    assert _pointer(run["out_dir"])["llm"] == pinned
