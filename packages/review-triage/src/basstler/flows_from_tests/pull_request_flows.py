"""
From a base and a head commit to the flows that show what changed between them.
"""

from __future__ import annotations

import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.directory_tree import DirectoryTree
from basstler.flows_from_tests.call_tree import CallStep, RecordedTest
from basstler.flows_from_tests.changed_functions import (
    ChangedFunction,
    FunctionCatalog,
    FunctionChangeKind,
    SourceChange,
)
from basstler.flows_from_tests.test_choice import (
    CandidateTest,
    EntryFirst,
    ObservedCalls,
    TestChoice,
)
from basstler.flows_from_tests.test_run import RecordedCopy, SurveyPlan
from basstler.flows_from_tests.tree_comparison import ComparedStep, TreeComparison
from basstler.git.command_options import GitOption
from basstler.git.commands import HasGitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange
from basstler.git.worktree import ScratchWorktree

# %% what was observed


@dataclass(frozen=True, kw_only=True)
class Observation:
    """
    What the surveyed and the chosen tests ran at the base and the head.
    """

    change: SourceChange
    """
    What the change does to the sources.
    """

    head_survey: tuple[RecordedTest, ...]
    """
    What each surveyed test ran at the head.
    """

    base_survey: tuple[RecordedTest, ...]
    """
    What each surveyed test ran at the base, under the head's paths; empty when the
    change removes no function.
    """

    catalog: FunctionCatalog
    """
    The functions of the head.
    """

    base_catalog: FunctionCatalog
    """
    The functions of the base, under the head's paths.
    """

    @cached_property
    def removed_names(self) -> frozenset[str]:
        """
        The functions the change removes.
        """
        return frozenset(
            name
            for name, function in self.change.functions.items()
            if function.kind is FunctionChangeKind.REMOVED
        )

    @cached_property
    def observed(self) -> ObservedCalls:
        """
        Who calls each function at the head.
        """
        return ObservedCalls(tests=self.head_survey, catalog=self.catalog)

    @cached_property
    def base_observed(self) -> ObservedCalls:
        """
        Who calls each function at the base.
        """
        return ObservedCalls(tests=self.base_survey, catalog=self.base_catalog)

    @cached_property
    def candidates(self) -> tuple[CandidateTest, ...]:
        """
        Every test that passed and ran a changed function, a removed one at the base and
        any other at the head.
        """
        remaining = frozenset(self.change.functions) - self.removed_names
        head = self.candidates_of(observed=self.observed, names=remaining)
        base = self.candidates_of(observed=self.base_observed, names=self.removed_names)
        return tuple(
            CandidateTest(
                identifier=identifier,
                heights={
                    **(base[identifier].heights if identifier in base else {}),
                    **(head[identifier].heights if identifier in head else {}),
                },
                step_count=(head.get(identifier) or base[identifier]).step_count,
            )
            for identifier in sorted({**head, **base})
        )

    @staticmethod
    def candidates_of(
        *, observed: ObservedCalls, names: frozenset[str]
    ) -> dict[str, CandidateTest]:
        """
        :param names: The functions looked for.
        :return: The tests of one survey that passed and ran one of them.
        """
        candidates = (
            CandidateTest.of_test(test=test, changed_names=names, observed=observed)
            for test in observed.tests
            if test.passed
        )
        return {each.identifier: each for each in candidates if each.heights}

    @cached_property
    def reached_names(self) -> frozenset[str]:
        """
        The changed functions a surveyed test runs, whether or not it passed.
        """
        head = frozenset().union(*(test.tree.functions for test in self.head_survey))
        base = frozenset().union(*(test.tree.functions for test in self.base_survey))
        changed = frozenset(self.change.functions)
        return (head & (changed - self.removed_names)) | (base & self.removed_names)


# %% one flow


@dataclass(frozen=True, kw_only=True)
class ComparedFlow:
    """
    One chosen test, run on both sides.
    """

    test: str
    """
    The test's identifier.
    """

    base: CallStep | None
    """
    What it ran at the base, ``None`` when it is not there.
    """

    head: CallStep | None
    """
    What it ran at the head, ``None`` when it is gone.
    """

    comparison: ComparedStep
    """
    Both as one tree.
    """

    def reached(self, *, changed: dict[str, ChangedFunction]) -> frozenset[str]:
        """
        :param changed: The changed functions, by the name a call tree gives them.
        :return: Those the flow draws.
        """
        ran = {
            step.step.name
            for step in self.comparison.walk()
            if step.step.name in changed
        }
        return frozenset(ran)


# %% the whole way


@dataclass(frozen=True, kw_only=True)
class PullRequestFlows(HasGitCommandRunner):
    """
    Runs the repository's tests at a base and a head and compares the flows of a few.
    """

    base: GitCommit
    """
    The commit the change starts from.
    """

    head: GitCommit
    """
    The commit the change ends at.
    """

    choice: TestChoice = field(default_factory=EntryFirst)
    """
    How the tests drawn are chosen.
    """

    @cached_property
    def change(self) -> SourceChange:
        """
        What the change does to the sources.
        """
        return SourceChange(
            files=CommitRange(
                git=self.git, base_commit=self.base, head_commit=self.head
            ).file_versions()
        )

    def compared(self) -> tuple[Observation, tuple[ComparedFlow, ...]]:
        """
        :return: What the tests ran, and the flows of the chosen ones.
        """
        with ExitStack() as copies:
            base, head = self.copies(removal=copies)
            observation = self.observation(base=base, head=head)
            chosen = self.choice.chosen(candidates=observation.candidates)
            return observation, self.flows(
                tests=tuple(each.identifier for each in chosen), base=base, head=head
            )

    def copies(self, *, removal: ExitStack) -> tuple[RecordedCopy, RecordedCopy]:
        """
        :param removal: What removes the copies again.
        :return: A copy of the base and one of the head, both ready to run tests unless
            there is nothing to run them for.
        """
        recordings = Path(tempfile.mkdtemp(prefix="basstler-flows-"))
        removal.callback(DirectoryTree(root=recordings).remove)
        base, head = (
            RecordedCopy(
                root=self.checked_out(commit=commit, copies=removal),
                recordings=recordings,
            )
            for commit in (self.base, self.head)
        )
        if self.change.functions:
            with ThreadPoolExecutor() as pool:
                list(pool.map(RecordedCopy.install, (base, head)))
        return base, head

    def checked_out(self, *, commit: GitCommit, copies: ExitStack) -> Path:
        """
        :param copies: What removes the copy again.
        :return: The root of a new copy of *commit*.
        """
        worktree = copies.enter_context(ScratchWorktree.added_to(git=self.git))
        worktree.run("checkout", GitOption.QUIET, GitOption.DETACH, commit.object_hash)
        return worktree.working_directory

    def observation(self, *, base: RecordedCopy, head: RecordedCopy) -> Observation:
        """
        :return: What the surveyed tests run in both copies.
        """
        changed = self.change.functions.values()
        paths = self.change.base_names
        return Observation(
            change=self.change,
            head_survey=self.survey(
                copy=head,
                paths={
                    function.path
                    for function in changed
                    if function.kind is not FunctionChangeKind.REMOVED
                },
            ),
            base_survey=tuple(
                RecordedTest(
                    identifier=test.identifier,
                    outcome=test.outcome,
                    seconds=test.seconds,
                    tree=test.tree.renamed(paths=paths),
                )
                for test in self.survey(
                    copy=base,
                    paths={
                        function.path
                        for function in changed
                        if function.kind is FunctionChangeKind.REMOVED
                    },
                )
            ),
            catalog=FunctionCatalog(texts=head.source_texts()),
            base_catalog=FunctionCatalog(
                texts={
                    paths.get(path, path): text
                    for path, text in base.source_texts().items()
                }
            ),
        )

    @staticmethod
    def survey(
        *, copy: RecordedCopy, paths: set[PurePosixPath], whole: bool = False
    ) -> tuple[RecordedTest, ...]:
        """
        :param paths: The files holding the functions looked for.
        :param whole: Whether every test that can run them runs, not a sample.
        :return: What each surveyed test runs, in name order; none without a path.
        """
        if not paths:
            return ()
        plan = SurveyPlan(
            workspace=copy.workspace, changed_paths=tuple(sorted(paths)), whole=whole
        )
        tests = copy.run(
            batches=plan.batches(),
            sampled_files=plan.sampled_files,
            sample_size=plan.sample_size,
        )
        return tuple(tests[identifier] for identifier in sorted(tests))

    def flows(
        self, *, tests: tuple[str, ...], base: RecordedCopy, head: RecordedCopy
    ) -> tuple[ComparedFlow, ...]:
        """
        :param tests: The tests chosen.
        :return: The flow of each, run alone in a process of its own at both commits.
        """
        batches = [(test,) for test in tests]
        with ThreadPoolExecutor() as pool:
            base_runs, head_runs = pool.map(
                lambda copy: copy.run(batches=batches), (base, head)
            )
        comparison = TreeComparison(changed_functions=self.change.functions)
        flows = []
        for test in tests:
            before = base_runs[test].tree if test in base_runs else None
            after = head_runs[test].tree if test in head_runs else None
            if before is not None:
                before = before.renamed(paths=self.change.base_names)
            flows.append(
                ComparedFlow(
                    test=test,
                    base=before,
                    head=after,
                    comparison=comparison.compared(base=before, head=after),
                )
            )
        return tuple(flows)
