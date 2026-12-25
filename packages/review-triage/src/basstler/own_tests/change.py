"""
Which test functions a change adds or edits, and which functions of the code it changes.

.. note:: Shortened from the experiment ``claims-from-runs`` at ``439f33d5f``.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit_range import FileVersions


class TestDirectory(StrEnum):
    """
    The names of the directories whose files are tests, their data or their helpers.
    """

    __test__ = False

    TESTS = "tests"
    TEST_SUPPORT = "test_support"

    @classmethod
    def around(cls, *, path: PurePosixPath) -> PurePosixPath | None:
        """
        :return: The outermost such directory holding *path*, if any.
        """
        for count, part in enumerate(path.parts[:-1], start=1):
            if part in tuple(cls):
                return PurePosixPath(*path.parts[:count])
        return None


# %% the functions of a file


@dataclass(frozen=True, kw_only=True)
class FunctionSource:
    """
    One function or method of a version of a file.
    """

    path: PurePosixPath
    """
    The file.
    """

    qualified_name: str
    """
    Its name, behind those of the classes around it.
    """

    node: ast.FunctionDef | ast.AsyncFunctionDef
    """
    Its syntax tree.
    """

    @cached_property
    def meaning(self) -> str:
        """
        The function as text without its layout, comments and documentation.
        """
        body = self.node.body[1:] if ast.get_docstring(self.node) else self.node.body
        return "\n".join(
            ast.dump(part)
            for part in (*self.node.decorator_list, self.node.args, *body)
        )

    @property
    def summary(self) -> str:
        """
        The first line of its documentation, empty without one.
        """
        return (ast.get_docstring(self.node) or "").partition("\n\n")[0]

    @property
    def test_identifier(self) -> str:
        """
        How pytest names the function as a test, without the parameters.
        """
        return "::".join((self.path.as_posix(), *self.qualified_name.split(".")))

    @classmethod
    def all_of(
        cls, *, text: str | None, path: PurePosixPath
    ) -> dict[str, FunctionSource]:
        """
        :param text: The file's content, ``None`` when this version lacks the file.
        :return: Its functions outside other functions, by qualified name.
        """
        if text is None:
            return {}
        return {
            function.qualified_name: function
            for function in cls.among(
                statements=ast.parse(text).body, path=path, prefix=""
            )
        }

    @classmethod
    def among(
        cls, *, statements: list[ast.stmt], path: PurePosixPath, prefix: str
    ) -> Iterator[FunctionSource]:
        """
        :param prefix: The names of the classes around *statements*.
        :return: The functions defined there.
        """
        for statement in statements:
            if isinstance(statement, ast.ClassDef):
                yield from cls.among(
                    statements=statement.body,
                    path=path,
                    prefix=f"{prefix}{statement.name}.",
                )
            elif isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
                yield cls(
                    path=path,
                    qualified_name=f"{prefix}{statement.name}",
                    node=statement,
                )


# %% the whole change


@dataclass(frozen=True, kw_only=True)
class OwnTestChange:
    """
    The files a change touches, read as tests and code.
    """

    files: tuple[FileVersions, ...]
    """
    The files with their texts before and after.
    """

    def edited_functions(
        self, *, files: tuple[FileVersions, ...]
    ) -> tuple[FunctionSource, ...]:
        """
        :return: The functions of *files* that are new or mean something else than
            before; one only moved to another file or name is neither.
        """
        before: dict[tuple[PurePosixPath, str], str] = {}
        after: dict[tuple[PurePosixPath, str], FunctionSource] = {}
        for file in files:
            old = FunctionSource.all_of(text=file.base_text, path=file.path)
            new = FunctionSource.all_of(text=file.head_text, path=file.path)
            before |= {(file.path, name): one.meaning for name, one in old.items()}
            after |= {(file.path, name): one for name, one in new.items()}
        gone = {meaning for key, meaning in before.items() if key not in after}
        return tuple(
            function
            for key, function in after.items()
            if before.get(key) != function.meaning
            and (key in before or function.meaning not in gone)
        )

    @cached_property
    def tests(self) -> tuple[FunctionSource, ...]:
        """
        The test functions it adds or edits.
        """
        files = tuple(
            file
            for file in self.files
            if TestDirectory.around(path=file.path)
            and file.path.suffix == ".py"
            and (file.path.stem.startswith("test_") or file.path.stem.endswith("_test"))
        )
        return tuple(
            function
            for function in self.edited_functions(files=files)
            if function.qualified_name.rpartition(".")[2].startswith("test")
        )

    @cached_property
    def functions(self) -> tuple[FunctionSource, ...]:
        """
        The functions of the code it adds or edits.
        """
        return self.edited_functions(
            files=tuple(
                file
                for file in self.files
                if not TestDirectory.around(path=file.path)
                and file.path.suffix == ".py"
            )
        )

    @cached_property
    def added_files(self) -> frozenset[PurePosixPath]:
        """
        The files of the code that only the version after the change has.
        """
        return frozenset(
            file.path
            for file in self.files
            if file.base_text is None
            and file.head_text is not None
            and not TestDirectory.around(path=file.path)
        ) | frozenset(
            file.path
            for file in self.files
            if file.previous_path and not TestDirectory.around(path=file.path)
        )
