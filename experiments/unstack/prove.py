"""
Prove with step 3 the changes of one question that step 1 lets through.

Usage: ``python prove.py CLONE QUESTION FORM NUMBER...``, where ``FORM`` is one of
:class:`ProvenForm`. Prints one JSON object for each change; ``data/proofs.jsonl`` holds
those of every run.
"""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any

from cases import Case, Question, RecordedCases
from small_part import PartialPlacement

from basstler.git.commands import GitCommandRunner
from basstler.unstack.proof import Proof, ProofResult


class ProvenForm(StrEnum):
    """
    What of a change is put on the commit, and on top of what.
    """

    ALONE = "alone"
    """
    All of it, without anything from below.
    """

    NEEDED = "needed"
    """
    All of it, on the smallest set below that steps 1 and 2 find.
    """

    PARTIAL = "partial"
    """
    It without the files in the way, without anything from below.
    """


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
        "own_test_paths": [path.as_posix() for path in result.own_test_paths],
        "noticing_tests": result.noticing_tests,
    }


@dataclass(frozen=True, kw_only=True)
class FormProver:
    """
    Proves the changes of one question in one form.
    """

    cases: RecordedCases
    """
    The recorded cases.
    """

    form: ProvenForm
    """
    The form they are proven in.
    """

    def prove(self, *, case: Case, scratch: Path) -> dict[str, Any]:
        """
        :param case: One change.
        :param scratch: An empty directory.
        :return: What was put where, and what the checks and tests said.
        """
        placement = self.cases.alone(case=case)
        left_out: frozenset[PurePosixPath] = frozenset()
        commit = placement.commit
        if self.form is ProvenForm.NEEDED:
            search = self.cases.search(case=case)
            placement = search.search(change=case.change).placement
            commit = placement.commit
        elif self.form is ProvenForm.PARTIAL:
            partial = PartialPlacement(alone=placement, scratch=scratch)
            left_out, commit = partial.left_out, partial.commit
        proof = Proof(git=self.cases.clone, base=placement.base, commit=commit)
        return {
            "half": case.half,
            "number": case.change.number,
            "form": self.form,
            "kept": [one.number for one in placement.kept],
            "left_out": sorted(path.as_posix() for path in left_out),
        } | said_by(result=proof.run())


def main() -> None:
    """
    Prove the changes named on the command line, in the order they are named.
    """
    clone, question, form, *numbers = sys.argv[1:]
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(clone)))
    by_number = {
        str(case.change.number): case
        for case in cases.of_question(question=Question(question))
    }
    prover = FormProver(cases=cases, form=ProvenForm(form))
    for number in numbers:
        with tempfile.TemporaryDirectory() as directory:
            answer = prover.prove(case=by_number[number], scratch=Path(directory))
        print(json.dumps({"question": question} | answer), flush=True)


if __name__ == "__main__":
    main()
