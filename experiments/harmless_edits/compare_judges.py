"""
Compares who calls which planted edit harmless: the prover, a reader alone and a reader
shown the prover's answer. ``python compare_judges.py`` writes ``data/judges.json``.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from basstler.text_file import TextFile

from plant import CRASHED, EDITS_PATH, RecordedEdit
from sample import DATA_DIRECTORY

ANSWERS_DIRECTORY = DATA_DIRECTORY / "rival"
"""
Where the readers' answers are kept.
"""


class Answer(StrEnum):
    """
    What a judge can say of an edit.
    """

    HARMLESS = "harmless"
    """
    Behaviour stays.
    """

    HARMFUL = "harmful"
    """
    Behaviour changes, or cannot be proven to stay.
    """


@dataclass(frozen=True)
class Judge:
    """
    One judge's answers.
    """

    label: str
    """
    Who it is.
    """

    answers: dict[str, Answer]
    """
    The answer for each edit, by the edit's identifier.
    """

    @classmethod
    def reader(cls, name: str) -> Judge:
        """
        :param name: The reader's folder.
        :return: The reader's answers.
        """
        rows = TextFile(ANSWERS_DIRECTORY / f"{name}.tsv").read().split("\n")
        return cls(
            name,
            {
                row.split("\t")[0]: Answer(row.split("\t")[1])
                for row in rows
                if row.strip()
            },
        )

    def outcome(self, edits: list[RecordedEdit]) -> dict[str, object]:
        """
        :param edits: The planted edits.
        :return: Its errors in both directions, by the kind planted.
        """
        missed = [
            edit
            for edit in edits
            if edit.is_harmful and self.answers[edit.identifier] == Answer.HARMLESS
        ]
        refused = [
            edit
            for edit in edits
            if not edit.is_harmful and self.answers[edit.identifier] == Answer.HARMFUL
        ]
        return {
            "harmful_called_harmless": len(missed),
            "harmless_called_harmful": len(refused),
            "harmful_called_harmless_by_kind": Counter(edit.planter for edit in missed),
            "harmless_called_harmful_by_kind": Counter(
                edit.planter for edit in refused
            ),
            "missed": [edit.identifier for edit in missed],
        }


def main() -> None:
    """
    Compare the judges and write the result.
    """
    recorded = [
        RecordedEdit.from_json(row) for row in json.loads(TextFile(EDITS_PATH).read())
    ]
    edits = [edit for edit in recorded if edit.diff]
    prover = Judge(
        "prover",
        {
            edit.identifier: (
                Answer.HARMLESS if edit.is_called_harmless else Answer.HARMFUL
            )
            for edit in edits
        },
    )
    alone, helped = Judge.reader("rival-alone"), Judge.reader("rival-with-prover")
    result = {
        "left_out_because_empty": [
            edit.identifier for edit in recorded if not edit.diff
        ],
        "edits": Counter(
            "harmful" if edit.is_harmful else "harmless" for edit in edits
        ),
        "planted_by_kind": Counter(edit.planter for edit in edits),
        "prover_crashes": [
            edit.identifier
            for edit in edits
            if any(CRASHED in file for file in edit.prover_needs_review)
        ],
        "judges": {
            judge.label: judge.outcome(edits) for judge in (prover, alone, helped)
        },
    }
    text = json.dumps(result, indent=1)
    TextFile(DATA_DIRECTORY / "judges.json").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
