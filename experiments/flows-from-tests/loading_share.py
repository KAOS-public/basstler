"""
Count how many of the steps a page shows at once run only because modules were loading.

Looked at after the measurement, so it is a lead for the next version and no result.

Usage: python experiments/flows-from-tests/loading_share.py <records>
"""

from __future__ import annotations

import statistics
import sys
from pathlib import Path

from draw_pages import document_of, read_record

from basstler.flows_from_tests.flows_document import LineView
from basstler.flows_from_tests.folding import PathAndNeighbours

LOADING_TITLE = "Loads modules"
"""
How the page words the loading of modules.
"""


def shown_lines(lines: tuple[LineView, ...], *, skips_loading: bool) -> int:
    """
    :param skips_loading: Whether what the loading of modules calls is left out.
    :return: How many lines are shown before anything is opened.
    """
    return sum(
        1
        + (
            shown_lines(line.lines, skips_loading=skips_loading)
            if line.is_open
            and not (skips_loading and line.title.startswith(LOADING_TITLE))
            else 0
        )
        for line in lines
    )


if __name__ == "__main__":
    counts = []
    for path in sorted(Path(sys.argv[1]).glob("*.pickle")):
        record = read_record(path)
        if not record.observation.reached_names:
            continue
        flows = document_of(record, "EntryFirst", PathAndNeighbours()).flows
        every, without = (
            sum(shown_lines(flow.lines, skips_loading=skips) for flow in flows)
            for skips in (False, True)
        )
        counts.append((every, without))
        print(record.number, every, "shown,", without, "without loading")
    print(
        "medians", *(statistics.median(column) for column in zip(*counts, strict=True))
    )
