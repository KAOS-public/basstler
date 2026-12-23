"""
Counts the lines left to read by the reason the page gives, over documents the command
wrote, for example ``python experiments/semantic-diff-page/why_left.py pages/*/semantic-
diff.json``.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from cyclopts import App

from basstler.semantic_diff.document import RowKind, SemanticDiffDocument
from basstler.text_file import TextFile

# %% the command

app = App(help=__doc__)
"""
The count's commands.
"""


@app.default
def count(*documents: Path) -> None:
    """
    Print how many changed lines each reason leaves, blank lines not counted.

    :param documents: The JSON documents.
    """
    lines: Counter[str] = Counter()
    for path in documents:
        document = SemanticDiffDocument.from_json(json.loads(TextFile(path).read()))
        for section in document.sections:
            for card in section.cards:
                for unit in card.units:
                    lines[unit.verdict] += sum(
                        row.kind in (RowKind.REMOVED, RowKind.ADDED)
                        and bool(row.text.strip())
                        for row in unit.rows
                    )
    for reason, number in lines.most_common():
        sys.stdout.write(f"{number:6} {number / lines.total():4.0%} {reason}\n")


if __name__ == "__main__":
    app()
