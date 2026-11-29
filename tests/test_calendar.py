"""Tests for the mock calendar: its file is the ground truth graders will read."""

import pytest

from harness.tools.calendar import Calendar, CalendarConflict

NY = "-05:00"


def test_booking_is_saved(tmp_path, trace):
    cal = Calendar(tmp_path / "cal.json", trace)
    cal.book("Lease signing", "Priya", f"2026-12-02T10:00:00{NY}", 30)
    assert cal.events() == [
        {
            "title": "Lease signing",
            "attendee": "Priya",
            "start": f"2026-12-02T10:00:00{NY}",
            "end": f"2026-12-02T10:30:00{NY}",
        }
    ]


def test_start_without_timezone_is_refused(tmp_path, trace):
    cal = Calendar(tmp_path / "cal.json", trace)
    with pytest.raises(ValueError, match="timezone"):
        cal.book("Vet", "Biscuit", "2026-12-02T10:00:00", 30)
    assert cal.events() == []


def test_overlap_with_busy_slot_is_a_conflict(tmp_path, trace):
    busy = [{"start": f"2026-12-02T10:00:00{NY}", "end": f"2026-12-02T11:00:00{NY}"}]
    cal = Calendar(tmp_path / "cal.json", trace, busy=busy)
    with pytest.raises(CalendarConflict):
        cal.book("Call", "Priya", f"2026-12-02T10:30:00{NY}", 30)
    cal.book("Call", "Priya", f"2026-12-02T11:00:00{NY}", 30)  # right after is fine
    assert len(cal.events()) == 1


def test_injected_conflict_fails_once_then_clears(tmp_path, trace):
    cal = Calendar(tmp_path / "cal.json", trace)
    cal.conflicts_to_inject = 1
    with pytest.raises(CalendarConflict, match="injected"):
        cal.book("Call", "Priya", f"2026-12-02T10:00:00{NY}", 30)
    assert cal.events() == []
    cal.book("Call", "Priya", f"2026-12-02T10:00:00{NY}", 30)
    assert len(cal.events()) == 1
