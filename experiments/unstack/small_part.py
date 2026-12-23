"""
Ask how much of each own change is left out when only what stands alone is kept.

Usage: ``python small_part.py CLONE HALF``. Prints one JSON object for each change and
commit it is put on; ``data/small_parts.jsonl`` holds those of both halves.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from cases import Half, Question, RecordedCases

from basstler.git.commands import GitCommandRunner
from basstler.unstack.partial_placement import PartialPlacement


def main() -> None:
    """
    Answer for one half, on the default branch and at the start of the stacks.
    """
    clone, half = sys.argv[1:]
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(clone)))
    for question in (Question.MAIN, Question.START):
        for case in cases.of_question(question=question):
            if case.half is not Half(half):
                continue
            partial = PartialPlacement(alone=cases.alone(case=case))
            answer = {
                "question": question,
                "half": half,
                "number": case.change.number,
                "left_out": sorted(path.as_posix() for path in partial.left_out),
                "share": round(partial.share_of(paths=partial.left_out), 3),
            }
            print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
