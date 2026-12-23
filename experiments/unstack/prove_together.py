"""
Put every change proven to stand alone on the default branch together, and prove them.

Usage: ``python prove_together.py CLONE``. Prints one JSON object, which
``data/together.json`` holds.
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

from cases import RecordedCases
from prove import said_by
from recorded_answers import RecordedAnswers

from basstler.git.commands import GitCommandRunner
from basstler.unstack.answer import LandingOrder
from basstler.unstack.proof import Proof


def conflicts_in(*, order: LandingOrder) -> dict[int, list[str]]:
    """
    :param order: Changes to put on the default branch one after the other.
    :return: By number, the files each conflicts in with those before it.
    """
    return {
        answer.change.number: [path.as_posix() for path in applied.conflicting_paths]
        for answer, applied in zip(order.answers, order.applied, strict=True)
    }


def main() -> None:
    """
    Prove them in the order the command gives, and count the conflicts by number too.
    """
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(sys.argv[1])))
    order = RecordedAnswers(cases=cases).order()
    by_number = replace(
        order,
        answers=tuple(sorted(order.answers, key=lambda one: one.change.number)),
    )
    result = Proof(git=cases.clone, base=order.target, commit=order.commit).run()
    print(
        json.dumps(
            {
                "conflicts": conflicts_in(order=order),
                "conflicts_by_number": conflicts_in(order=by_number),
            }
            | said_by(result=result),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
