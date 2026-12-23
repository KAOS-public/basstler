"""
The tree of calls a test makes, put together from what each of its processes recorded.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path

from basstler.flows_from_tests.call_recorder import (
    PlainProgram,
    RecordingFile,
    StepKind,
)
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% what the processes wrote


class RecordedStepData(ValidatedJSONModel):
    """
    One node as a recorded process wrote it.
    """

    kind: StepKind
    """
    What it stands for.
    """

    name: str
    """
    The function's file and qualified name, or a program's words.
    """

    starts: list[int]
    """
    When it ran, on the computer's clock.
    """

    line: int
    """
    The line of the calling function that first called it.
    """

    count: int
    """
    How often it ran.
    """

    children: list[RecordedStepData]
    """
    What it called, in the order each was first called.
    """


class RecordedProcess(ValidatedJSONModel):
    """
    What one process wrote.
    """

    trees: dict[str, RecordedStepData]
    """
    What it ran, by the test it ran it for.
    """


class SuiteOutcomes(ValidatedJSONModel):
    """
    How the tests of one pytest run ended.
    """

    outcomes: dict[str, str] = field(default_factory=dict)
    """
    How each test ended, as pytest names it.
    """

    seconds: dict[str, float] = field(default_factory=dict)
    """
    How long each test took.
    """


# %% the tree


@dataclass(frozen=True, kw_only=True)
class CallStep:
    """
    Every call of one function made at the same place of a call tree.
    """

    kind: StepKind
    """
    What it stands for.
    """

    name: str
    """
    The function's file and qualified name, or a program's words.
    """

    line: int
    """
    The line of the calling function that first called it, zero when nothing did.
    """

    count: int
    """
    How often it ran there.
    """

    children: tuple[CallStep, ...] = ()
    """
    What it called, in the order each was first called.
    """

    @property
    def is_function(self) -> bool:
        """
        Whether code of one of the repository's functions ran.
        """
        return self.kind in (StepKind.FUNCTION, StepKind.CALLBACK)

    @property
    def identity(self) -> tuple[StepKind, str]:
        """
        What tells it from the other steps of its caller.
        """
        return self.kind, self.name

    def walk(self) -> Iterator[CallStep]:
        """
        :return: The step and every step below it, in the order they are drawn.
        """
        yield self
        for child in self.children:
            yield from child.walk()

    @cached_property
    def functions(self) -> frozenset[str]:
        """
        Every function called at or below the step.
        """
        return frozenset(step.name for step in self.walk() if step.is_function)

    def renamed(self, *, paths: Mapping[str, str]) -> CallStep:
        """
        :param paths: The new path of each file that has one, by its old path.
        :return: The step and those below it, each named by its file's new path.
        """
        path, mark, name = self.name.partition("::")
        return replace(
            self,
            name=f"{paths.get(path, path)}{mark}{name}",
            children=tuple(child.renamed(paths=paths) for child in self.children),
        )


@dataclass(kw_only=True)
class StepBuilder:
    """
    A step whose children are still being put together from several processes.
    """

    kind: StepKind
    """
    What it stands for.
    """

    name: str
    """
    The function's file and qualified name, or a program's words.
    """

    line: int = 0
    """
    The line of the calling function that first called it.
    """

    count: int = 0
    """
    How often it ran.
    """

    children: dict[tuple[StepKind, str], StepBuilder] = field(default_factory=dict)
    """
    What it called, by what tells its children apart.
    """

    def add(self, *, step: RecordedStepData) -> StepBuilder:
        """
        Add a child, or its calls to those of the same child.

        :return: The child.
        """
        child = self.children.setdefault(
            (step.kind, step.name),
            StepBuilder(kind=step.kind, name=step.name, line=step.line),
        )
        child.count += step.count
        return child

    def built(self) -> CallStep:
        """
        :return: The step with what it called, without the loading of modules and the
            test's preparation where they ran nothing of the repository.
        """
        children = tuple(child.built() for child in self.children.values())
        return CallStep(
            kind=self.kind,
            name=self.name,
            line=self.line,
            count=self.count,
            children=tuple(
                child
                for child in children
                if child.children
                or child.kind not in (StepKind.LOADING, StepKind.PREPARATION)
            ),
        )


@dataclass(frozen=True, kw_only=True)
class ProcessTrees:
    """
    What every process of one test recorded.
    """

    trees: tuple[RecordedStepData, ...]
    """
    The tree of each process, the test's own first and the others as they started.
    """

    @cached_property
    def program_starts(self) -> tuple[tuple[int, int], ...]:
        """
        When each program other than git was started, and the identity of its node.
        """
        starts = []
        waiting = [child for tree in self.trees for child in tree.children]
        while waiting:
            step = waiting.pop()
            waiting.extend(step.children)
            if step.kind is StepKind.PROGRAM:
                starts.extend(
                    (start, id(step))
                    for start in step.starts
                    if not step.name.startswith(PlainProgram.GIT)
                )
        return tuple(sorted(starts))

    def processes_by_program(self) -> dict[int, list[RecordedStepData]]:
        """
        :return: The processes started by each program node, by the node's identity;
            those nothing recorded started under the test's own process.
        """
        started: dict[int, list[RecordedStepData]] = {}
        for tree in self.trees[1:]:
            earlier = [
                node for start, node in self.program_starts if start <= tree.starts[0]
            ]
            starter = earlier[-1] if earlier else id(self.trees[0])
            started.setdefault(starter, []).append(tree)
        return started

    def tree(self) -> CallStep:
        """
        :return: The calls of every process as one tree, each process where it was
            started.
        """
        started = self.processes_by_program()
        root = StepBuilder(kind=StepKind.PROGRAM, name=self.trees[0].name, count=1)
        waiting = [(root, self.trees[0])]
        while waiting:
            builder, recorded = waiting.pop(0)
            for child in recorded.children:
                waiting.append((builder.add(step=child), child))
            for process in started.get(id(recorded), []):
                if process.name == builder.name:
                    waiting.append((builder, process))
                else:
                    waiting.append((builder.add(step=process), process))
        return root.built()


# %% the tests of one run


@dataclass(frozen=True, kw_only=True)
class RecordedTest:
    """
    One test: how it ended and what it called.
    """

    identifier: str
    """
    The test's identifier, as pytest names it from the repository's root.
    """

    outcome: str
    """
    How it ended, as pytest names it.
    """

    seconds: float
    """
    How long it took while it was recorded.
    """

    tree: CallStep
    """
    What it called; the root stands for the test itself.
    """

    @property
    def passed(self) -> bool:
        """
        Whether it passed.
        """
        return self.outcome == "passed"


@dataclass(frozen=True, kw_only=True)
class RecordingDirectory:
    """
    The directory the processes of one pytest run wrote into.
    """

    directory: Path
    """
    The directory.
    """

    def tests(self) -> tuple[RecordedTest, ...]:
        """
        :return: Each test that ran, in name order; none when pytest could not run.
        """
        outcomes_path = self.directory / RecordingFile.OUTCOMES
        if not outcomes_path.exists():
            return ()
        ending = SuiteOutcomes.from_json(
            data=json.loads(TextFile(path=outcomes_path).read())
        )
        return tuple(
            RecordedTest(
                identifier=test,
                outcome=ending.outcomes[test],
                seconds=ending.seconds[test],
                tree=ProcessTrees(
                    trees=tuple(sorted(trees, key=lambda tree: tree.starts[0]))
                ).tree(),
            )
            for test, trees in sorted(self.trees_by_test().items())
            if test in ending.outcomes
        )

    def trees_by_test(self) -> dict[str, list[RecordedStepData]]:
        """
        :return: What each process ran for each test.
        """
        trees: dict[str, list[RecordedStepData]] = {}
        for path in self.directory.glob(f"*{RecordingFile.CALLS_SUFFIX}"):
            process = RecordedProcess.from_json(
                data=json.loads(TextFile(path=path).read())
            )
            for test, tree in process.trees.items():
                trees.setdefault(test, []).append(tree)
        return trees
