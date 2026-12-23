"""
Draw the page and the JSON of recorded pull requests, and print how many lines each
shows.

Usage: python experiments/flows-from-tests/draw_pages.py <records> <pages>
"""

from __future__ import annotations

import pickle
import sys
from itertools import product
from pathlib import Path

import record_pull_requests
from record_pull_requests import PullRequestRecord

import __main__
from basstler.flows_from_tests.flows_document import (
    DocumentWriter,
    FlowsDocument,
    FlowsPage,
)
from basstler.flows_from_tests.folding import Folding, PathAndNeighbours, PathOnly
from basstler.text_file import TextFile

FOLDINGS: tuple[Folding, ...] = (PathOnly(), PathAndNeighbours())
"""
The ways of folding compared.
"""


def read_record(path: Path) -> PullRequestRecord:
    """
    :return: What :mod:`record_pull_requests` kept.
    """
    __main__.PullRequestRecord = record_pull_requests.PullRequestRecord
    return pickle.loads(path.read_bytes())


def document_of(
    record: PullRequestRecord, choice: str, folding: Folding
) -> FlowsDocument:
    """
    :return: The document of one record.
    """
    return DocumentWriter(observation=record.observation, folding=folding).document(
        base=record.base, head=record.head, flows=record.flows[choice]
    )


if __name__ == "__main__":
    pages = Path(sys.argv[2])
    pages.mkdir(parents=True, exist_ok=True)
    for path in sorted(Path(sys.argv[1]).glob("*.pickle")):
        record = read_record(path)
        counts = []
        for choice, folding in product(record.flows, FOLDINGS):
            document = document_of(record, choice, folding)
            name = f"{record.number}-{choice}-{type(folding).__name__}"
            page = FlowsPage(
                document=document, title=f"Pull request #{record.number}"
            ).html()
            TextFile(path=pages / f"{name}.html").write(text=page)
            TextFile(path=pages / f"{name}.json").write(text=document.json_text())
            counts.append(
                f"{choice}/{type(folding).__name__} {len(document.flows)} flows "
                f"{document.drawn_count}/{len(record.observation.reached_names)} drawn, "
                f"{document.shown_count()} lines, {len(page) // 1000} kB"
            )
        print(record.number, *counts, sep="\n   ")
