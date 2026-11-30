"""C50 — an input a run has read is not replaced.
`ProjectStore.add_file` wrote the content over an input of the same name whatever had read it: the
run's record and its CLI equivalent then named a file holding another schema. A name a run of the
project references is now refused (409) with the runs that read it and a name that is free; the
three source routes refuse before the database is read. Keyless, on the CLI tests' stub agents."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
import yaml
from fastapi.testclient import TestClient

from tests.test_cli import _sqlite_stub_agents
from tests.test_wp66_workbench_api import _SCHEMA, _project_with_inputs
from vault_agent import cli
from vault_agent.graph import build_graph
from vault_agent.ui.app import create_app
from vault_agent.ui.projects import InputInUseError, ProjectStore

ENV = "VAULT_AGENT_SOURCE_URL"
_PROFILING = yaml.safe_dump({"tables": [{"table": "Customer", "columns": [
    {"name": "CustomerID", "uniqueness_ratio": 1.0, "null_ratio": 0.0, "distinct_count": 3},
]}]})
_OTHER = {
    "req.md": ("requirements", "# Another document\n\nREQ-9: something else.\n"),
    "schema.yml": ("schema", _SCHEMA.replace("Customer", "Employee")),
    "prof.yml": ("profiling", _PROFILING.replace("Customer", "Employee")),
}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv(ENV, raising=False)
    monkeypatch.setattr(
        cli, "build_graph", lambda: build_graph(_sqlite_stub_agents(block_signoff=False))
    )
    return TestClient(create_app(tmp_path / "projects"))


def _project_with_a_run(client: TestClient) -> tuple[str, str]:
    """A project whose finished run read `req.md`, `schema.yml` and `prof.yml`."""
    pid = _project_with_inputs(client)
    r = client.post(f"/api/projects/{pid}/files",
                    json={"kind": "profiling", "name": "prof.yml", "content": _PROFILING})
    assert r.status_code == 201, r.text
    r = client.post(f"/api/projects/{pid}/runs?wait=true",
                    json={"requirements": "req.md", "schema": "schema.yml",
                          "profiling": "prof.yml"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "finished", r.json().get("error")
    return pid, r.json()["id"]


def _inputs(tmp_path: Path, pid: str) -> dict[str, str]:
    folder = tmp_path / "projects" / pid / "inputs"
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(folder.iterdir())}


def _post(client: TestClient, pid: str, name: str, content: str | None = None) -> Any:
    kind, other = _OTHER[name if name in _OTHER else "schema.yml"]
    return client.post(f"/api/projects/{pid}/files",
                       json={"kind": kind, "name": name, "content": content or other})


# ── the upload ────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("name", list(_OTHER))
def test_an_input_a_run_has_read_is_not_replaced(
    client: TestClient, tmp_path: Path, name: str
) -> None:
    pid, run = _project_with_a_run(client)
    before = _inputs(tmp_path, pid)
    listed = client.get(f"/api/projects/{pid}").json()["files"]

    r = _post(client, pid, name)

    assert r.status_code == 409, r.text
    stem, _, suffix = name.rpartition(".")
    assert r.json()["in_use"] == {"name": name, "readers": [run], "free_name": f"{stem}_2.{suffix}"}
    assert name in r.json()["detail"] and run in r.json()["detail"]
    assert _inputs(tmp_path, pid) == before
    assert client.get(f"/api/projects/{pid}").json()["files"] == listed


def test_the_offered_name_is_free_and_takes_the_file(client: TestClient, tmp_path: Path) -> None:
    pid, _ = _project_with_a_run(client)
    before = _inputs(tmp_path, pid)
    offered = _post(client, pid, "schema.yml").json()["in_use"]["free_name"]

    r = _post(client, pid, offered)

    assert r.status_code == 201, r.text
    assert _inputs(tmp_path, pid) == {**before, offered: _OTHER["schema.yml"][1]}
    # the name just taken is not offered a second time
    assert _post(client, pid, "schema.yml").json()["in_use"]["free_name"] == "schema_3.yml"


def test_a_numbered_name_counts_on(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path)
    pid = store.create("Bank demo")["id"]
    for name in ("schema_2.yml", "schema_3.yml", "person_2024.yml"):
        store.add_file(pid, "schema", name, _SCHEMA)
    assert store.free_name(pid, "schema_2.yml") == "schema_4.yml"
    assert store.free_name(pid, "person_2024.yml") == "person_2024_2.yml"
    assert store.free_name(pid, "new.yml") == "new_2.yml"


def test_the_same_content_is_no_replacement(client: TestClient, tmp_path: Path) -> None:
    pid, _ = _project_with_a_run(client)
    before = _inputs(tmp_path, pid)
    listed = client.get(f"/api/projects/{pid}").json()["files"]

    r = _post(client, pid, "schema.yml", _SCHEMA)

    assert r.status_code == 201, r.text
    assert r.json() == next(f for f in listed if f["name"] == "schema.yml")
    assert _inputs(tmp_path, pid) == before
    assert client.get(f"/api/projects/{pid}").json()["files"] == listed


def test_an_input_no_run_has_read_is_still_replaced(client: TestClient, tmp_path: Path) -> None:
    pid, _ = _project_with_a_run(client)
    assert _post(client, pid, "spare.yml", _SCHEMA).status_code == 201

    r = _post(client, pid, "spare.yml")

    assert r.status_code == 201, r.text
    assert _inputs(tmp_path, pid)["spare.yml"] == _OTHER["schema.yml"][1]


def test_once_its_run_is_deleted_the_name_is_free_again(
    client: TestClient, tmp_path: Path
) -> None:
    pid, run = _project_with_a_run(client)
    assert _post(client, pid, "schema.yml").status_code == 409
    assert client.delete(f"/api/runs/{run}").status_code == 200

    r = _post(client, pid, "schema.yml")

    assert r.status_code == 201, r.text
    assert _inputs(tmp_path, pid)["schema.yml"] == _OTHER["schema.yml"][1]


def test_a_refused_schema_is_refused_as_before(client: TestClient, tmp_path: Path) -> None:
    """The loader's judgement comes first: a schema that does not load is a 400 whatever read
    the name (C77), and says nothing about runs."""
    pid, _ = _project_with_a_run(client)

    r = _post(client, pid, "schema.yml", "tables: []")

    assert r.status_code == 400 and "in_use" not in r.json()


def test_the_refusal_is_typed(tmp_path: Path, client: TestClient) -> None:
    pid, run = _project_with_a_run(client)
    store = ProjectStore(tmp_path / "projects")

    with pytest.raises(InputInUseError) as refused:
        store.add_file(pid, "schema", "schema.yml", _OTHER["schema.yml"][1])

    assert (refused.value.name, refused.value.readers, refused.value.free_name) == (
        "schema.yml", [run], "schema_2.yml")


# ── the three source routes refuse before the database is read ────────────────────────────
@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A reachable source, and the list of the readers that were called."""
    url = f"sqlite:///{tmp_path / 'source.db'}"
    engine = sa.create_engine(url)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            'CREATE TABLE "Customer" ("CustomerID" INTEGER NOT NULL PRIMARY KEY, "Name" TEXT)')
        connection.exec_driver_sql(
            'CREATE TABLE "Account" ("AccountID" INTEGER NOT NULL PRIMARY KEY, '
            '"CustomerID" INTEGER NOT NULL)')
        connection.exec_driver_sql('INSERT INTO "Customer" VALUES (1, \'a\'), (2, \'b\')')
        connection.exec_driver_sql('INSERT INTO "Account" VALUES (1, 2), (2, 2)')
    engine.dispose()
    monkeypatch.setenv(ENV, url)
    called: list[str] = []
    for module, function in (("source_schema_reader", "produce_source_schema"),
                             ("profiler", "produce_profiling"),
                             ("key_inference", "produce_inferred_keys")):
        import importlib

        owner = importlib.import_module(f"vault_agent.{module}")
        inner = getattr(owner, function)

        def recording(*args: Any, _inner: Any = inner, _name: str = function, **kw: Any) -> Any:
            called.append(_name)
            return _inner(*args, **kw)

        monkeypatch.setattr(owner, function, recording)
    return called


_ROUTES = {
    "source-schema": {"schemas": ["main"], "name": "schema.yml"},
    "profile": {"schemas": ["main"], "name": "prof.yml", "reads_rows": True},
    "infer-keys": {"schema": "schema.yml", "reads_rows": True},
}


@pytest.mark.parametrize("route", list(_ROUTES))
def test_a_source_route_refuses_the_name_before_it_reads_the_database(
    client: TestClient, tmp_path: Path, source: list[str], route: str
) -> None:
    pid, run = _project_with_a_run(client)
    before = _inputs(tmp_path, pid)

    r = client.post(f"/api/projects/{pid}/{route}", json=_ROUTES[route])

    assert r.status_code == 409, r.text
    assert r.json()["in_use"]["readers"] == [run]
    assert source == []
    assert _inputs(tmp_path, pid) == before


@pytest.mark.parametrize("route", list(_ROUTES))
def test_a_source_route_writes_under_the_offered_name(
    client: TestClient, tmp_path: Path, source: list[str], route: str
) -> None:
    pid, _ = _project_with_a_run(client)
    before = _inputs(tmp_path, pid)
    offered = client.post(f"/api/projects/{pid}/{route}",
                          json=_ROUTES[route]).json()["in_use"]["free_name"]

    r = client.post(f"/api/projects/{pid}/{route}", json={**_ROUTES[route], "name": offered})

    assert r.status_code == 201, r.text
    assert len(source) == 1
    after = _inputs(tmp_path, pid)
    assert set(after) == {*before, offered} and {n: after[n] for n in before} == before
