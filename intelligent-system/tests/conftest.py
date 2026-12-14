from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.eval.rules_loader import load_rules_sqlite  # noqa: E402
from src.rag.contracts import Citation, RejectionExplanation  # noqa: E402
from src.rules import deadline_calculator as dc  # noqa: E402

RULES_SQL = ROOT / "src/database/phase2_rules.sql"
GOLD_FILE = ROOT / "data/eval/gold_cases.json"
REF_DATE = date(2026, 1, 15)  # fixed so date maths never depends on today()


class _Cursor:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, *args):
        self._cur = self._conn.execute(sql.replace("TRUE", "1"))
        self.description = self._cur.description

    def fetchall(self):
        return self._cur.fetchall()


class _Conn:
    def __init__(self):
        self._conn = load_rules_sqlite(RULES_SQL)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return _Cursor(self._conn)


@pytest.fixture
def fake_rules_db(monkeypatch):
    """Route fetch_matching_rules() to the real rules SQL loaded into SQLite."""
    monkeypatch.setattr(dc.psycopg, "connect", lambda dsn: _Conn())


@pytest.fixture(scope="session")
def gold():
    return json.loads(GOLD_FILE.read_text(encoding="utf-8"))


@pytest.fixture
def rules_rows():
    from src.eval.rules_loader import load_active_rules
    return load_active_rules(RULES_SQL)


@pytest.fixture
def chunks():
    return [{"chunk_id": "c1"}, {"chunk_id": "c2"}]


def make_response(**kw):
    base = dict(
        status="answered",
        explanation="Claim rejected for missing documents.",
        suggested_next_step="Ask the hospital to resubmit.",
        citations=[Citation(chunk_id="c1", source_title="SOP")],
    )
    base.update(kw)
    return RejectionExplanation(**base)


@pytest.fixture
def mk():
    return make_response
