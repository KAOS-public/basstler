"""
A pytest plugin that writes down in which order functions are first called, by their
nearest caller, to check the drawn steps. It shares no code with the tool it checks.

In a copy of the repository at the commit, with this file's directory on PYTHONPATH::

    TRACED_ROOT=$PWD TRACED_CALLS=calls.json PYTHONHASHSEED=0 \\
        python -m pytest -p second_tracer <test>
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import FrameType

SOURCES = f"{os.environ['TRACED_ROOT']}/packages/"
"""
Where the repository's packages are.
"""

GETTER = "classproperty.__get__"
"""
The getter whose callers are told apart by who reads it.
"""

FIRST_CALLS: dict[tuple[str, str], None] = {}
"""
Each caller with each function it calls, in the order of the first calls.
"""


def described(frame: FrameType | None) -> str:
    """
    :return: The function a frame runs, ``<module>`` for code run by an import and
        ``test`` when no frame is left.
    """
    if frame is None:
        return "test"
    name = frame.f_code.co_qualname
    if name == "<module>":
        return name
    return f"{frame.f_code.co_filename.removeprefix(SOURCES)}::{name}"


def nearest_caller(frame: FrameType) -> FrameType | None:
    """
    :return: The nearest frame above that runs a function or module of the packages.
    """
    caller = frame.f_back
    while caller is not None and not is_drawn(caller):
        caller = caller.f_back
    return caller


def is_drawn(frame: FrameType) -> bool:
    """
    :return: Whether the frame runs a named function or a module of the packages.
    """
    code = frame.f_code
    return (
        code.co_filename.startswith(SOURCES)
        and "/src/" in code.co_filename
        and (code.co_name == "<module>" or not code.co_name.startswith("<"))
    )


def note_call(frame: FrameType, event: str, argument: object) -> None:
    """
    Note a call the first time its caller makes it.
    """
    if event != "call" or not is_drawn(frame) or frame.f_code.co_name == "<module>":
        return
    caller = nearest_caller(frame)
    name = described(caller)
    if name.endswith(GETTER):
        name = f"{GETTER} read by {described(nearest_caller(caller))}"
    FIRST_CALLS.setdefault((name, described(frame)))


def pytest_runtest_call() -> None:
    """
    Start noting with the test itself.
    """
    sys.setprofile(note_call)


def pytest_runtest_teardown() -> None:
    """
    Write what was noted.
    """
    sys.setprofile(None)
    Path(os.environ["TRACED_CALLS"]).write_text(
        json.dumps(list(FIRST_CALLS), indent=0), encoding="utf-8"
    )
