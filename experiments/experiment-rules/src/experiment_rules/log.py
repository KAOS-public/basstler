"""
What is written down after the plan, and is only ever added to.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import date
from enum import StrEnum
from typing import Annotated, Any

from pydantic import Field

from experiment_rules.plan import HasIdentifier, Plan, RunBlock
from experiment_rules.record import Problem, Record, Text
from experiment_rules.run import Run


class Change(Record):
    """
    Something that was changed after the first counted run.
    """

    about: Text
    """
    The file seen from the experiment's folder, or the part of the plan.
    """

    what: Text
    """
    What is different now.
    """

    reason: Text
    """
    Why it was changed.
    """


class LeftOutRuns(RunBlock):
    """
    Planned runs that do not count.
    """

    reason: Text
    """
    Why they do not count.
    """

    folders: tuple[Text, ...] = ()
    """
    The run folders meant, if the same runs were made again and the repeats count.
    """

    def includes(self, *, run: Run, folder_name: str) -> bool:
        """
        :param run: A run's record.
        :param folder_name: The name of its folder.
        """
        is_meant = not self.folders or folder_name in self.folders
        return is_meant and run.key in self.run_keys


class Result(HasIdentifier):
    """
    Something the experiment found.
    """

    experiment: Text
    """
    The id of the experiment.
    """


class Verdict(StrEnum):
    """
    What a result says about a hypothesis.
    """

    SUPPORTS = "supports"
    REFUTES = "refutes"
    UNCLEAR = "unclear"


class Evidence(Record):
    """
    The link from a result to a hypothesis.
    """

    id: Text
    """
    Its own id.
    """

    result: Text
    """
    The id of the result.
    """

    hypothesis: Text
    """
    The id of the hypothesis.
    """

    verdict: Verdict
    """
    What the result says about the hypothesis.
    """


class Forecast(HasIdentifier):
    """
    What a solution may become; never evidence.
    """

    solution: Text
    """
    The id of the solution.
    """

    chance: Annotated[float, Field(ge=0, le=1)]
    """
    How likely it is, from 0 to 1.
    """

    check_on: date
    """
    The day it is compared with what happened.
    """


class ExperimentLog(Record):
    """
    Everything written down after the plan.
    """

    changes: tuple[Change, ...]
    """
    What changed after the first counted run (about, what, reason); may be empty.
    """

    left_out: tuple[LeftOutRuns, ...]
    """
    Planned runs that do not count (solutions, cases, seeds, reason); may be empty.
    """

    results: Annotated[tuple[Result, ...], Field(min_length=1)]
    """
    What was found (id, text, experiment).
    """

    evidence: Annotated[tuple[Evidence, ...], Field(min_length=1)]
    """
    What each result says about a hypothesis (id, result, hypothesis, verdict).
    """

    forecasts: Annotated[tuple[Forecast, ...], Field(min_length=1)]
    """
    What may come of a solution (id, text, solution, chance, check_on).
    """

    @staticmethod
    def raw_entries(*, data: Any) -> Iterable[Any]:
        """
        :param data: What was read from a log, complete or not.
        :return: Every entry in it, of whatever kind, complete or not.
        """
        for part in data.values() if isinstance(data, dict) else [data]:
            entries = part if isinstance(part, list) else [part]
            yield from (entry for entry in entries if entry)

    @staticmethod
    def is_kept(*, entry: Any, by: Any) -> bool:
        """
        :param entry: An entry of an earlier log.
        :param by: An entry of the log now.
        :return: Whether all that was written then still stands, perhaps with more.
        """
        if isinstance(entry, dict) and isinstance(by, dict):
            return all(name in by and by[name] == entry[name] for name in entry)
        return entry == by

    def link_problems(self, *, plan: Plan, place: str) -> Iterable[Problem]:
        """
        :param plan: The plan whose parts the entries refer to.
        :param place: The log's file.
        :return: The links that lead nowhere, and the ids used twice.
        """
        hypotheses = {hypothesis.id for hypothesis in plan.hypotheses}
        results = {result.id for result in self.results}
        links = [
            *(
                (entry.id, entry.experiment, {plan.experiment})
                for entry in self.results
            ),
            *((entry.id, entry.result, results) for entry in self.evidence),
            *((entry.id, entry.hypothesis, hypotheses) for entry in self.evidence),
            *(
                (entry.id, entry.solution, plan.solution_identifiers)
                for entry in self.forecasts
            ),
        ]
        for identifier, target, known in links:
            if target not in known:
                yield Problem(
                    f"{place}: {identifier}",
                    f"refers to {target}, which does not exist; known: "
                    + ", ".join(sorted(known)),
                )
        for hypothesis in sorted(
            hypotheses - {link.hypothesis for link in self.evidence}
        ):
            yield Problem(f"{place}: evidence", f"says nothing about {hypothesis}")
        for result in sorted(results - {link.result for link in self.evidence}):
            yield Problem(f"{place}: evidence", f"does not use the result {result}")
        identifiers = Counter(
            entry.id for entry in (*self.results, *self.evidence, *self.forecasts)
        )
        for identifier, count in identifiers.items():
            if count > 1:
                yield Problem(f"{place}: {identifier}", f"is the id of {count} entries")
