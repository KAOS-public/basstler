"""Draws the graded items that are read a second time, and compares the two readings.

Usage: reading.py sheet DATA_FOLDER CASES_FILE SHEET_FILE
       reading.py compare DATA_FOLDER

``sheet`` writes 20 comments and 20 edits without their grades; the second reading goes to ``reading.json`` in the data folder, a
list of answers in the order of the sheet. The sheet holds texts of other people and stays outside the repository.
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

SEED = 20261224
"""The seed of the draw."""

EACH = 20
"""How many comments and how many edits are read."""


def drawn_items(data: Path) -> list[dict]:
    """:return: The drawn comments, then the drawn edits, each with its place in the grades and its grade."""
    comments, edits = [], []
    for file in sorted((data / "grades").glob("*-[SR].json")):
        grade = json.loads(file.read_text(encoding="utf-8"))
        comments += [
            {"run": file.stem, "kind": "comment", "comment_id": one["comment_id"], "grade": one["met"]}
            for one in grade["points"] if one["own"]
        ]  # fmt: skip
        edits += [
            {"run": file.stem, "kind": "edit", "number": n, "edit": one["edit"], "place": one["place"], "grade": one["verdict"]}
            for n, one in enumerate(grade["entries"], 1)
        ]  # fmt: skip
    generator = random.Random(SEED)
    return generator.sample(comments, EACH) + generator.sample(edits, EACH)


def write_sheet(data: Path, cases_file: Path, sheet: Path) -> None:
    """Writes the drawn items without their grades."""
    cases = json.loads(cases_file.read_text(encoding="utf-8"))
    texts = {one["comment_id"]: one for case in cases for one in case["comments"]}
    parts = []
    for n, item in enumerate(drawn_items(data), 1):
        if item["kind"] == "edit":
            parts.append(f"# {n} {item['run']} edit\n{item['place']}\n{item['edit']}")
            continue
        comment = texts[item["comment_id"]]
        parts.append(f"# {n} {item['run']} comment {comment['path']}\n{comment['diff_hunk'][-700:]}\nCOMMENT: {comment['body'][:1500]}")  # fmt: skip
    sheet.write_text("\n\n".join(parts), encoding="utf-8")


def compare(data: Path) -> None:
    """Prints how often the second reading and the grades say the same."""
    second = json.loads((data / "reading.json").read_text(encoding="utf-8"))
    items = drawn_items(data)
    for kind in ("comment", "edit"):
        pairs = Counter(
            (item["grade"], answer["answer"])
            for item, answer in zip(items, second, strict=True)
            if item["kind"] == kind
        )
        same = sum(count for (first, other), count in pairs.items() if first == other)
        print(kind, f"{same} of {pairs.total()} the same", dict(pairs))


def main() -> None:
    """Runs the asked part."""
    data = Path(sys.argv[2])
    if sys.argv[1] == "sheet":
        write_sheet(data, Path(sys.argv[3]), Path(sys.argv[4]))
    else:
        compare(data)


if __name__ == "__main__":
    main()
