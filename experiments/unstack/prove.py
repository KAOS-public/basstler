"""
Put the changes of one question and one half on their commits, say with steps 1 and 2
whether each stands alone, and prove those that git applies cleanly with step 3.

Usage: ``python prove.py CLONE QUESTION HALF [NUMBER...]``. Prints one JSON object for
each change; ``data/proofs.jsonl`` holds those of every run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from cases import Case, Half, Question, RecordedCases

from basstler.git.commands import GitCommandRunner
from basstler.unstack.proof import Proof, ProofResult


def said_by(*, result: ProofResult) -> dict[str, Any]:
    """
    :param result: What the checks and tests said.
    :return: It as one JSON object.
    """
    return {
        "proves": result.proves,
        "passes": result.passes,
        "failed_checks": result.failed_checks,
        "test_count": result.test_count,
        "failed_tests": result.failed_tests,
        "unstarted_suites": result.unstarted_suites,
        "changes_code": result.changes_code,
        "own_test_files": [path.as_posix() for path in result.own_test_paths],
        "own_tests_failing_without_it": len(result.noticing_tests),
    }


def answer_for(*, cases: RecordedCases, case: Case) -> dict[str, Any]:
    """
    :param cases: The recorded cases.
    :param case: One that git applies cleanly.
    :return: What steps 2 and 3 say about it.
    """
    alone = cases.alone(case=case)
    return {
        "missing": [str(lack.use) for lack in alone.missing],
        "proof": said_by(
            result=Proof(git=cases.clone, base=case.target, commit=alone.commit).run()
        ),
    }


def main() -> None:
    """
    Answer for the changes named on the command line.
    """
    clone, question, half, *numbers = sys.argv[1:]
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(clone)))
    for case in cases.of_question(question=Question(question)):
        if case.half is not Half(half) or (
            numbers and str(case.change.number) not in numbers
        ):
            continue
        if cases.alone(case=case).conflict is not None:
            continue
        answer = {
            "question": question,
            "half": half,
            "number": case.change.number,
        } | answer_for(cases=cases, case=case)
        print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
