"""
The classes a type checker finds for the expressions of a pull request's changed files.
"""

from __future__ import annotations

import ast
import tempfile
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import cached_property
from pathlib import Path, PurePosixPath

from krrood.patterns.mixin import Mixin

from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.python_source import LineSpan, PythonSource
from basstler.review_triage.type_checker import (
    CheckedSources,
    ExpressionSpan,
    TypeChecker,
)
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class ChangedBaseFile:
    """
    The base version of a Python file a pull request changes.
    """

    path: PurePosixPath
    """
    Its path in the base commit.
    """

    text: str
    """
    Its content.
    """

    @property
    def compared_versions(self) -> frozenset[ComparedVersion]:
        """
        The file as the triage compares it: as it is, and without the documentation
        string at its top; none when it is not valid Python.
        """
        source = PythonSource.from_text(text=self.text)
        if not source.parses:
            return frozenset()
        undocumented = source.without_module_documentation
        if not undocumented.tree.body:
            return frozenset()
        # The two end in the same statement, whatever is left out above it.
        removed_lines = source.tree.body[-1].lineno - undocumented.tree.body[-1].lineno
        return frozenset(
            {
                ComparedVersion(file=self, text=self.text),
                ComparedVersion(
                    file=self, text=undocumented.text, removed_lines=removed_lines
                ),
            }
        )


@dataclass(frozen=True, kw_only=True)
class ComparedVersion:
    """
    A changed file as the triage compares it.
    """

    file: ChangedBaseFile
    """
    The file.
    """

    text: str
    """
    What it is compared as.
    """

    removed_lines: int = 0
    """
    How many lines of the file it leaves out, all of them above its code.
    """

    def span_in_file(self, *, expression: ast.expr) -> ExpressionSpan:
        """
        :param expression: An expression parsed from :attr:`text`.
        :return: Where it is in the file.
        """
        span = ExpressionSpan.from_expression(expression=expression)
        return replace(
            span,
            lines=LineSpan(
                lower=span.lines.lower + self.removed_lines,
                upper=span.lines.upper + self.removed_lines,
            ),
        )


@dataclass(frozen=True, kw_only=True)
class CheckedExpressions:
    """
    The classes of the expressions of a pull request's changed Python files, in their
    base versions; the type checker runs once, when the first is asked for.
    """

    modules: CommitModules
    """
    The modules of the base commit.
    """

    files: tuple[ChangedBaseFile, ...]
    """
    The changed files.
    """

    checker: TypeChecker
    """
    The type checker asked.
    """

    @classmethod
    def from_changes(
        cls, *, changes: PullRequestChanges, checker: TypeChecker
    ) -> CheckedExpressions:
        """
        :param changes: A pull request and the files it changes.
        :param checker: The type checker to ask.
        :return: The expressions of its changed Python files, not checked yet.
        """
        modules = CommitModules(tree=changes.commits.trees.base)
        importable = frozenset(modules.unambiguous_python_files)
        files = (
            ChangedBaseFile(
                path=change.previous_path or change.path, text=change.texts.base
            )
            for change in changes.files
            if change.texts.base is not None
        )
        return cls(
            modules=modules,
            files=tuple(file for file in files if file.path in importable),
            checker=checker,
        )

    @cached_property
    def versions_by_text(self) -> Mapping[str, ComparedVersion]:
        """
        Each version a changed file is compared as by its text, those of a text several
        files are compared as left out.
        """
        versions = [
            version for file in self.files for version in file.compared_versions
        ]
        counts = Counter(version.text for version in versions)
        return {
            version.text: version for version in versions if counts[version.text] == 1
        }

    @cached_property
    def class_names(self) -> Mapping[tuple[PurePosixPath, ExpressionSpan], str]:
        """
        The name of the one class of the base commit each expression is an instance of,
        by its file and its place there.

        :raises TypeCheckerFailed: If the checker cannot check the files.
        """
        if not self.files:
            return {}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_base_commit(root=root)
            classified = self.checker.classified_expressions(
                sources=CheckedSources(
                    root=root,
                    files=tuple(file.path for file in self.files),
                    import_roots=tuple(
                        directory
                        for directory in self.modules.import_roots
                        if (root / directory).is_dir()
                    ),
                )
            )
        return {(found.file, found.span): found.class_name for found in classified}

    def write_base_commit(self, *, root: Path) -> None:
        """
        Write the Python files of the base commit, those left out whose module another
        file is imported as too.

        :param root: An empty directory.
        """
        commit = self.modules.tree.commit
        names = {
            path: f"{commit}:{path}" for path in self.modules.unambiguous_python_files
        }
        texts = self.modules.tree.git.object_texts(names=tuple(names.values()))
        changed = {file.path: file.text for file in self.files}
        for path, name in names.items():
            written = root / path
            written.parent.mkdir(parents=True, exist_ok=True)
            TextFile(path=written).write(text=changed.get(path, texts[name]))

    def class_of(self, *, expression: ast.expr, compared_text: str) -> str | None:
        """
        :param expression: An expression.
        :param compared_text: The text holding it, as the triage compares it.
        :return: The name of the class it is an instance of, ``None`` when that is not
            known.
        """
        version = self.versions_by_text.get(compared_text)
        if version is None:
            return None
        return self.class_names.get(
            (version.file.path, version.span_in_file(expression=expression))
        )


@dataclass(frozen=True, kw_only=True)
class HasCheckedExpressions(Mixin):
    """
    Something that may consult what a type checker finds.
    """

    checked_expressions: CheckedExpressions | None = None
    """
    The classes a type checker finds for the expressions of the changed files, ``None``
    without a type checker.
    """
