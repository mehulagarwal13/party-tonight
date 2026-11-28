"""The migrations are the production schema. These tests fail when a model changes without a
migration (run `alembic revision --autogenerate -m "what changed"` and review it)."""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1]


def alembic(db: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "ENVIRONMENT": "dev", "DATABASE_URL": f"sqlite+aiosqlite:///{db}"}
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=API, env=env, capture_output=True, text=True, timeout=120,
    )  # fmt: skip


def test_migrations_build_the_schema_the_models_describe(tmp_path):
    db = tmp_path / "m.db"
    up = alembic(db, "upgrade", "head")
    assert up.returncode == 0, up.stderr[-800:]
    check = alembic(db, "check")
    assert check.returncode == 0, (
        "models and migrations differ:\n" + (check.stdout + check.stderr)[-1200:]
    )


def test_the_database_rules_survive_in_the_migrated_schema(tmp_path):
    db = tmp_path / "m.db"
    assert alembic(db, "upgrade", "head").returncode == 0
    conn = sqlite3.connect(db)
    sql = " ".join(r[0] or "" for r in conn.execute("select sql from sqlite_master"))
    for rule in ("one_active_per_guest", "sold + held <= quantity", "amount_paise >= 0", "role"):
        assert rule in sql, f"missing in migrated schema: {rule}"
    conn.close()


def test_every_migration_can_go_down_and_up_again(tmp_path):
    db = tmp_path / "m.db"
    for step in (("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head")):
        done = alembic(db, *step)
        assert done.returncode == 0, f"{step}: {done.stderr[-600:]}"
