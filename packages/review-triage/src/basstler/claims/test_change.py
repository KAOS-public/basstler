"""
Which tests a change adds, edits or removes, and which of them it makes check less.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.claims.source_change import CodeText, Definition, SourceChange

# %% what one test checks


class SkipWord(StrEnum):
    """
    The names pytest gives to not running a test, or to expecting it to fail.
    """

    SKIP = "skip"
    SKIP_IF = "skipif"
    EXPECTED_FAILURE = "xfail"


class CheckWord(StrEnum):
    """
    The starts and names of calls that check something.
    """

    RAISES = "raises"
    ASSERTION = "assert"
    FAIL = "fail"


@dataclass(frozen=True, kw_only=True)
class TestChecks:
    """
    What one test function checks, read from its source.
    """

    __test__ = False

    test: Definition
    """
    The test function.
    """

    @staticmethod
    def called_name(*, call: ast.Call) -> str:
        """
        :return: The last part of the name *call* calls, empty for anything else.
        """
        if isinstance(call.func, ast.Attribute):
            return call.func.attr
        return call.func.id if isinstance(call.func, ast.Name) else ""

    @cached_property
    def checks(self) -> Counter[str]:
        """
        Each assertion, expected exception and call of an asserting helper, as code.
        """
        found: Counter[str] = Counter()
        for node in ast.walk(self.test.node):
            if isinstance(node, ast.Assert):
                conditions = (
                    node.test.values
                    if isinstance(node.test, ast.BoolOp)
                    and isinstance(node.test.op, ast.And)
                    else [node.test]
                )
                found.update(ast.unparse(condition) for condition in conditions)
            elif isinstance(node, ast.Call):
                name = self.called_name(call=node)
                if name == CheckWord.RAISES or name.startswith(CheckWord.ASSERTION):
                    found[ast.unparse(node)] += 1
        return found

    @cached_property
    def skips(self) -> tuple[str, ...]:
        """
        Each mark or call that skips the test or expects it to fail, as code.
        """
        return tuple(
            ast.unparse(node)
            for node in ast.walk(self.test.node)
            if isinstance(node, ast.Attribute) and node.attr in tuple(SkipWord)
        )


# %% one test's change


@dataclass(frozen=True, kw_only=True)
class TestFunctionChange:
    """
    One test function that a change adds, edits or removes.
    """

    __test__ = False

    path: PurePosixPath
    """
    The head's path of its file, or the base's when the change removes it.
    """

    name: str
    """
    Its qualified name.
    """

    base: Definition | None
    """
    Its version in the base, ``None`` when it is new.
    """

    head: Definition | None
    """
    Its version in the head, ``None`` when it is removed.
    """

    @property
    def identifier(self) -> str:
        """
        How pytest names it, without its parameters.
        """
        return "::".join((self.path.as_posix(), *self.name.split(".")))

    @property
    def lost_checks(self) -> tuple[str, ...]:
        """
        The checks the base's version makes and the head's does not, when it makes fewer.
        """
        if self.base is None or self.head is None:
            return ()
        before = TestChecks(test=self.base).checks
        after = TestChecks(test=self.head).checks
        if after.total() >= before.total():
            return ()
        return tuple((before - after).elements())

    @property
    def gained_skips(self) -> tuple[str, ...]:
        """
        The skips the head's version has beyond the base's.
        """
        if self.base is None or self.head is None:
            return ()
        before = Counter(TestChecks(test=self.base).skips)
        after = Counter(TestChecks(test=self.head).skips)
        return tuple((after - before).elements())


# %% every test's change


@dataclass(frozen=True, kw_only=True)
class TestChange:
    """
    The test functions a change touches.
    """

    __test__ = False

    change: SourceChange
    """
    The change's files.
    """

    @staticmethod
    def tests_of(*, text: str | None) -> dict[str, Definition]:
        """
        :return: The test functions of a file with this *text*, by qualified name.
        """
        if text is None:
            return {}
        return {
            name: definition
            for name, definition in CodeText(text=text).functions.items()
            if name.rpartition(".")[2].startswith("test")
        }

    @cached_property
    def functions(self) -> tuple[TestFunctionChange, ...]:
        """
        Each test function added, edited or removed.

        .. note:: One moved to another file or renamed without another edit is none.
        """
        found = []
        for version in self.change.test_files:
            before = self.tests_of(text=version.base_text)
            after = self.tests_of(text=version.head_text)
            for name in {**before, **after}:
                base, head = before.get(name), after.get(name)
                if base and head and base.meaning == head.meaning:
                    continue
                found.append(
                    TestFunctionChange(
                        path=version.path, name=name, base=base, head=head
                    )
                )
        added = {one.head.meaning for one in found if one.head and not one.base}
        removed = {one.base.meaning for one in found if one.base and not one.head}
        moved = added & removed
        return tuple(
            one
            for one in found
            if (one.base and one.head)
            or (one.head or one.base).meaning not in moved
        )

    @property
    def added_or_edited(self) -> tuple[TestFunctionChange, ...]:
        """
        Those the head has.
        """
        return tuple(one for one in self.functions if one.head)

    @property
    def removed(self) -> tuple[TestFunctionChange, ...]:
        """
        Those the head no longer has.
        """
        return tuple(one for one in self.functions if one.head is None)
