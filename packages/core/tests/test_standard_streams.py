"""
Tests for standard_streams.py: the package's logging, which is also what its commands
print through.
"""

from __future__ import annotations

import ast
import io
import logging
import sys
from enum import StrEnum
from pathlib import Path

import basstler
import basstler.standard_streams
from basstler.python_source_file import PythonSourceFile
from basstler.standard_streams import StandardStreamHandler

MODULE_NAME = basstler.standard_streams.__name__
"""
A module inside the package, whose logger the package's handler writes for.
"""

NOTHING_WRITTEN = ""
"""
What a standard stream holds when no record was written to it.
"""


class LoggedMessage(StrEnum):
    """
    Messages the tests log, one per standard stream they should reach.
    """

    OUTPUT = "some output"
    """
    A command's output, logged at information level.
    """

    FAILURE = "some failure"
    """
    A command's failure, logged as an error.
    """

    @property
    def written_line(self) -> str:
        """
        The message as it appears on its stream: bare, ending in a line break.
        """
        return f"{self}\n"


# %% where a record goes


def test_an_information_record_is_printed_bare_on_standard_output(capsys):
    """
    A command's output is read by its caller, so it carries no level or logger prefix.
    """
    StandardStreamHandler.logger_for(module_name=MODULE_NAME).info(LoggedMessage.OUTPUT)
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (
        LoggedMessage.OUTPUT.written_line,
        NOTHING_WRITTEN,
    )


def test_an_error_record_is_printed_bare_on_standard_error(capsys):
    """
    An error record is printed bare on standard error.
    """
    StandardStreamHandler.logger_for(module_name=MODULE_NAME).error(
        LoggedMessage.FAILURE
    )
    captured = capsys.readouterr()
    assert (captured.out, captured.err) == (
        NOTHING_WRITTEN,
        LoggedMessage.FAILURE.written_line,
    )


class FlushRecordingStream(io.StringIO):
    """
    A stream that holds what was written to it before its last flush.
    """

    def __init__(self) -> None:
        """
        Start empty, with nothing flushed.
        """
        super().__init__()
        self.flushed = ""

    def flush(self) -> None:
        """
        Record everything written so far as flushed.
        """
        super().flush()
        self.flushed = self.getvalue()


def test_a_record_is_flushed_as_soon_as_it_is_written(monkeypatch):
    """
    A long-running command's output reaches a file or pipe while it runs, not only when
    it exits.
    """
    stream = FlushRecordingStream()
    monkeypatch.setattr(sys, "stdout", stream)

    StandardStreamHandler.logger_for(module_name=MODULE_NAME).info(LoggedMessage.OUTPUT)

    assert stream.flushed == LoggedMessage.OUTPUT.written_line


# %% configuring the package logger once


def test_asking_for_loggers_twice_attaches_one_handler():
    """
    Every module asks for its logger, so a second request must not print every record a
    second time.
    """
    StandardStreamHandler.logger_for(module_name=MODULE_NAME)
    StandardStreamHandler.logger_for(module_name=MODULE_NAME)
    package_handlers = logging.getLogger(basstler.__name__).handlers
    assert (
        len(
            [
                handler
                for handler in package_handlers
                if isinstance(handler, StandardStreamHandler)
            ]
        )
        == 1
    )


# %% what it may import


def test_the_module_imports_only_the_standard_library():
    """
    The dependency check logs through this module before anything is installed, so the
    module imports nothing beyond the standard library.
    """
    tree = PythonSourceFile(path=Path(basstler.standard_streams.__file__)).syntax_tree()
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert {
        name
        for name in imported
        if name.partition(".")[0] not in sys.stdlib_module_names
    } == set()
