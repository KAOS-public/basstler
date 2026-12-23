"""
Tests what is read of the special methods Python runs by itself against what it really
runs.
"""

from __future__ import annotations

import inspect
import runpy
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType, FunctionType

import pytest

from basstler.code_catalogue.effects.certainty import CertaintyLevel
from basstler.code_catalogue.effects.facts import FactsOfCommit

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CodeCatalogueSample

# %% running the sample


@dataclass
class MethodsRun:
    """
    The methods of the sample's classes that run while a function does.
    """

    names: set[str] = field(default_factory=set)
    """
    Their qualified names within the module.
    """

    def note(self, frame: FrameType, event: str, argument: object) -> None:
        """
        Take in one event of the interpreter's profiler.

        :param frame: The code it happened in.
        :param event: What happened.
        :param argument: What the profiler adds.
        """
        owner, _, method = frame.f_code.co_qualname.partition(".")
        is_sample = frame.f_code.co_filename.endswith(".py.txt")
        if event == "call" and is_sample and method.startswith("__"):
            self.names.add(f"{owner}.{method}")

    @classmethod
    def by(cls, function: Callable[[], object]) -> set[str]:
        """
        :param function: A function of the sample.
        :return: The special methods that run while it does.
        """
        run = cls()
        sys.setprofile(run.note)
        function()
        sys.setprofile(None)
        return run.names


# %% fixtures


@pytest.fixture(scope="module")
def implicit_calls(tmp_path_factory: pytest.TempPathFactory) -> FactsOfCommit:
    """
    :return: The facts read from the sample.
    """
    return FactsOfCommit.from_reader(
        SampleCommits.reader_of(
            tmp_path_factory.mktemp("implicit-calls"),
            CodeCatalogueSample.IMPLICIT_CALLS,
        )
    )


@pytest.fixture(scope="module")
def really_run() -> dict[str, set[str]]:
    """
    :return: The special methods that run, by the name of the function running them.
    """
    (sample,) = Path(CodeCatalogueSample.IMPLICIT_CALLS).iterdir()
    return {
        name: MethodsRun.by(value)
        for name, value in runpy.run_path(str(sample)).items()
        if isinstance(value, FunctionType) and not inspect.signature(value).parameters
    }


def calls_read(facts: FactsOfCommit, name: str) -> dict[str, CertaintyLevel]:
    """
    :param facts: The facts read from the sample.
    :param name: One of its functions.
    :return: How certain each call of a special method is, by its name in the module.
    """
    (function,) = facts.named(f"implicit_calls.{name}")
    return {
        call.called.qualified_name.partition(".")[2]: call.evidence.certainty.level
        for call in function.record().calls
        if call.called.file is not None and ".__" in call.called.qualified_name
    }


# %% tests


def test_no_special_method_that_runs_is_left_out(
    implicit_calls: FactsOfCommit, really_run: dict[str, set[str]]
):
    """
    Every method that runs is named.
    """
    missed = {
        name: methods - calls_read(implicit_calls, name).keys()
        for name, methods in really_run.items()
    }
    assert {name: methods for name, methods in missed.items() if methods} == {}


def test_every_special_method_proved_to_run_does(
    implicit_calls: FactsOfCommit, really_run: dict[str, set[str]]
):
    """
    Nothing is stated without an assumption that a run contradicts.
    """
    made_up = {
        name: {
            method
            for method, level in calls_read(implicit_calls, name).items()
            if level is CertaintyLevel.PROVED
        }
        - methods
        for name, methods in really_run.items()
    }
    assert {name: methods for name, methods in made_up.items() if methods} == {}
