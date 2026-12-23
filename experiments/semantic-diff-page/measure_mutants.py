"""
Reprints every source file of this repository, changes one thing in a third of its
functions at random, and counts the changed functions the tool calls the same.

Reprinting drops the comments, so a function left to read only for its comments counts
as called the same. Most of these changes alter behaviour, but none is shown to by
running it, so this stands beside the planted changes. Run from the repository's root:
``python experiments/semantic-diff-page/measure_mutants.py <empty directory> 1 2 3``.
"""

from __future__ import annotations

import ast
import random
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import ClassVar

from cyclopts import App

from basstler.code_catalogue.python_source import ParsedSource
from basstler.git.commands import GitCommandRunner
from basstler.locations import FileSuffix
from basstler.semantic_diff.comparison import CommitComparison
from basstler.semantic_diff.verdicts import ReadingReason
from basstler.text_file import TextFile

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A function's definition.
"""

# %% changes of one thing


@dataclass(frozen=True)
class Mutation(ABC):
    """
    One way of changing a part of a function.
    """

    generator: random.Random
    """
    Decides what is not fixed.
    """

    @abstractmethod
    def fits(self, node: ast.AST) -> bool:
        """
        :param node: A part of a function's body.
        :return: Whether it can be changed this way.
        """

    @abstractmethod
    def change(self, node: ast.AST) -> None:
        """
        :param node: A part it fits, changed in place.
        """


class ChangedConstant(Mutation):
    """
    Another number, text or truth value.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Constant) and isinstance(node.value, (int, str))

    def change(self, node: ast.Constant) -> None:
        if isinstance(node.value, bool):
            node.value = not node.value
        else:
            node.value += "x" if isinstance(node.value, str) else 1


class OppositeComparison(Mutation):
    """
    The opposite of the first comparison.
    """

    opposites: ClassVar[dict[type[ast.cmpop], type[ast.cmpop]]] = {
        ast.Eq: ast.NotEq,
        ast.NotEq: ast.Eq,
        ast.Lt: ast.LtE,
        ast.LtE: ast.Lt,
        ast.Gt: ast.GtE,
        ast.GtE: ast.Gt,
        ast.Is: ast.IsNot,
        ast.IsNot: ast.Is,
        ast.In: ast.NotIn,
        ast.NotIn: ast.In,
    }
    """
    What each comparison becomes.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Compare)

    def change(self, node: ast.Compare) -> None:
        node.ops[0] = self.opposites[type(node.ops[0])]()


class SwappedSides(Mutation):
    """
    The two sides of an operator, swapped.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.BinOp)

    def change(self, node: ast.BinOp) -> None:
        node.left, node.right = node.right, node.left


class OtherJoin(Mutation):
    """
    An ``and`` for an ``or``, or the other way round.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.BoolOp)

    def change(self, node: ast.BoolOp) -> None:
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()


class SwappedArguments(Mutation):
    """
    The first two arguments of a call, swapped.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and len(node.args) > 1

    def change(self, node: ast.Call) -> None:
        node.args[:2] = reversed(node.args[:2])


class DroppedKeyword(Mutation):
    """
    A keyword argument, no longer given.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Call) and bool(node.keywords)

    def change(self, node: ast.Call) -> None:
        node.keywords.pop(self.generator.randrange(len(node.keywords)))


class OtherAttribute(Mutation):
    """
    An attribute of another name.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, ast.Attribute)

    def change(self, node: ast.Attribute) -> None:
        node.attr = f"{node.attr}_other"


class DroppedStatement(Mutation):
    """
    A statement of a block, gone.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, (ast.If, ast.For, ast.With)) and len(node.body) > 1

    def change(self, node: ast.If | ast.For | ast.With) -> None:
        node.body.pop(self.generator.randrange(len(node.body)))


class SwappedStatements(Mutation):
    """
    The last two statements of a block, swapped.
    """

    def fits(self, node: ast.AST) -> bool:
        return isinstance(node, (ast.If, ast.For, ast.With)) and len(node.body) > 1

    def change(self, node: ast.If | ast.For | ast.With) -> None:
        node.body[-2:] = reversed(node.body[-2:])


MUTATIONS = (
    ChangedConstant,
    OppositeComparison,
    SwappedSides,
    OtherJoin,
    SwappedArguments,
    DroppedKeyword,
    OtherAttribute,
    DroppedStatement,
    SwappedStatements,
)
"""
Every way.
"""


# %% a changed project


@dataclass(frozen=True)
class FunctionPlace:
    """
    Where a function is.
    """

    file: PurePosixPath
    """
    Its file.
    """

    name: str
    """
    Its path within the file.
    """


@dataclass(frozen=True)
class MutatedProject:
    """
    A clone whose functions are changed at random.
    """

    git: GitCommandRunner
    """
    Runs git in the clone.
    """

    generator: random.Random
    """
    Decides what is changed.
    """

    share: float = 1 / 3
    """
    The share of functions changed.
    """

    changed: dict[FunctionPlace, str] = field(default_factory=dict)
    """
    The way each changed function was changed.
    """

    def mutate(self) -> None:
        """
        Reprint and change every source file, and commit the outcome.
        """
        directory = self.git.working_directory
        for path in sorted(directory.glob(f"packages/*/src/**/*{FileSuffix.PYTHON}")):
            tree = ast.parse(TextFile(path).read())
            for name, function in self.functions(tree.body):
                place = FunctionPlace(
                    PurePosixPath(path.relative_to(directory).as_posix()), name
                )
                if self.generator.random() < self.share:
                    self.change(place, function)
            TextFile(path).write(f"{ast.unparse(tree)}\n")
        self.git.run(
            *("-c", "user.name=Mutant", "-c", "user.email=mutant@example.com"),
            *("commit", "--quiet", "--all", "--message", "Change functions"),
        )

    def functions(
        self, body: list[ast.stmt], prefix: str = ""
    ) -> Iterator[tuple[str, FunctionNode]]:
        """
        :param body: Statements of a file or class.
        :param prefix: What the path of each starts with.
        :return: Every function and method, by its path.
        """
        for node in body:
            if isinstance(node, ast.ClassDef):
                yield from self.functions(node.body, f"{prefix}{node.name}.")
            elif isinstance(node, FunctionNode):
                yield f"{prefix}{node.name}", node

    def change(self, place: FunctionPlace, function: FunctionNode) -> None:
        """
        :param place: Where a function is.
        :param function: The function, changed in one way when one fits.
        """
        before = ast.unparse(function)
        documentation = {
            id(node.value)
            for node in ast.walk(function)
            if isinstance(node, ast.stmt) and ParsedSource.is_documentation(node)
        }
        nodes = [
            node
            for statement in function.body
            for node in ast.walk(statement)
            if id(node) not in documentation
        ]
        fitting = [
            (mutation, found)
            for mutation in (kind(self.generator) for kind in MUTATIONS)
            if (found := [node for node in nodes if mutation.fits(node)])
        ]
        if not fitting:
            return
        mutation, found = self.generator.choice(fitting)
        mutation.change(self.generator.choice(found))
        if ast.unparse(function) != before:
            self.changed[place] = type(mutation).__name__


# %% the command

app = App(help=__doc__)
"""
The measure's commands.
"""


@app.default
def measure_mutants(directory: Path, *seeds: int, commit: str = "origin/main") -> None:
    """
    Print, for each seed, how many changed functions the tool calls the same.

    :param directory: An empty directory for the clones.
    :param seeds: The seed of each run.
    :param commit: The commit to change.
    """
    own = GitCommandRunner(Path.cwd())
    commit = own.run("rev-parse", commit)
    sys.stdout.write(f"commit {commit}\n")
    for seed in seeds:
        clone = directory / f"seed-{seed}"
        own.run("clone", "--quiet", "--shared", "--no-checkout", ".", clone.as_posix())
        git = GitCommandRunner(clone)
        git.run("checkout", "--quiet", "--detach", commit)
        project = MutatedProject(git, random.Random(seed))
        project.mutate()
        shown = {
            FunctionPlace(source.file, source.key.name)
            for file in CommitComparison.between(git, commit, "HEAD").files
            for unit in file.units
            for source in (unit.base, unit.head)
            if source is not None
            and (unit.left.base or unit.left.head)
            and unit.verdict.kind is not ReadingReason.TEXT_CHANGED
        }
        same = [place for place in project.changed if place not in shown]
        kinds = ", ".join(
            f"{kind} {count}"
            for kind, count in sorted(Counter(project.changed.values()).items())
        )
        sys.stdout.write(
            f"seed {seed}: {len(same)} of {len(project.changed)} changed functions "
            f"called the same ({kinds})\n"
        )
        for place in same:
            sys.stdout.write(
                f"    {place.file} {place.name}: {project.changed[place]}\n"
            )


if __name__ == "__main__":
    app()
