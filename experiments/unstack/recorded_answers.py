"""
The answers for the recorded open pull requests, with the proofs run on them.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import Any

from cases import Question, RecordedCases
from prove import ProvenForm

from basstler.text_file import TextFile
from basstler.unstack.answer import LandingOrder, Standing, UnstackAnswer, UnstackSearch
from basstler.unstack.proof import ProofResult


@dataclass(frozen=True, kw_only=True)
class RecordedProof:
    """
    One line of ``data/proofs.jsonl``.
    """

    question: Question
    """
    Where the change was put.
    """

    number: int
    """
    The pull request.
    """

    form: ProvenForm
    """
    What of it was put there.
    """

    result: ProofResult
    """
    What the checks and tests said.
    """

    @classmethod
    def from_line(cls, *, line: str) -> RecordedProof:
        """
        :param line: One JSON object.
        :return: The proof it records.
        """
        entry: dict[str, Any] = json.loads(line)
        return cls(
            question=Question(entry["question"]),
            number=entry["number"],
            form=ProvenForm(entry["form"]),
            result=ProofResult(
                failed_checks=tuple(entry["failed_checks"]),
                test_count=entry["test_count"],
                failed_tests=entry["failed_tests"],
                unstarted_suites=tuple(entry["unstarted_suites"]),
                changes_code=entry["changes_code"],
                own_test_paths=tuple(map(PurePosixPath, entry["own_test_paths"])),
                noticing_tests=tuple(entry["noticing_tests"]),
            ),
        )


@dataclass(frozen=True, kw_only=True)
class RecordedAnswers:
    """
    What each recorded open pull request needs, on the default branch.
    """

    cases: RecordedCases
    """
    The recorded cases.
    """

    @property
    def proofs(self) -> tuple[RecordedProof, ...]:
        """
        Every proof run.
        """
        lines = TextFile(path=self.cases.data / "proofs.jsonl").read().splitlines()
        return tuple(RecordedProof.from_line(line=line) for line in lines)

    def answers(self) -> Iterator[UnstackAnswer]:
        """
        :return: The answer for each, with the proof the command would run.
        """
        proofs = {
            (proof.number, proof.form): proof.result
            for proof in self.proofs
            if proof.question is Question.MAIN
        }
        forms = {
            Standing.UNTESTED: ProvenForm.ALONE,
            Standing.IN_PART: ProvenForm.PARTIAL,
        }
        search = UnstackSearch(stacks=self.cases.open_stacks, reader=self.cases.reader)
        for change in search.stacks.stacked:
            answer = search.answer(change=change)
            form = forms.get(answer.standing)
            yield replace(answer, proof=proofs.get((change.number, form)))

    def order(self) -> LandingOrder:
        """
        :return: Those that can go, in the order to take them.
        """
        return LandingOrder.of_answers(
            target=self.cases.open_stacks.default_branch_commit, answers=self.answers()
        )
