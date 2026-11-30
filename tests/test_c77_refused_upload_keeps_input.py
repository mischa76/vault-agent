"""C77 — an upload the loader refuses leaves the input it would have replaced.
`ProjectStore.add_file` wrote the content to `inputs/<name>` first and validated the file
afterwards, removing it on a refusal: where an input of that name existed, the earlier, valid file
was gone from disk while the project still listed it. The content is now judged before anything is
written. Keyless."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vault_agent.source_schema import load_source_schemas, parse_source_schemas
from vault_agent.ui.app import create_app

_SCHEMA = """source_schemas:
  - table: Customer
    columns:
      - name: CustomerID
        type: int
      - name: Name
        type: nvarchar(50)
"""

_REFUSED = {
    "declares no tables": "source_schemas: []",
    "an empty document": "",
    "not a list": "source_schemas: 3",
    "no source_schemas key": "tables: []",
    "an entry that is no mapping": "source_schemas:\n  - Customer\n",
    "an entry without a table": "source_schemas:\n  - columns: []\n",
    "not YAML": "source_schemas: [\n",
}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(tmp_path / "projects"))


def _project_with_schema(client: TestClient) -> str:
    pid = client.post("/api/projects", json={"name": "Bank demo"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/files",
                    json={"kind": "schema", "name": "schema.yml", "content": _SCHEMA})
    assert r.status_code == 201, r.text
    return pid


@pytest.mark.parametrize("content", _REFUSED.values(), ids=_REFUSED.keys())
def test_a_refused_upload_leaves_the_input_of_the_same_name(
    client: TestClient, tmp_path: Path, content: str
) -> None:
    pid = _project_with_schema(client)
    inputs = tmp_path / "projects" / pid / "inputs"
    listed = client.get(f"/api/projects/{pid}").json()["files"]

    r = client.post(f"/api/projects/{pid}/files",
                    json={"kind": "schema", "name": "schema.yml", "content": content})

    assert r.status_code == 400, r.text
    assert (inputs / "schema.yml").read_text(encoding="utf-8") == _SCHEMA
    assert [p.name for p in inputs.iterdir()] == ["schema.yml"]
    assert client.get(f"/api/projects/{pid}").json()["files"] == listed
    assert [t.table for t in load_source_schemas(inputs / "schema.yml")] == ["Customer"]


@pytest.mark.parametrize("content", _REFUSED.values(), ids=_REFUSED.keys())
def test_a_refused_first_upload_leaves_nothing(
    client: TestClient, tmp_path: Path, content: str
) -> None:
    pid = client.post("/api/projects", json={"name": "Bank demo"}).json()["id"]

    r = client.post(f"/api/projects/{pid}/files",
                    json={"kind": "schema", "name": "schema.yml", "content": content})

    assert r.status_code == 400, r.text
    assert list((tmp_path / "projects" / pid / "inputs").iterdir()) == []
    assert client.get(f"/api/projects/{pid}").json()["files"] == []


def test_the_refusal_names_the_file_not_a_path_on_the_server(
    client: TestClient, tmp_path: Path
) -> None:
    pid = _project_with_schema(client)

    r = client.post(f"/api/projects/{pid}/files",
                    json={"kind": "schema", "name": "schema.yml", "content": "tables: []"})

    detail = r.json()["detail"]
    assert detail.startswith("schema.yml: ") and detail.count("schema.yml") == 1
    assert str(tmp_path) not in detail


def test_a_schema_that_loads_still_replaces_the_input(client: TestClient, tmp_path: Path) -> None:
    pid = _project_with_schema(client)
    newer = _SCHEMA.replace("Customer", "Client")

    r = client.post(f"/api/projects/{pid}/files",
                    json={"kind": "schema", "name": "schema.yml", "content": newer})

    assert r.status_code == 201, r.text
    target = tmp_path / "projects" / pid / "inputs" / "schema.yml"
    assert target.read_text(encoding="utf-8") == newer
    files = client.get(f"/api/projects/{pid}").json()["files"]
    assert [(f["name"], f["bytes"]) for f in files] == [("schema.yml", len(newer.encode()))]


def test_the_text_and_the_file_are_read_by_one_parser(tmp_path: Path) -> None:
    path = tmp_path / "schema.yml"
    path.write_text(_SCHEMA, encoding="utf-8")
    assert parse_source_schemas(_SCHEMA, origin="schema.yml") == load_source_schemas(path)

    path.write_text("tables: []", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping has no 'source_schemas' key") as from_file:
        load_source_schemas(path)
    with pytest.raises(ValueError, match="mapping has no 'source_schemas' key") as from_text:
        parse_source_schemas("tables: []", origin=path)
    assert str(from_file.value) == str(from_text.value)   # the file's message is unchanged
