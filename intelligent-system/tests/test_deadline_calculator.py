from datetime import date

from src.rules.deadline_calculator import _add_working_days, calculate_deadline
from tests.conftest import REF_DATE


def test_calendar_window_open():
    r = calculate_deadline(3, 7, "calendar", reference_date=REF_DATE)
    assert (r.days_remaining, r.is_expired) == (4, False)
    assert r.due_date == "2026-01-19"  # event 2026-01-12 + 7


def test_final_day_is_not_expired():
    r = calculate_deadline(7, 7, "calendar", reference_date=REF_DATE)
    assert r.days_remaining == 0 and not r.is_expired
    assert "Final day today" in r.summary


def test_one_day_late_is_expired():
    r = calculate_deadline(8, 7, "calendar", reference_date=REF_DATE)
    assert r.days_remaining == -1 and r.is_expired
    assert "Deadline passed 1 day(s) ago" in r.summary


def test_zero_days_elapsed_gives_full_window():
    r = calculate_deadline(0, 15, "calendar", reference_date=REF_DATE)
    assert r.days_remaining == 15 and r.due_date == "2026-01-30"


def test_working_days_skip_sunday_only():
    # Fri 2026-01-02 + 2 working days: Sat counts (1), Sun skipped, Mon (2)
    assert _add_working_days(date(2026, 1, 2), 2) == date(2026, 1, 5)


def test_working_days_skip_listed_holiday():
    hol = {date(2026, 1, 5)}
    assert _add_working_days(date(2026, 1, 2), 2, holidays=hol) == date(2026, 1, 6)


def test_working_day_rule_uses_working_arithmetic():
    # ref Thu 2026-01-15, 3 days elapsed -> event Mon 01-12; +4 working days = Fri 01-16
    r = calculate_deadline(3, 4, "working", reference_date=REF_DATE)
    assert r.due_date == "2026-01-16" and r.days_remaining == 1


def test_working_day_window_crossing_a_sunday():
    # event Sat 2026-01-10; +2 working days: Sun skipped, Mon (1), Tue (2) = 01-13
    assert _add_working_days(date(2026, 1, 10), 2) == date(2026, 1, 13)
