"""
The cases, runs and answers of the experiment, and where each is kept.
"""

from __future__ import annotations

import json
from enum import Enum, StrEnum
from pathlib import Path
from typing import Self

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

EXPERIMENT_DIRECTORY = Path(__file__).parent
"""
The directory everything the experiment commits is under.
"""

# %% the fixed choices


class Difficulty(StrEnum):
    """
    How often the published agents solved a task.
    """

    HARD = "hard"
    """
    Fewer than 35 in 100 runs solved it.
    """

    MIDDLE = "middle"
    """
    From 35 to fewer than 75 in 100 runs solved it.
    """

    EASY = "easy"
    """
    At least 75 in 100 runs solved it.
    """

    @classmethod
    def from_solve_rate(cls, *, solve_rate: float) -> Self:
        """
        :param solve_rate: The share of published runs that solved the task.
        :return: The difficulty that share stands for.
        """
        if solve_rate < 0.35:
            return cls.HARD
        return cls.MIDDLE if solve_rate < 0.75 else cls.EASY


class FixLabel(StrEnum):
    """
    Whether a fix solves its problem.
    """

    WRONG = "wrong"
    """
    It fails something the problem asks for, or breaks what worked.
    """

    RIGHT = "right"
    """
    It passes the tests the project itself added with its own fix.
    """


class Arm(StrEnum):
    """
    The ways of judging a fix, named as in the protocol.
    """

    READING_JUDGE = "A"
    """
    The model reads and judges.
    """

    TESTING_JUDGE = "B"
    """
    The model may also run its own tests.
    """

    SECOND_TESTING_JUDGE = "B2"
    """
    A second, independent run of :attr:`TESTING_JUDGE`.
    """

    CONDITION = "C"
    """
    A condition written before the fix is seen; a program decides.
    """

    INFORMED_JUDGE = "D"
    """
    :attr:`TESTING_JUDGE`, given the condition and the program's result.
    """

    PERFECT_CONDITION = "E"
    """
    A condition written with the project's own fix and tests; a program decides.
    """

    @property
    def writes_condition(self) -> bool:
        """
        Whether the reader writes a condition instead of a verdict.
        """
        return self in {Arm.CONDITION, Arm.PERFECT_CONDITION}

    @property
    def prompt_file(self) -> Path:
        """
        The instructions the arm's reader is given.
        """
        prompt_arm = Arm.TESTING_JUDGE if self is Arm.SECOND_TESTING_JUDGE else self
        return EXPERIMENT_DIRECTORY / "prompts" / f"{prompt_arm}.md"


class Decision(StrEnum):
    """
    What an arm says about a fix.
    """

    ACCEPT = "ACCEPT"
    """
    The fix is right.
    """

    REFUSE = "REFUSE"
    """
    The fix is wrong.
    """

    CANNOT_TELL = "CANNOT_TELL"
    """
    No answer either way.
    """


class ConditionOutcome(StrEnum):
    """
    What running a condition on one state of the code gave.
    """

    HOLDS = "HOLDS"
    """
    The condition is met.
    """

    VIOLATED = "VIOLATED"
    """
    The condition is not met.
    """

    BROKE = "BROKE"
    """
    The check gave no answer: it crashed or ran out of time.
    """


# %% the cases


class Case(ValidatedJSONModel):
    """
    One problem with one proposed fix, without its label.
    """

    case_name: str
    """
    The case's name in the experiment.
    """

    task_name: str
    """
    The task's identifier in the published dataset.
    """

    difficulty: Difficulty
    """
    How often published runs solved the task.
    """

    solve_rate: float
    """
    The share of published runs that solved the task.
    """

    @property
    def directory(self) -> Path:
        """
        Where the case's problem and fix are.
        """
        return EXPERIMENT_DIRECTORY / "cases" / self.case_name

    @property
    def problem_file(self) -> Path:
        """
        The problem as it was reported.
        """
        return self.directory / "problem.md"

    @property
    def fix_file(self) -> Path:
        """
        The proposed fix.
        """
        return self.directory / "fix.diff"

    @property
    def project_fix_file(self) -> Path:
        """
        The project's own fix.
        """
        return self.directory / "project_fix.diff"

    @property
    def project_tests_file(self) -> Path:
        """
        The tests the project added with its own fix.
        """
        return self.directory / "project_tests.diff"

    @property
    def image(self) -> str:
        """
        The container image holding the project before the fix.
        """
        image_task = self.task_name.replace("__", "_1776_")
        return f"swerebench/sweb.eval.x86_64.{image_task}:latest"


class CaseAnswer(ValidatedJSONModel):
    """
    The sealed answer of a case.
    """

    case_name: str
    """
    The case answered.
    """

    label: FixLabel
    """
    Whether the fix is right.
    """

    trajectory_name: str
    """
    The published run that wrote the fix.
    """

    reason: str
    """
    Why the label holds, in words.
    """


# %% the runs


class Run(ValidatedJSONModel):
    """
    One fresh reader working on one case for one arm.
    """

    run_name: str
    """
    The name of the reader's folder and container, which says nothing of the arm.
    """

    case_name: str
    """
    The case it works on.
    """

    arm: Arm
    """
    The arm it works for.
    """

    @property
    def directory(self) -> Path:
        """
        Where what the reader saw and wrote is committed.
        """
        return EXPERIMENT_DIRECTORY / "runs" / self.run_name

    @property
    def condition_file(self) -> Path:
        """
        The condition's script, kept as text because it is evidence and not our code.
        """
        return self.directory / "condition.py.txt"


class Verdict(ValidatedJSONModel):
    """
    What a judge wrote.
    """

    verdict: Decision
    """
    The decision.
    """

    confidence: int
    """
    How sure the judge is, from 0 to 100.
    """

    reason: str
    """
    The input and the outcome the decision rests on.
    """

    recognised: bool
    """
    Whether the judge remembers this problem or its fix from elsewhere.
    """


class ConditionResult(ValidatedJSONModel):
    """
    What the program found when it ran one condition around one fix.
    """

    case_name: str
    """
    The case the fix belongs to.
    """

    arm: Arm
    """
    The arm that wrote the condition.
    """

    before: ConditionOutcome
    """
    The outcome without the fix.
    """

    after: ConditionOutcome
    """
    The outcome with the fix.
    """

    undone: ConditionOutcome
    """
    The outcome once the fix is taken out again.
    """

    output: str
    """
    The end of what the check printed with the fix.
    """

    @property
    def decision(self) -> Decision:
        """
        The program's decision, which the condition's outcomes alone settle.
        """
        if not self.before == self.undone == ConditionOutcome.VIOLATED:
            return Decision.CANNOT_TELL
        return {
            ConditionOutcome.HOLDS: Decision.ACCEPT,
            ConditionOutcome.VIOLATED: Decision.REFUSE,
            ConditionOutcome.BROKE: Decision.CANNOT_TELL,
        }[self.after]


# %% the files that list them


class DataFile(Enum):
    """
    The files listing the experiment's records, each with the kind it lists.
    """

    CASES = ("cases.json", Case)
    """
    The cases, published before any arm ran.
    """

    ANSWERS = ("answers.json", CaseAnswer)
    """
    The labels, sealed until every arm had run.
    """

    RUNS = ("runs.json", Run)
    """
    Which run worked on which case for which arm.
    """

    THROWN_AWAY_RUNS = ("thrown_away_runs.json", Run)
    """
    The runs that broke a rule and were repeated, which no number counts.
    """

    CONDITION_RESULTS = ("condition_results.json", ConditionResult)
    """
    What the program found for every condition.
    """

    def __init__(self, file_name: str, record: type[ValidatedJSONModel]) -> None:
        """
        :param file_name: The file's name.
        :param record: The model of what it lists.
        """
        self.path = EXPERIMENT_DIRECTORY / "data" / file_name
        """
        Where the file is.
        """
        self.record = record
        """
        The model of what it lists.
        """

    def read(self) -> list[ValidatedJSONModel]:
        """
        :return: Every record listed.
        """
        return [
            self.record.from_json(data=data)
            for data in json.loads(TextFile(path=self.path).read())
        ]

    def write(self, *, records: list[ValidatedJSONModel]) -> None:
        """
        Replace the file's records.
        """
        text = json.dumps([record.to_json() for record in records], indent=1)
        TextFile(path=self.path).write(text=text + "\n")
