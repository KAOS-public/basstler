"""
The checks of the rules a program can decide.
"""

from __future__ import annotations

import json
import math
import os
import string
import subprocess
from abc import ABC, abstractmethod
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any

from experiment_rules.experiment import Experiment, ExperimentFile
from experiment_rules.file_content import JSONContent, parse_yaml
from experiment_rules.log import ExperimentLog
from experiment_rules.plan import Plan, SavedFileKind
from experiment_rules.record import Problem

COMMIT_IDENTIFIER_LENGTHS = (40, 64)
"""
The digits of a full git commit id, by git's two hash functions.
"""

COUNTED_RUNS = "counted_runs"
"""
The part of the results that names the run folders they were computed from.
"""

# %% the base


@dataclass(frozen=True)
class RuleCheck(ABC):
    """
    Decides one rule for one experiment.
    """

    experiment: Experiment
    """
    The experiment looked at.
    """

    @property
    @abstractmethod
    def rule(self) -> str:
        """
        The rule, as a sentence that is true when it holds.
        """

    @abstractmethod
    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        """
        :param plan: The experiment's plan.
        :return: What breaks the rule.
        """

    @abstractmethod
    def facts(self, *, plan: Plan) -> Iterable[str]:
        """
        :param plan: The experiment's plan.
        :return: What a reader should know, whether or not the rule holds.
        """

    def problems_without_plan(self) -> Iterable[Problem]:
        """
        What breaks the rule whatever the plan says.
        """
        return ()

    def problems(self) -> Iterable[Problem]:
        """
        Everything that breaks the rule, a missing plan included.
        """
        yield from self.problems_without_plan()
        plan = self.experiment.plan.record
        if plan:
            yield from self.problems_under(plan=plan)
        else:
            yield Problem(ExperimentFile.PLAN, "is needed complete to check the rest")


# %% the plan


class PlanIsComplete(RuleCheck):
    """
    Rule 2: the plan says all it has to.
    """

    @property
    def rule(self) -> str:
        return "The plan is written down and complete"

    def problems(self) -> Iterable[Problem]:
        """
        What :meth:`RuleCheck.problems` gives, for the plan itself.
        """
        read = self.experiment.plan
        return read.problems or self.problems_under(plan=read.record)

    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        return plan.contradictions(place=ExperimentFile.PLAN)

    def facts(self, *, plan: Plan) -> Iterable[str]:
        yield (
            f"{plan.planned_runs.total()} runs of {len(plan.solutions)} solutions are "
            f"planned, for at most {plan.cost_limit.amount:g} {plan.cost_limit.unit}."
        )
        for kind, reason in plan.not_saved.items():
            yield f"The runs do not save {kind}: {reason}"


class PlanCameFirst(RuleCheck):
    """
    Rule 2: nothing fixed was changed once the runs had begun.
    """

    @property
    def rule(self) -> str:
        return "The plan came before the runs, and later changes are listed"

    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        repository = self.experiment.repository
        history = self.experiment.versions(place=".")
        if repository.cut_off_commits & {version.commit for version in history}:
            yield Problem(
                "this clone",
                "lacks the start of the experiment's history; run git fetch --unshallow",
            )
        added_in = {
            version.path: version.commit
            for version in self.experiment.versions(place=ExperimentFile.RUNS)
        }
        plan_path = self.experiment.folder / ExperimentFile.PLAN
        plan_now = repository.content_identifier(
            commit=self.experiment.commit, path=plan_path
        )
        for name, read in self.experiment.runs.items():
            if read.record is None:
                continue
            commit = read.record.code_commit
            is_full = len(commit) in COMMIT_IDENTIFIER_LENGTHS
            if not is_full or set(commit) - set(string.hexdigits):
                yield Problem(read.place, f"names {commit}, which is no full commit id")
                continue
            added = added_in[self.experiment.folder / read.place]
            if commit == added or not repository.is_ancestor(
                ancestor=commit, descendant=added
            ):
                yield Problem(
                    read.place,
                    f"names the commit {commit[:10]}, which is not in the history "
                    "before it. A squash or rebase loses this order",
                )
                continue
            if repository.content_identifier(commit=commit, path=plan_path) != plan_now:
                yield Problem(
                    ExperimentFile.PLAN,
                    f"was not there yet, or was different, when run {name} was made",
                )
        yield from self._unlisted_changes()

    def _changed_files(self) -> dict[PurePosixPath, str]:
        """:return: The files changed since a run, each with such a run."""
        experiment = self.experiment
        commits = {
            run.code_commit: name
            for name, run in experiment.counted_runs.items()
            if experiment.repository.is_ancestor(
                ancestor=run.code_commit, descendant=experiment.commit
            )
        }
        records = {
            PurePosixPath(place)
            for place in (
                ExperimentFile.PLAN,
                ExperimentFile.LOG,
                ExperimentFile.RESULTS,
                ExperimentFile.READ_ME,
            )
        }
        return {
            path: name
            for commit, name in commits.items()
            for path in experiment.repository.files_changed_since(
                commit=commit, now=experiment.commit, folder=experiment.folder
            )
            if path not in records and path.parts[0] != ExperimentFile.RUNS
        }

    def _unlisted_changes(self) -> Iterable[Problem]:
        """:return: The changed files the log does not speak of."""
        log = self.experiment.log.record
        listed = (
            {PurePosixPath(change.about) for change in log.changes} if log else set()
        )
        for path, run in sorted(self._changed_files().items()):
            if path not in listed:
                yield Problem(
                    path.as_posix(),
                    f"is new or changed since run {run} was made; {ExperimentFile.LOG} does not "
                    "list the change",
                )

    def facts(self, *, plan: Plan) -> Iterable[str]:
        versions = self.experiment.versions(place=ExperimentFile.PLAN)
        yield f"The plan was last changed in commit {versions[0].commit[:10]}."
        log = self.experiment.log.record
        for change in log.changes if log else ():
            yield f"Changed later: {change.about}: {change.what} Reason: {change.reason}"


# %% the runs


class RunsAreComplete(RuleCheck):
    """
    Rule 6 and the video rule: each counted run saved its files.
    """

    @property
    def rule(self) -> str:
        return "Every counted run saved everything, and its files are unchanged"

    def problems_without_plan(self) -> Iterable[Problem]:
        """
        The missing and malformed records.
        """
        if not self.experiment.runs:
            yield Problem(f"{ExperimentFile.RUNS}/", "is not committed or holds no run")
        named = set()
        for name, read in self.experiment.runs.items():
            yield from read.problems
            folder = self.experiment.copy / ExperimentFile.RUNS / name
            named.add(folder / ExperimentFile.RUN_RECORD)
            if read.record:
                files = read.record.files.values()
                named |= {folder / file.path for file in files}
                for file in files:
                    yield from file.problems(run_folder=folder, place=read.place)
        for path in sorted((self.experiment.copy / ExperimentFile.RUNS).rglob("*")):
            if path.is_file() and path not in named:
                yield Problem(
                    path.relative_to(self.experiment.copy).as_posix(),
                    f"is not named in a {ExperimentFile.RUN_RECORD}, so it may change "
                    "unseen; name it there or move it out",
                )

    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        counted = {run.solution for run in self.experiment.counted_runs.values()}
        for solution in sorted(plan.solution_identifiers - counted):
            yield Problem(
                f"{ExperimentFile.RUNS}/", f"has no run of {solution} that counts"
            )
        for name, run in self.experiment.counted_runs.items():
            place = self.experiment.record_place(run=name)
            run_folder = (self.experiment.copy / place).parent
            is_broken = any(
                problem
                for file in run.files.values()
                for problem in file.problems(run_folder=run_folder, place=place)
            )
            if not run.outcome:
                yield Problem(f"{place}: outcome", "is empty, but the run counts")
            for kind in plan.needed_files(solution_identifier=run.solution):
                if kind not in run.files:
                    yield Problem(f"{place}: files", f"lacks {kind}")
            for file in () if is_broken else run.files.values():
                if file.is_empty(run_folder=run_folder):
                    yield Problem(place, f"names {file.path}, which is empty")
            if SavedFileKind.DECISIONS in run.files and not is_broken:
                yield from run.decision_problems(run_folder=run_folder, place=place)
            for path, count in Counter(
                file.path for file in run.files.values()
            ).items():
                if count > 1:
                    yield Problem(place, f"gives {path} as {count} kinds of file")

    def facts(self, *, plan: Plan) -> Iterable[str]:
        same_files = defaultdict(list)
        for name, run in self.experiment.counted_runs.items():
            same_files[frozenset(file.sha256 for file in run.files.values())].append(
                name
            )
        for hashes, names in same_files.items():
            if hashes and len(names) > 1:
                yield f"These runs saved exactly the same files: {', '.join(names)}."
        runs = self.experiment.runs.values()
        parts = Counter(part for read in runs for part in read.further_parts)
        kinds = Counter(
            kind
            for read in runs
            if read.record
            for kind in read.record.files.keys() - set(SavedFileKind)
        )
        for kind, count in sorted(kinds.items()):
            yield f"Saved besides, with its hash checked: {kind} ({count} runs)."
        for part, count in sorted(parts.items()):
            yield f"Said besides in {ExperimentFile.RUN_RECORD}, not checked: {part} ({count} runs)."


class NoRunIsHidden(RuleCheck):
    """
    Rule 6: the runs are the planned ones, and none disappeared.
    """

    @property
    def rule(self) -> str:
        return "No run is missing, doubled, changed or removed"

    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        records = {
            name: read.record
            for name, read in self.experiment.runs.items()
            if read.record
        }
        blocks = self.experiment.left_out
        repeated = {folder for block in blocks for folder in block.folders}
        made = defaultdict(list)
        for name, run in records.items():
            if name not in repeated:
                made[run.key].append(name)
        left_out = {
            key for block in blocks if not block.folders for key in block.run_keys
        }
        for key in sorted(plan.planned_runs.keys() - made.keys() - left_out):
            yield Problem(ExperimentFile.RUNS, f"has no run for {key}")
        for key, names in sorted(made.items()):
            if key not in plan.planned_runs:
                yield Problem(
                    self.experiment.record_place(run=names[0]), f"is not planned: {key}"
                )
            if len(names) > 1:
                yield Problem(
                    ExperimentFile.RUNS, f"has {len(names)} runs for {key}: {names}"
                )
        for block in blocks:
            for folder in block.folders:
                run = records.get(folder)
                if not run or not block.includes(run=run, folder_name=folder):
                    yield Problem(
                        f"{ExperimentFile.LOG}: left_out",
                        f"names the folder {folder}, which holds no such run",
                    )
        excused = {key for block in blocks for key in block.run_keys}
        for key in sorted(excused - plan.planned_runs.keys()):
            yield Problem(ExperimentFile.LOG, f"leaves out a run never planned: {key}")
        cost = self._cost
        limit = plan.cost_limit.amount
        if cost > limit and not math.isclose(cost, limit):
            yield Problem(
                f"{ExperimentFile.PLAN}: cost_limit",
                f"allows {plan.cost_limit.amount:g} {plan.cost_limit.unit}; "
                f"the runs cost {cost:g}",
            )
        yield from self._other_places(plan=plan)

    def _other_places(self, *, plan: Plan) -> Iterable[Problem]:
        """
        :param plan: The experiment's plan.
        :return: The other folders this experiment has or had a plan in.
        """
        repository = self.experiment.repository
        versions = repository.versions(
            commit=self.experiment.commit,
            pathspec=f":(top,glob)**/{ExperimentFile.PLAN}",
        )
        own_path = self.experiment.folder / ExperimentFile.PLAN
        for version in versions:
            if version.is_deletion or version.path == own_path:
                continue
            content = os.fsdecode(repository.content(version=version))
            if self._names_experiment(plan=plan, content=content):
                yield Problem(
                    version.path.as_posix(),
                    f"plans {plan.experiment} too, now or earlier; its runs count as well",
                )

    @staticmethod
    def _names_experiment(*, plan: Plan, content: str) -> bool:
        """
        :param plan: The experiment's plan.
        :param content: Another plan, which may be broken YAML.
        :return: Whether that is a plan of the same experiment.
        """
        for line in content.replace("{", "\n").replace(",", "\n").splitlines():
            name, _, value = line.partition(" #")[0].partition(":")
            words = [text.strip(" \t}'\"") for text in (name, value)]
            if words == ["experiment", plan.experiment]:
                return True
        return False

    @property
    def _cost(self) -> float:
        """
        What all recorded runs cost together, those that do not count included.
        """
        records = (read.record for read in self.experiment.runs.values())
        return sum(run.cost for run in records if run)

    def problems_without_plan(self) -> Iterable[Problem]:
        """
        The runs that are not what was first committed.
        """
        contents = defaultdict(set)
        runs_path = self.experiment.folder / ExperimentFile.RUNS
        folders = {
            version.path.relative_to(runs_path).parts[0]
            for version in self.experiment.versions(place=ExperimentFile.RUNS)
            if runs_path in version.path.parent.parents
        }
        gone = folders - self.experiment.runs.keys()
        for name in sorted(gone):
            yield Problem(
                f"{ExperimentFile.RUNS}/{name}", "was committed once and is gone"
            )
        for version in self.experiment.versions(place=ExperimentFile.RUNS):
            if (
                version.path.name == ExperimentFile.RUN_RECORD
                and not version.is_deletion
            ):
                contents[version.path].add(version.content_identifier)
        for path, identifiers in sorted(contents.items()):
            place = path.relative_to(self.experiment.folder).as_posix()
            if path.relative_to(runs_path).parts[0] in gone:
                continue
            if not (self.experiment.copy / place).is_file():
                yield Problem(place, "was committed once and is gone")
            elif len(identifiers) > 1:
                yield Problem(place, "was changed after it was first committed")

    def facts(self, *, plan: Plan) -> Iterable[str]:
        yield (
            f"{len(self.experiment.counted_runs)} runs count. All recorded runs cost "
            f"{self._cost:g} {plan.cost_limit.unit}."
        )
        for block in self.experiment.left_out:
            outcomes = {
                name: f"{read.record.key}. Outcome: {json.dumps(read.record.outcome)}"
                for name, read in self.experiment.runs.items()
                if read.record and block.includes(run=read.record, folder_name=name)
            }
            for name, outcome in outcomes.items():
                yield f"Left out: {name}, {outcome}. Reason: {block.reason}"
            made = {self.experiment.runs[name].record.key for name in outcomes}
            for key in sorted(set(block.run_keys) - made):
                yield f"Left out: {key}, never recorded. Reason: {block.reason}"


# %% the results


class ResultsAreRecomputed(RuleCheck):
    """
    Rule 6: one program computes every number from the runs' files.
    """

    @property
    def rule(self) -> str:
        return "Every number in the results comes out of the runs again"

    def problems_without_plan(self) -> Iterable[Problem]:
        """
        The missing results.
        """
        return self.experiment.results.problems

    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        written = self.experiment.results.value
        if written is None:
            return
        yield from self._content_problems(plan=plan, written=written)
        place = f"{ExperimentFile.PLAN}: results_command"
        first = self._recomputed(plan=plan)
        if first.returncode:
            last_words = os.fsdecode(first.stderr).strip().splitlines()[-1:]
            yield Problem(place, f"fails: {' '.join(last_words)}")
            return
        if first.stdout != self._recomputed(plan=plan).stdout:
            yield Problem(place, "prints something else when it is run again")
        without_runs = self._recomputed(plan=plan, missing=ExperimentFile.RUNS)
        if first.stdout == without_runs.stdout:
            yield Problem(place, "prints the same without the runs, so it ignores them")
        printed = JSONContent.parse(content=first.stdout, place=place)
        if printed.problems:
            yield Problem(place, "prints more than one JSON text, or a key twice")
            return
        before = dict(self._values(value=written))
        after = dict(self._values(value=printed.value))
        for name in sorted(before.keys() | after.keys(), key=str):
            if before.get(name) != after.get(name):
                yield Problem(
                    f"{ExperimentFile.RESULTS}: {' > '.join(map(str, name))}",
                    f"says {before.get(name, 'nothing')}; "
                    f"the runs give {after.get(name, 'nothing')}",
                )

    def facts(self, *, plan: Plan) -> Iterable[str]:
        yield f"Computed again with: {' '.join(plan.results_command)}"

    def _content_problems(
        self, *, plan: Plan, written: dict[str, Any]
    ) -> Iterable[Problem]:
        """
        :param plan: The experiment's plan.
        :param written: The committed results.
        :return: The solutions and the runs the results do not speak of.
        """
        measure = written.get(plan.main_measure.id)
        values = measure.items() if isinstance(measure, dict) else ()
        named = {name for name, value in values if value not in (None, "", [], {})}
        for solution in sorted(plan.solution_identifiers - named):
            yield Problem(
                f"{ExperimentFile.RESULTS}: {plan.main_measure.id}",
                f"does not give the main measure for {solution}",
            )
        if written.get(COUNTED_RUNS) != sorted(self.experiment.counted_runs):
            yield Problem(
                f"{ExperimentFile.RESULTS}: {COUNTED_RUNS}",
                "does not list exactly the runs that count, sorted by folder name",
            )

    def _recomputed(
        self, *, plan: Plan, missing: ExperimentFile = ExperimentFile.RESULTS
    ) -> subprocess.CompletedProcess[bytes]:
        """
        :param plan: The plan with the command.
        :param missing: What is taken away besides the results and the README.
        :return: How the command ended in a fresh copy of the experiment's folder.
        """
        experiment = self.experiment
        with (
            TemporaryDirectory() as taken_away,
            experiment.repository.copy_of(
                commit=experiment.commit, folder=experiment.folder
            ) as folder,
        ):
            for place in {missing, ExperimentFile.RESULTS, ExperimentFile.READ_ME}:
                if (folder / place).exists():
                    (folder / place).rename(Path(taken_away, place))
            return subprocess.run(plan.results_command, cwd=folder, capture_output=True)

    @classmethod
    def _values(
        cls, *, value: Any, name: tuple[str | int, ...] = ()
    ) -> Iterator[tuple[tuple[str | int, ...], str]]:
        """
        :param value: A part of the results.
        :param name: The names that lead to it.
        :return: Every single value in it as JSON, with the names that lead to it.
        """
        if isinstance(value, dict | list) and value:
            parts = value.items() if isinstance(value, dict) else enumerate(value)
            for key, part in parts:
                yield from cls._values(value=part, name=(*name, key))
        else:
            yield name, json.dumps(value)


# %% the links


class FindingsAreLinked(RuleCheck):
    """
    Rule 10: problem, hypothesis, experiment, result, evidence and forecast.
    """

    @property
    def rule(self) -> str:
        return "Every finding is linked, and none replaced an earlier one"

    def problems_without_plan(self) -> Iterable[Problem]:
        """
        The missing parts of the log, and the entries it lost.
        """
        log = self.experiment.log
        yield from log.problems
        if log.record:
            yield from self._removed_entries(log=log.record)

    def problems_under(self, *, plan: Plan) -> Iterable[Problem]:
        log = self.experiment.log.record
        if log:
            yield from log.link_problems(plan=plan, place=ExperimentFile.LOG)

    def _removed_entries(self, *, log: ExperimentLog) -> Iterable[Problem]:
        """
        :param log: The log as it is now.
        :return: The entries of earlier logs that are changed or gone.
        """
        reported = set()
        kept = list(
            ExperimentLog.raw_entries(
                data=parse_yaml(
                    content=(self.experiment.copy / ExperimentFile.LOG).read_bytes(),
                    place=ExperimentFile.LOG,
                )
            )
        )
        explained = {
            change.what for change in log.changes if change.about == ExperimentFile.LOG
        }
        for version in self.experiment.versions(place=ExperimentFile.LOG):
            commit = version.commit[:10]
            if version.is_deletion or any(commit in what for what in explained):
                continue
            way_out = (
                f"to skip that version, list {ExperimentFile.LOG} under changes and "
                f"write {commit} in its what"
            )
            data = parse_yaml(
                content=self.experiment.repository.content(version=version),
                place=f"{ExperimentFile.LOG} in the earlier commit {commit} ({way_out})",
            )
            for entry in ExperimentLog.raw_entries(data=data):
                is_kept = any(log.is_kept(entry=entry, by=now) for now in kept)
                if is_kept or f"{entry}" in reported:
                    continue
                reported.add(f"{entry}")
                yield Problem(
                    ExperimentFile.LOG,
                    f"no longer holds an entry of commit {commit}: {entry}. Put it "
                    f"back, or, {way_out}",
                )

    def facts(self, *, plan: Plan) -> Iterable[str]:
        log = self.experiment.log.record
        if log:
            verdicts = Counter(entry.verdict for entry in log.evidence)
            yield "Evidence: " + ", ".join(
                f"{count} {verdict}" for verdict, count in sorted(verdicts.items())
            )


BEFORE_RUNS = (PlanIsComplete,)
"""
What has to hold before the first counted run.
"""

AFTER_RUNS = (
    PlanIsComplete,
    PlanCameFirst,
    RunsAreComplete,
    NoRunIsHidden,
    ResultsAreRecomputed,
    FindingsAreLinked,
)
"""
What has to hold for a finished experiment.
"""
