"""
Tests for the sorted open pull requests as text, data and a page.
"""

from __future__ import annotations

from datetime import UTC, datetime

from basstler.github.repository import Repository
from basstler.open_pull_requests.groups import SortedPullRequest
from basstler.open_pull_requests.report import PileReport

from .test_sorting import A_PILE

REPORT = PileReport(
    repository=Repository(owner="an-owner", name="a-project"),
    pile=A_PILE,
    read_at=datetime(2026, 12, 23, 9, 8, tzinfo=UTC),
)
"""
The report on a small pile.
"""


def test_the_headline_counts_pull_requests_and_answers():
    """
    The two numbers that matter come first.
    """
    assert str(len(A_PILE.pull_requests)) in REPORT.headline
    assert str(A_PILE.answer_count) in REPORT.headline
    assert REPORT.text.startswith(REPORT.headline)


def test_text_and_page_name_every_pull_request_with_its_evidence():
    """
    Nothing sorted is left out.
    """
    page = REPORT.html
    for one in A_PILE.pull_requests:
        assert f"#{one.number} {one.title}" in REPORT.text
        assert f'<a href="{one.web_url}">#{one.number}</a>' in page
    for group in A_PILE.groups:
        assert group.action in REPORT.text
        assert group.action in page


def test_the_data_reads_back_as_the_sorted_pull_requests():
    """
    Another program gets everything the page is made from.
    """
    written = REPORT.to_json()

    assert (
        tuple(
            SortedPullRequest.from_json(data=entry)
            for entry in written["pull_requests"]
        )
        == A_PILE.pull_requests
    )
