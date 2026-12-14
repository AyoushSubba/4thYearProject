"""Load src/database/phase2_rules.sql into an in-memory SQLite DB.

Lets tests and the side baseline run against the exact same rule rows as
PostgreSQL, with no server, no DB lock, and no drift from a hand-copied list.
(The SQL file uses only syntax that SQLite also accepts.)
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_RULES_SQL = Path("src/database/phase2_rules.sql")


def load_rules_sqlite(sql_file: Path = DEFAULT_RULES_SQL) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(Path(sql_file).read_text(encoding="utf-8"))
    return conn


def load_active_rules(sql_file: Path = DEFAULT_RULES_SQL) -> list[dict[str, Any]]:
    conn = load_rules_sqlite(sql_file)
    cur = conn.execute("SELECT * FROM deterministic_rules WHERE is_active = 1")
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    conn.close()
    return rows
