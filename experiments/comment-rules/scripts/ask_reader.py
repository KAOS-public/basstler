"""
Asks a second reader, who sees only the rule and the code, about the findings drawn.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from dataclasses import dataclass
from itertools import batched

from krrood.exceptions import DataclassException

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

from measurement import (
    DrawnFinding,
    ExperimentFile,
    Record,
    Verdict,
    measured_checkers,
)
from sonnet import Sonnet

READER = "sonnet"
"""
What the second reader is called in the verdicts.
"""

# %% the answer


class Answer(ValidatedJSONModel):
    """
    What the reader says of one finding.
    """

    identifier: str
    """
    The finding's.
    """

    accept: bool
    """
    Whether it is accepted.
    """

    reason: str
    """
    Why.
    """


class Answers(ValidatedJSONModel):
    """
    What the reader says of the findings shown together.
    """

    verdicts: tuple[Answer, ...]
    """
    One for each.
    """


@dataclass(kw_only=True)
class UnansweredFindingError(DataclassException):
    """
    Raised when the reader answers about other findings than those shown.
    """

    answered: tuple[str, ...]
    """
    The identifiers it answered about.
    """

    def error_message(self) -> str:
        return f"the reader answered about {', '.join(self.answered)}"

    def suggest_correction(self) -> str:
        return "run the command again; only findings without a verdict are asked about"


# %% asking


def verdicts_on(*, shown: tuple[DrawnFinding, ...], rule: str) -> list[Verdict]:
    """
    :param shown: Some findings of one rule.
    :param rule: The rule's text.
    :return: What the reader says of each.
    """
    instructions = TextFile(path=ExperimentFile.PROMPTS / "reader.md").read()
    places = [
        f"## {drawn.identifier}\n\nThe checker says: {drawn.finding.description}\n\n"
        f"```python\n{drawn.code}\n```"
        for drawn in shown
    ]
    with tempfile.TemporaryDirectory() as directory:
        answer = Sonnet(directory=directory).answer(
            question="\n\n".join([instructions.replace("{rule}", rule), *places])
        )
    start, end = answer.index("{"), answer.rindex("}") + 1
    answers = Answers.from_json(data=json.loads(answer[start:end])).verdicts
    answered = {verdict.identifier for verdict in answers}
    if answered != {drawn.identifier for drawn in shown}:
        raise UnansweredFindingError(answered=tuple(sorted(answered)))
    return [
        Verdict(
            identifier=verdict.identifier,
            reader=READER,
            accept=verdict.accept,
            reason=verdict.reason,
        )
        for verdict in answers
    ]


# %% the command


def main() -> None:
    """
    Add the second reader's verdict on every finding that has none yet.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--batch", type=int, default=6, help="findings shown together")
    batch = parser.parse_args().batch
    verdicts = Verdict.read_all(path=ExperimentFile.VERDICTS)
    judged = {verdict.identifier for verdict in verdicts if verdict.reader == READER}
    waiting = [
        drawn
        for drawn in DrawnFinding.read_all(path=ExperimentFile.SAMPLES)
        if drawn.identifier not in judged
    ]
    for name, (_, statement) in measured_checkers().items():
        of_rule = [drawn for drawn in waiting if drawn.finding.rule == name]
        for shown in batched(of_rule, batch, strict=False):
            verdicts.extend(verdicts_on(shown=shown, rule=statement))
            Record.write_all(records=verdicts, path=ExperimentFile.VERDICTS)


if __name__ == "__main__":
    main()
