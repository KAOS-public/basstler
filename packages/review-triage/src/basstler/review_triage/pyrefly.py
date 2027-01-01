"""
Asking Pyrefly for the class of each expression, through the report it writes for Pysa,
which names the module defining each class.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated

from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.review_triage.exceptions import TypeCheckerFailed
from basstler.review_triage.python_source import ColumnSpan, LineSpan
from basstler.review_triage.type_checker import (
    CheckedSources,
    ClassifiedExpression,
    ExpressionSpan,
    TypeChecker,
)
from basstler.text_file import UTF_8, TextFile

# %% the command


class PyreflyArgument(StrEnum):
    """
    The arguments Pyrefly is run with.
    """

    CHECK = "check"
    """
    Checks files.
    """

    DEFAULT_PRESET = "--preset=default"
    """
    Checks as in a configured project; without a configuration Pyrefly otherwise leaves
    out the types of some files.
    """

    NO_ERRORS = "--output-format=omit-errors"
    """
    Prints none of the type errors found.
    """

    NO_INSTALLED_PACKAGES = "--skip-interpreter-query"
    """
    Resolves no import in the packages installed beside a Python interpreter.
    """

    ONLY_GIVEN_ROOTS = "--disable-search-path-heuristics"
    """
    Resolves imports in no directory it is not given.
    """

    ONE_PLATFORM = "--python-platform=linux"
    """
    Reads code that depends on the platform alike on every platform.
    """

    IMPORT_ROOT = "--search-path"
    """
    Names one directory imports are resolved in.
    """

    REPORT_DIRECTORY = "--report-pysa"
    """
    Names the directory the report is written to.
    """

    JSON_REPORT = "--report-pysa-format=json"
    """
    Writes the report as JSON.
    """


class ReportPath(StrEnum):
    """
    The parts of the report that are read, from its directory.
    """

    MODULES = "pyrefly.pysa.json"
    """
    The file listing every module read.
    """

    EXPRESSION_TYPES = "type_of_expressions"
    """
    The directory holding a file on each module checked.
    """


# %% the report


class ModuleSource(ValidatedJSONModel):
    """
    Where Pyrefly read a module from.
    """

    file: Annotated[Path | None, Field(alias="FileSystem")] = None
    """
    The module's file, ``None`` for a module Pyrefly brings itself, such as those of the
    standard library.
    """


class ReportedModule(ValidatedJSONModel):
    """
    One module Pyrefly read.
    """

    source: Annotated[ModuleSource, Field(alias="source_path")]
    """
    Where it was read from.
    """

    report_name: Annotated[str | None, Field(alias="info_filename")] = None
    """
    The name of the files reporting on it.
    """


class ReportedModules(ValidatedJSONModel):
    """
    The modules Pyrefly read.
    """

    modules: dict[int, ReportedModule]
    """
    Each module by its number.
    """


class TypeModifier(StrEnum):
    """
    How a type is built from a class where that leaves its instances' methods callable.
    """

    OPTIONAL = "Optional"
    """
    An instance of the class or ``None``.
    """


class ReportedClass(ValidatedJSONModel):
    """
    A class a type names.
    """

    module_number: Annotated[int, Field(alias="module_id")]
    """
    The number of the module defining it.
    """

    class_name: str
    """
    Its name.
    """


class ClassUse(ValidatedJSONModel):
    """
    One use of a class in a type.
    """

    used_class: Annotated[ReportedClass, Field(alias="class")]
    """
    The class.
    """

    modifiers: tuple[str, ...] = ()
    """
    What makes the type another than the class itself, such as a coroutine returning it.
    """

    @property
    def is_instance(self) -> bool:
        """
        Whether a value of the type is an instance of the class, ``None`` aside.
        """
        return set(self.modifiers) <= set(TypeModifier)


class ClassUses(ValidatedJSONModel):
    """
    The classes a type names.
    """

    classes: tuple[ClassUse, ...]
    """
    Each use of a class.
    """

    is_exhaustive: bool = False
    """
    Whether a value of the type is always of one of them.
    """


class ReportedType(ValidatedJSONModel):
    """
    The type of some expressions.
    """

    class_uses: Annotated[ClassUses | None, Field(alias="class_names")] = None
    """
    The classes it names, ``None`` for an unknown type.
    """

    @property
    def only_class(self) -> ReportedClass | None:
        """
        The one class every value of the type is an instance of, ``None`` aside, if
        there is exactly one.
        """
        if self.class_uses is None or not self.class_uses.is_exhaustive:
            return None
        if len(self.class_uses.classes) != 1:
            return None
        [use] = self.class_uses.classes
        return use.used_class if use.is_instance else None


class FunctionTypes(ValidatedJSONModel):
    """
    The types of the expressions of one function, or of a module's or class's body.
    """

    types: Annotated[tuple[ReportedType, ...], Field(alias="type_table")]
    """
    The types.
    """

    type_positions: Annotated[dict[str, int], Field(alias="locations")]
    """
    The position in :attr:`types` of each expression's type, by where the expression is,
    as in ``4:1-4:7``: lines and columns from one.
    """

    def classified(self) -> Iterator[tuple[ExpressionSpan, ReportedClass]]:
        """
        :return: Each expression whose type is of one class, with the class.
        """
        for location, position in self.type_positions.items():
            only_class = self.types[position].only_class
            if only_class is not None:
                yield self.span(location=location), only_class

    @staticmethod
    def span(*, location: str) -> ExpressionSpan:
        """
        :param location: Where an expression is, as a key of :attr:`type_positions`.
        :return: The same as :mod:`ast` counts it.
        """
        start, end = location.split("-")
        start_line, start_column = map(int, start.split(":"))
        end_line, end_column = map(int, end.split(":"))
        return ExpressionSpan(
            lines=LineSpan(lower=start_line, upper=end_line),
            columns=ColumnSpan(lower=start_column - 1, upper=end_column - 1),
        )


class ModuleTypes(ValidatedJSONModel):
    """
    The types of the expressions of one module.
    """

    functions: dict[str, FunctionTypes]
    """
    Those of each function and body, by a name Pyrefly gives it.
    """


@dataclass(frozen=True, kw_only=True)
class PyreflyReport:
    """
    What Pyrefly wrote about some sources.
    """

    directory: Path
    """
    The directory it was written to.
    """

    sources: CheckedSources
    """
    The sources.
    """

    def classified_expressions(self) -> Iterator[ClassifiedExpression]:
        """
        :return: Each expression of the checked files that is of one class the sources
            define.
        """
        modules = ReportedModules.from_json(
            data=json.loads(TextFile(path=self.directory / ReportPath.MODULES).read())
        ).modules
        root = self.sources.root.resolve()
        source_files = {
            number: PurePosixPath(
                module.source.file.resolve().relative_to(root).as_posix()
            )
            for number, module in modules.items()
            if module.source.file is not None
        }
        for number, file in source_files.items():
            if file not in self.sources.files:
                continue
            report = (
                self.directory
                / ReportPath.EXPRESSION_TYPES
                / modules[number].report_name
            )
            module_types = ModuleTypes.from_json(
                data=json.loads(TextFile(path=report).read())
            )
            for function_types in module_types.functions.values():
                for span, only_class in function_types.classified():
                    if only_class.module_number in source_files:
                        yield ClassifiedExpression(
                            file=file, span=span, class_name=only_class.class_name
                        )


# %% the checker


@dataclass(frozen=True, kw_only=True)
class Pyrefly(TypeChecker):
    """
    Pyrefly, installed with basstler, whose answers depend on its version and the sources
    alone.
    """

    def classified_expressions(
        self, *, sources: CheckedSources
    ) -> tuple[ClassifiedExpression, ...]:
        with tempfile.TemporaryDirectory() as scratch:
            report = PyreflyReport(directory=Path(scratch, "report"), sources=sources)
            command = self.command(report=report)
            checked = subprocess.run(
                command,
                cwd=scratch,
                capture_output=True,
                encoding=UTF_8,
                errors="replace",
                check=False,
            )
            # Pyrefly exits alike when it finds type errors and when it cannot check.
            if not (report.directory / ReportPath.MODULES).is_file():
                raise TypeCheckerFailed(
                    status=checked.returncode,
                    detail=checked.stdout + checked.stderr,
                    command=command,
                )
            return tuple(report.classified_expressions())

    @staticmethod
    def command(*, report: PyreflyReport) -> tuple[str, ...]:
        """
        :param report: The report to write.
        :return: The command writing it, which imports nothing from the directory it is
            run in.
        """
        sources = report.sources
        return (
            sys.executable,
            "-P",
            "-m",
            "pyrefly",
            PyreflyArgument.CHECK,
            PyreflyArgument.DEFAULT_PRESET,
            PyreflyArgument.NO_ERRORS,
            PyreflyArgument.NO_INSTALLED_PACKAGES,
            PyreflyArgument.ONLY_GIVEN_ROOTS,
            PyreflyArgument.ONE_PLATFORM,
            *(
                f"{PyreflyArgument.IMPORT_ROOT}={(sources.root / root).as_posix()}"
                for root in sources.import_roots
            ),
            f"{PyreflyArgument.REPORT_DIRECTORY}={report.directory.as_posix()}",
            PyreflyArgument.JSON_REPORT,
            *((sources.root / file).as_posix() for file in sources.files),
        )
