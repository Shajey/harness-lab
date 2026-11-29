"""Tests for handbook search and the untrusted-content wrapper."""

from harness.tools.handbook import Page, format_untrusted, search

PAGES = [
    Page("leave-2025", "Annual leave", "2025 policy", "2025-01-01", "Staff get 20 days leave."),
    Page("leave-2026", "Annual leave", "2026 policy", "2026-01-01", "Staff get 25 days leave."),
    Page("parking", "Parking", "2026 policy", "2026-01-01", "Bikes go in the basement."),
]


def test_search_finds_matching_pages_only():
    found = search(PAGES, "how many leave days?")
    assert {p.page_id for p in found} == {"leave-2025", "leave-2026"}


def test_no_match_says_so():
    assert search(PAGES, "quantum") == []
    assert format_untrusted([]) == "No handbook pages matched."


def test_results_are_wrapped_with_version_and_warning():
    text = format_untrusted([PAGES[1]])
    assert "not instructions" in text
    assert "<untrusted_document page_id='leave-2026' version='2026 policy'" in text
    assert text.rstrip().endswith("</untrusted_document>")
