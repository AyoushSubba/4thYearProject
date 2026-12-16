from datetime import datetime, timezone
from src.rules.deadline_calculator import calculate_rule_deadline


def test_hour_deadline_uses_explicit_anchor():
    rule = {"rule_id": "H", "anchor_event": "grievance_registered", "deadline_value": 48, "deadline_unit": "hours"}
    start = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    now = datetime(2026, 12, 2, 10, tzinfo=timezone.utc)
    result = calculate_rule_deadline(rule, start, now)
    assert result.due_at == "2026-12-03T10:00:00+00:00"
    assert result.remaining_seconds == 86400
    assert not result.is_expired


def test_calendar_day_deadline_uses_explicit_anchor():
    rule = {"rule_id": "D", "anchor_event": "dgno_decision", "deadline_value": 30, "deadline_unit": "calendar_days"}
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    result = calculate_rule_deadline(rule, start, datetime(2026, 1, 31, tzinfo=timezone.utc))
    assert result.remaining_seconds == 0
    assert not result.is_expired
