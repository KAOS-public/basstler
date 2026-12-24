"""
The plan of an experiment, written before its first counted run.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import product
from typing import Annotated

from pydantic import Field

from experiment_rules.record import Problem, Record, Text, Word

# %% runs


@dataclass(frozen=True, order=True)
class RunKey:
    """
    What tells one run of an experiment from every other.
    """

    solution: str
    """
    The id of the solution that ran.
    """

    case: str
    """
    The case it ran on.
    """

    seed: int
    """
    The random seed, or the number of the repeat.
    """

    def __str__(self) -> str:
        """:return: The key in words."""
        return f"solution {self.solution}, case {self.case}, seed {self.seed}"


class RunBlock(Record):
    """
    Every combination of some solutions, cases and seeds.
    """

    solutions: Annotated[tuple[Text, ...], Field(min_length=1)]
    """
    The ids of the solutions.
    """

    cases: (
        Annotated[int, Field(gt=0)] | Annotated[tuple[Text, ...], Field(min_length=1)]
    )
    """
    The names of the cases, or how many there are when they are numbered from 1.
    """

    seeds: Annotated[tuple[int, ...], Field(min_length=1)]
    """
    The random seeds, or the numbers of the repeats.
    """

    @property
    def run_keys(self) -> Iterator[RunKey]:
        """
        Every run of the block.
        """
        cases = (
            [str(number) for number in range(1, self.cases + 1)]
            if isinstance(self.cases, int)
            else self.cases
        )
        for solution, case, seed in product(self.solutions, cases, self.seeds):
            yield RunKey(solution=solution, case=case, seed=seed)


class SavedFileKind(StrEnum):
    """
    What a file saved by a run holds.
    """

    STATES = "states"
    SENSOR_VALUES = "sensor_values"
    DECISIONS = "decisions"
    PROMPT = "prompt"
    RAW_ANSWERS = "raw_answers"

    @classmethod
    def needed_for_video(cls) -> tuple[SavedFileKind, ...]:
        """:return: What a run is drawn from afterwards."""
        return cls.STATES, cls.SENSOR_VALUES, cls.DECISIONS

    @classmethod
    def needed_for_language_model(cls) -> tuple[SavedFileKind, ...]:
        """:return: What a run that asks a language model saves besides."""
        return cls.PROMPT, cls.RAW_ANSWERS


# %% the parts of the plan


class HasIdentifier(Record):
    """
    A record other records refer to.
    """

    id: Text
    """
    The short name others refer to it by.
    """

    text: Text
    """
    What it says, in plain words.
    """


class ResearchProblem(HasIdentifier):
    """
    The real problem an experiment starts from.
    """

    who: Text
    """
    Who has the problem.
    """


class Hypothesis(HasIdentifier):
    """
    What the experiment tests.
    """

    refuted_if: Text
    """
    The result that would prove it wrong.
    """


class Solution(HasIdentifier):
    """
    One of the solutions compared.
    """

    uses_language_model: bool
    """
    Whether its runs ask a language model.
    """


class Cost(Record):
    """
    The most an experiment may cost.
    """

    amount: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    """
    How much, in the unit; every run states its cost in the same one.
    """

    unit: Text
    """
    Such as dollars or minutes.
    """


# %% the plan


class Plan(Record):
    """
    What is fixed before the first counted run.
    """

    experiment: Text
    """
    The id of the experiment.
    """

    problem: ResearchProblem
    """
    The problem (id, text) and who has it (who).
    """

    sources: Annotated[tuple[Text, ...], Field(min_length=1)]
    """
    Where the problem, the cases and earlier work come from.
    """

    hypotheses: Annotated[tuple[Hypothesis, ...], Field(min_length=1)]
    """
    What is tested (id, text), and what would prove it wrong (refuted_if).
    """

    solutions: Annotated[tuple[Solution, ...], Field(min_length=2)]
    """
    At least two compared solutions (id, text, uses_language_model).
    """

    main_measure: HasIdentifier
    """
    The measure that decides (text), and the part of the results that holds it (id).
    """

    runs: Annotated[tuple[RunBlock, ...], Field(min_length=1)]
    """
    The size: blocks of solutions, cases and seeds, of which every combination runs.
    """

    smallest_effect: Text
    """
    The smallest difference this size can show.
    """

    stopping_rule: Text
    """
    When the runs end.
    """

    cost_limit: Cost
    """
    The most all runs together may cost (amount, unit).
    """

    results_command: Annotated[tuple[Word, ...], Field(min_length=1)]
    """
    The command, as a list, that prints the results from the runs' files.
    """

    not_saved: dict[SavedFileKind, Text] = field(default_factory=dict)
    """
    The kinds of file the runs do not have, each with the reason.
    """

    @property
    def planned_runs(self) -> Counter[RunKey]:
        """
        How often each run is planned.
        """
        return Counter(key for block in self.runs for key in block.run_keys)

    @property
    def solution_identifiers(self) -> frozenset[str]:
        """
        The ids of the compared solutions.
        """
        return frozenset(solution.id for solution in self.solutions)

    def needed_files(self, *, solution_identifier: str) -> tuple[SavedFileKind, ...]:
        """
        :param solution_identifier: The solution that ran.
        :return: What each of its runs must save.
        """
        asks_language_model = any(
            solution.uses_language_model
            for solution in self.solutions
            if solution.id == solution_identifier
        )
        kinds = SavedFileKind.needed_for_video()
        if asks_language_model:
            kinds += SavedFileKind.needed_for_language_model()
        return tuple(kind for kind in kinds if kind not in self.not_saved)

    def contradictions(self, *, place: str) -> Iterable[Problem]:
        """
        :param place: The plan's file.
        :return: Where parts of the plan do not fit together.
        """
        records = (self.problem, *self.hypotheses, *self.solutions)
        identifiers = Counter([self.experiment, *(record.id for record in records)])
        for identifier, count in identifiers.items():
            if count > 1:
                yield Problem(f"{place}: {identifier}", f"is the id of {count} things")
        for key, count in self.planned_runs.items():
            if count > 1:
                yield Problem(f"{place}: runs", f"plans {key} {count} times")
        run_solutions = {key.solution for key in self.planned_runs}
        for solution in sorted(run_solutions - self.solution_identifiers):
            yield Problem(f"{place}: runs", f"names the unknown solution {solution}")
        for solution in sorted(self.solution_identifiers - run_solutions):
            yield Problem(f"{place}: runs", f"has no run of the solution {solution}")
        if set(SavedFileKind.needed_for_language_model()) & self.not_saved.keys():
            yield Problem(
                f"{place}: not_saved",
                "leaves out a prompt or raw answers; these are always saved",
            )
