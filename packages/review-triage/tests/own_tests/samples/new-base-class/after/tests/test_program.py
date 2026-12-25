from __future__ import annotations

from program import CountedReport


class DailyReport(CountedReport):
    __test__ = False


class Holder:
    report = DailyReport()


def test_report_has_a_count():
    assert "count" in dir(DailyReport)


def test_report_held_has_a_count():
    assert "count" in dir(Holder.report)
