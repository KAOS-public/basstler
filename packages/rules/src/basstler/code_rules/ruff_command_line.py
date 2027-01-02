"""
What ruff's linter is run with, and what it prints.
"""

from __future__ import annotations

from enum import StrEnum

from basstler.json_model import ValidatedJSONModel

# %% what ruff is run with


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
    The column, counting from one.
    """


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
