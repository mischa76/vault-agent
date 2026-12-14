"""Without the `catalogue` extra (SQLAlchemy), every command but the three that read a source
database runs, and those three say which extra they need.

Found on 2026-12-13: a wheel installed with `[ui]` alone started no `vault-agent` command at all —
`cli.py` imported a constant from `source_schema_reader`, which imports SQLAlchemy at module level.
A checkout never shows it, because `uv sync` there brings every extra the lock names. Each case
runs in a child interpreter in which `import sqlalchemy` fails, as it does in such an install.
Keyless."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

# A `None` in `sys.modules` makes every import of the package and its submodules fail.
NO_SQLALCHEMY = "import sys; sys.modules['sqlalchemy'] = None\n"


def _cli(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    code = NO_SQLALCHEMY + f"from vault_agent.cli import app; app({list(args)!r})"
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          cwd=cwd, timeout=300)


def test_the_cli_and_the_workbench_load_without_sqlalchemy(tmp_path: Path) -> None:
    code = NO_SQLALCHEMY + "import vault_agent.cli, vault_agent.ui.app"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          cwd=tmp_path, timeout=300)
    assert done.returncode == 0, done.stderr


def test_help_runs_without_sqlalchemy(tmp_path: Path) -> None:
    done = _cli("--help", cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    assert "source-schema" in done.stdout


@pytest.mark.parametrize("command", [
    ["source-schema", "--schema", "s"],
    ["profile", "--schema", "s"],
    ["infer-keys", "--source-schema", "schema.yml"],
])
def test_a_command_that_reads_a_source_names_the_extra(command: list[str], tmp_path: Path) -> None:
    (tmp_path / "schema.yml").write_text("source_schemas: []\n", encoding="utf-8")
    done = _cli(*command, "--url", "sqlite://", cwd=tmp_path)
    assert done.returncode == 1, (done.stdout, done.stderr)
    # The install line whole: Rich reads an unescaped `[catalogue]` as markup and drops it.
    assert "'vault-agent[catalogue]'" in done.stdout, done.stdout
    assert "Traceback" not in done.stderr, done.stderr
