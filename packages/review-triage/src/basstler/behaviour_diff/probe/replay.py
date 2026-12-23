"""
Calls one function after another with recorded or made-up arguments, outside any test.

.. note:: Anything a call would change outside the process is refused, so the code compared
    cannot touch the machine.
"""

from __future__ import annotations

import inspect
import itertools
import json
import signal
import sys
import typing
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import FrameType
from typing import Any

from basstler.behaviour_diff.probe.made_up import InputMaker
from basstler.behaviour_diff.probe.rebuild import (
    Attempt,
    NamedThing,
    ValueNotRebuilt,
    rebuild,
)
from basstler.behaviour_diff.probe.recorder import (
    CHANGING_EVENTS,
    OPEN_EVENT,
    RECORDER,
    CallRecorder,
)
from basstler.behaviour_diff.probe.settings import ProbeFile

# %% what a call alone may not do


class CallRefused(BaseException):
    """
    Raised in a call that would change something outside the process.
    """


class CallTooLong(BaseException):
    """
    Raised in a call that does not end in time.
    """


@dataclass(eq=False)
class ReplayGuard:
    """
    Refuses changes outside the process while a call runs.
    """

    recorder: CallRecorder
    """
    The recorder, whose own files are written.
    """

    is_on: bool = False
    """
    Whether a call runs.
    """

    refusal: str = ""
    """
    What the call was refused, empty for nothing.
    """

    def on_audit(self, event: str, arguments: tuple[Any, ...]) -> None:
        """
        Refuse *event* when it changes something.
        """
        if not self.is_on or self.recorder.at_work:
            return
        writes = event == OPEN_EVENT and bool(arguments[2] & 3)
        if writes or event in CHANGING_EVENTS:
            self.refusal = event
            raise CallRefused(event)

    def on_alarm(self, number: int, frame: FrameType | None) -> None:
        """
        Stop a call that takes too long.
        """
        if self.is_on:
            self.refusal = "time"
            raise CallTooLong


# %% the arguments a function takes


@dataclass(frozen=True)
class ArgumentBinding:
    """
    Gives recorded arguments to a function that may have changed its parameters.
    """

    signature: inspect.Signature
    """
    The function's parameters.
    """

    def bind(self, recorded: Mapping[str, Any]) -> tuple[list[Any], dict[str, Any]]:
        """
        :param recorded: The recorded arguments by name, as JSON data.
        :return: The positional arguments, and those by name. Where the names differ but
            not their number, a renamed parameter takes the argument at its place.
        """
        names = self.recorded_names
        arguments = dict(recorded)
        if set(names) != set(arguments) and len(names) == len(arguments):
            arguments = dict(zip(names, arguments.values(), strict=True))
        positional, by_name = [], {}
        for name, node in arguments.items():
            value = rebuild(node)
            if name.startswith("**"):
                by_name.update(value)
            elif name.startswith("*"):
                positional.extend(value)
            elif self.is_by_name(name):
                by_name[name] = value
            else:
                positional.append(value)
        self.signature.bind(*positional, **by_name)
        return positional, by_name

    @property
    def recorded_names(self) -> list[str]:
        """
        The parameters as a recorded call names them: those taking any number come last,
        behind their stars.
        """
        kinds = inspect.Parameter
        marks = {kinds.VAR_POSITIONAL: "*", kinds.VAR_KEYWORD: "**"}
        parameters = sorted(
            self.signature.parameters.values(), key=lambda each: each.kind in marks
        )
        return [f"{marks.get(each.kind, '')}{each.name}" for each in parameters]

    def is_by_name(self, name: str) -> bool:
        """
        :return: Whether the argument has to be given by its name.
        """
        parameters = self.signature.parameters
        takes_any_number = any(
            each.kind is inspect.Parameter.VAR_POSITIONAL
            for each in parameters.values()
        )
        kind = inspect.Parameter.KEYWORD_ONLY
        if name in parameters:
            kind = parameters[name].kind
        return kind is not inspect.Parameter.POSITIONAL_ONLY and not (
            takes_any_number and kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
        )


# %% replaying


@dataclass(frozen=True)
class ReplayedFunction:
    """
    One function to call, and what to call it with.
    """

    key: str
    """
    The name it is reported by.
    """

    name: str
    """
    Its module and qualified name in this process.
    """

    inputs: list[dict[str, Any]]
    """
    The arguments of each call, as JSON data.
    """

    makes_inputs: bool = False
    """
    Whether to make new inputs near these instead of calling the function.
    """

    def replay(self, guard: ReplayGuard, seconds: float = 2.0) -> Iterator[list[Any]]:
        """
        Call the function with every input, which the recorder records.

        :return: The name of each call and why it could not be made alone, empty when it
            could.
        """
        with Attempt() as search:
            function = NamedThing(self.name).function()
            binding = ArgumentBinding(inspect.signature(function))
        for number, arguments in enumerate(self.inputs):
            call = f"{self.key}#{number}"
            if search.error is not None:
                yield [call, f"the function cannot be found: {search.error!r}"]
                continue
            with Attempt() as preparation:
                positional, by_name = binding.bind(arguments)
            if preparation.error is not None:
                yield [call, self.reason_of(preparation.error)]
                continue
            guard.recorder.enter_test(call)
            guard.refusal = ""
            signal.setitimer(signal.ITIMER_REAL, seconds)
            guard.is_on = True
            with Attempt():
                result = function(*positional, **by_name)
                if inspect.isgenerator(result):
                    list(itertools.islice(result, 1000))
            guard.is_on = False
            signal.setitimer(signal.ITIMER_REAL, 0)
            yield [call, f"refused: {guard.refusal}" if guard.refusal else ""]

    @staticmethod
    def reason_of(error: BaseException) -> str:
        """
        :return: Why an input could not be made, in words.
        """
        if isinstance(error, ValueNotRebuilt):
            return f"{error.obstacle.value}: {error.type_name}"
        return f"the input cannot be given: {type(error).__name__}: {error}"

    def made_up_inputs(self) -> list[dict[str, Any]]:
        """
        :return: New inputs near the recorded ones, none when the function is not found.
        """
        hints: dict[str, Any] = {}
        inputs: list[dict[str, Any]] = []
        with Attempt():
            hints = typing.get_type_hints(NamedThing(self.name).function())
        with Attempt():
            inputs = InputMaker(hints).inputs(self.inputs)
        return inputs


def replay_all(directory: Path, functions: Iterable[ReplayedFunction]) -> None:
    """
    Do what a run's replay file asks, and write which calls could not be made.

    :param directory: The run's directory.
    :param functions: The functions and their inputs.
    """
    guard = ReplayGuard(RECORDER)
    if RECORDER.directory is None:
        RECORDER.watch(directory)
    sys.addaudithook(guard.on_audit)
    signal.signal(signal.SIGALRM, guard.on_alarm)
    answers = {
        function.key: function.made_up_inputs()
        if function.makes_inputs
        else list(function.replay(guard))
        for function in functions
    }
    (directory / ProbeFile.MADE_UP).write_text(json.dumps(answers), encoding="utf-8")


if __name__ == "__main__":
    run_directory = Path(sys.argv[1])
    replayed = json.loads(
        (run_directory / ProbeFile.REPLAY).read_text(encoding="utf-8")
    )
    replay_all(run_directory, [ReplayedFunction(**each) for each in replayed])
