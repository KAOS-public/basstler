"""
What ruff's linter is run with, and what it prints.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import IntEnum, StrEnum

from basstler.json_model import ValidatedJSONModel

# %% what ruff is run with


class FunctionLimit(IntEnum):
    """
    The most a function may hold of what ruff counts.
    """

    INPUTS = 3
    """
    Its parameters, ``self``, ``cls`` and variadic ones aside.
    """

    PATHS = 5
    """
    Its paths, known as its cyclomatic complexity.
    """


class RuffSetting(StrEnum):
    """
    The settings lint rules are run with, each a TOML key-value pair of ruff's
    configuration.
    """

    FUTURE_ANNOTATIONS_REQUIRED = (
        'lint.isort.required-imports = ["from __future__ import annotations"]'
    )
    """
    Every module that holds code postpones its annotations.
    """

    RELATIVE_IMPORTS_BANNED = 'lint.flake8-tidy-imports.ban-relative-imports = "all"'
    """
    Relative imports are banned from the same package too, not only from parents.
    """

    TYPING_BANNED = (
        'lint.flake8-tidy-imports.banned-api."typing".msg = '
        '"import it from `typing_extensions`"'
    )
    """
    ``typing`` is banned in favour of ``typing_extensions``.
    """

    UNITTEST_TEST_CASE_BANNED = (
        'lint.flake8-tidy-imports.banned-api."unittest.TestCase".msg = '
        '"write a plain pytest test"'
    )
    """
    :class:`unittest.TestCase` is banned in favour of plain pytest tests.
    """

    PROTOCOL_BANNED = (
        "lint.flake8-tidy-imports.banned-api = { "
        '"typing.Protocol" = { msg = "declare an explicit superclass or mixin" }, '
        '"typing_extensions.Protocol" = { msg = "declare an explicit superclass or '
        'mixin" } }'
    )
    """
    ``Protocol`` is banned, from ``typing`` and ``typing_extensions`` alike.
    """

    PREVIEW_ENABLED = "lint.preview = true"
    """
    Lint rules still in preview run.
    """

    INPUTS_LIMITED = f"lint.pylint.max-args = {FunctionLimit.INPUTS}"
    """
    A function takes at most :attr:`FunctionLimit.INPUTS` inputs.
    """

    PATHS_LIMITED = f"lint.mccabe.max-complexity = {FunctionLimit.PATHS}"
    """
    A function has at most :attr:`FunctionLimit.PATHS` paths.
    """


class RuffCheckArgument(StrEnum):
    """
    The command line arguments ruff checks a file with.
    """

    CHECK = "check"
    """
    Run ruff's linter.
    """

    ISOLATED = "--isolated"
    """
    Ignore every configuration file, so each repository is checked alike.
    """

    NO_CACHE = "--no-cache"
    """
    Leave no cache directory in the repository.
    """

    EXIT_ZERO = "--exit-zero"
    """
    Exit successfully when ruff finds code breaking a lint rule, so that only a failure
    to run exits with an error.
    """

    OUTPUT_FORMAT = "--output-format"
    """
    Choose how ruff prints what it finds; followed by :attr:`JSON`.
    """

    JSON = "json"
    """
    Print what ruff finds as a JSON list.
    """

    SELECT = "--select"
    """
    Run only the lint rules whose comma-separated codes follow.
    """

    CONFIG = "--config"
    """
    Apply the setting that follows.
    """

    TARGET_VERSION = "--target-version"
    """
    Choose the Python version the code must run on; followed by
    :attr:`OLDEST_SUPPORTED_PYTHON`.
    """

    OLDEST_SUPPORTED_PYTHON = "py310"
    """
    The oldest Python the checked code may support, so that which lint rules apply does
    not depend on ruff's default.
    """

    PATHS_FOLLOW = "--"
    """
    Read every following argument as a path, never as an option.
    """


# %% what ruff finds


class RuffLocation(ValidatedJSONModel):
    """
    A place in a file, as ruff's JSON output gives it.
    """

    row: int
    """
    The line, counting from one.
    """

    column: int
    """
    The column, counting characters from one.
    """

    def syntax_tree_column(self, *, source_lines: Sequence[str]) -> int:
        """
        :param source_lines: The lines of the file.
        :return: The column, counting from one the bytes that :mod:`ast` counts.
        """
        return len(source_lines[self.row - 1][: self.column - 1].encode()) + 1


class RuffDiagnostic(ValidatedJSONModel):
    """
    One finding of ruff's JSON output.
    """

    code: str | None
    """
    The code of the lint rule the code breaks; none for a syntax error.
    """

    message: str
    """
    What is wrong, in ruff's words.
    """

    location: RuffLocation
    """
    Where the offending code starts.
    """

    end_location: RuffLocation
    """
    Where the offending code ends.
    """
