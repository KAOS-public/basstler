"""
What is recorded of a call made with arguments given as data.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from basstler.behaviour_diff.probe.recorder import CallRecorder, EffectKind, OutcomeKind
from basstler.behaviour_diff.probe.settings import (
    ProbeFile,
    ProbeSettings,
    RecordingLimits,
)
from basstler.behaviour_diff.probe.snapshot import NodeKey, NodeKind, Snapshotter
from basstler.behaviour_diff.probe.rebuild import RebuildObstacle, rebuild
from basstler.behaviour_diff.runs import Recording
from basstler.text_file import TextFile

from .conftest import Replay


def items_of(node):
    """
    :return: The items of a container written as JSON data.
    """
    return node[NodeKey.ITEMS]


# %% how a call ends


def test_what_a_call_returns_is_recorded_with_its_arguments(replay_sample: Replay):
    """
    A call is recorded with what it was given and what it returned.
    """
    recording, _ = replay_sample("before", "halves", {"number": 9})

    (call,) = recording.calls

    assert (call.arguments, call.ending, call.value) == (
        {"number": 9},
        OutcomeKind.RETURNED,
        9 // 2,
    )


def test_what_a_call_raises_is_recorded(replay_sample: Replay):
    """
    An exception is an outcome like a returned value.
    """
    recording, _ = replay_sample("before", "halves", {"number": 0})

    (call,) = recording.calls

    assert (call.ending, call.value) == (
        OutcomeKind.RAISED,
        Snapshotter().snapshot(ValueError(0)),
    )


def test_what_a_generator_yields_is_recorded(replay_sample: Replay):
    """
    The values a generator yields are recorded in order.
    """
    recording, _ = replay_sample("before", "count_up", {"limit": 3})

    (call,) = recording.calls

    assert call.yielded == list(range(3))


def test_an_argument_a_call_changes_is_recorded_as_it_is_afterwards(
    replay_sample: Replay,
):
    """
    The arguments are kept as they were before the call, and as it left them.
    """
    fruits = Snapshotter().snapshot(["apple"])
    recording, _ = replay_sample(
        "before", "add_fruit", {"fruits": fruits, "fruit": "pear"}
    )

    (call,) = recording.calls

    assert (items_of(call.arguments["fruits"]), items_of(call.changed["fruits"])) == (
        ["apple"],
        ["apple", "pear"],
    )


def test_what_a_call_prints_is_recorded(replay_sample: Replay):
    """
    Printed text is an effect of the call.
    """
    recording, _ = replay_sample("before", "announce", {"name": "Ada"})

    (call,) = recording.calls

    assert call.effects == [[EffectKind.PRINTED, "hello Ada\n"]]


# %% calls that would change the machine


@pytest.mark.parametrize(
    ("function", "argument"), [("write_note", "path"), ("run_program", "word")]
)
def test_a_call_that_would_change_the_machine_is_refused(
    replay_sample: Replay, tmp_path: Path, function: str, argument: str
):
    """
    A replayed call neither writes files nor starts programs.
    """
    target = tmp_path / "note.txt"
    _, answers = replay_sample("before", function, {argument: target.as_posix()})

    ((_, reason),) = answers

    assert (bool(reason), target.exists()) == (True, False)


# %% values as data


class Mapped(dict):
    """
    A class extending a built-in one.
    """


@pytest.mark.parametrize(
    "value",
    [
        [1, "two", None, True, 2.5],
        {"a": (1, 2), 3: frozenset({4})},
        Path("a/b"),
        b"\x00\xff",
        range(3),
    ],
)
def test_a_value_is_made_again_from_its_data(value):
    """
    Every kind of value written can be read back.
    """
    assert rebuild(Snapshotter().snapshot(value)) == value


def test_an_instance_is_made_again_with_its_fields(replay_sample: Replay):
    """
    A method is replayed on an instance equal to the recorded one.
    """
    basket = {
        NodeKey.KIND: NodeKind.OBJECT,
        NodeKey.TYPE: "sample:Basket",
        NodeKey.FIELDS: {
            "colour": {
                NodeKey.KIND: NodeKind.ENUM_MEMBER,
                NodeKey.TYPE: "sample:Colour",
                NodeKey.TEXT: "RED",
                NodeKey.VALUE: "red",
            },
            "fruits": Snapshotter().snapshot(["apple"]),
        },
    }
    recording, _ = replay_sample(
        "before", "Basket.heavier_than", {"self": basket, "limit": 0}
    )

    (call,) = recording.calls

    assert (call.arguments["self"], call.value, call.changed) == (basket, True, {})


def test_an_instance_missing_a_field_without_a_default_is_not_made(
    replay_sample: Replay,
):
    """
    A value that cannot be made truly is not made at all.
    """
    basket = {
        NodeKey.KIND: NodeKind.OBJECT,
        NodeKey.TYPE: "sample:Basket",
        NodeKey.FIELDS: {},
    }
    recording, answers = replay_sample(
        "before", "Basket.heavier_than", {"self": basket, "limit": 0}
    )

    ((_, reason),) = answers

    assert (recording.calls, reason.startswith(RebuildObstacle.MISSING_FIELD)) == (
        (),
        True,
    )


def test_an_object_holding_itself_is_written_once():
    """
    A cycle does not keep the recorder from ending.
    """
    items: list[object] = [1]
    items.append(items)

    first, second = items_of(Snapshotter().snapshot(items))

    assert (first, second[NodeKey.KIND]) == (1, NodeKind.SEEN)


# %% made-up inputs


def test_made_up_inputs_differ_from_the_recorded_one(replay_sample: Replay):
    """
    Made-up inputs are near the recorded one, and none repeats it.
    """
    recorded = {"number": 9}
    _, made_up = replay_sample("before", "halves", recorded, makes_inputs=True)

    assert {each["number"] for each in made_up} == {10, 8, 0, -9}


# %% choosing the tests that run


@dataclass(frozen=True)
class NamedTest:
    """
    A test known by its name alone.
    """

    nodeid: str
    """
    Its name.
    """

    markers: list[str] = field(default_factory=list)
    """
    The markers it was given.
    """

    def add_marker(self, marker: str) -> None:
        """
        Keep a marker, as a test of pytest does.
        """
        self.markers.append(marker)


def test_a_file_that_used_up_its_time_is_left():
    """
    The search leaves out the rest of a slow file, and goes on with the next one.
    """
    limits = RecordingLimits(seconds_for_each_file=15)
    plugin = CallRecorder(
        settings=ProbeSettings("", {}, limits=limits),
        seconds_of_files=Counter({"slow.py": 20}),
    )

    tests = [NamedTest("slow.py::first"), NamedTest("quick.py::first")]
    for test in tests:
        plugin.pytest_runtest_protocol(test)

    assert [test.markers for test in tests] == [["skip"], []]


def test_a_line_cut_off_by_the_end_of_a_process_is_left_out(replay_sample: Replay):
    """
    A process may be ended while it writes, at any character of the line.
    """
    recording, _ = replay_sample("before", "halves", {"number": 4}, {"number": 6})
    (file,) = recording.directories[0].glob(f"*{ProbeFile.CALLS}")
    first, second = TextFile(path=file).read().splitlines()
    cut_off = second[: second.index("}") + 1]
    TextFile(path=file).write(text=f"{first}\n{cut_off}")

    read_again = Recording(directories=recording.directories, places=recording.places)

    assert [call.test for call in read_again.calls] == [recording.calls[0].test]


def test_calls_that_end_in_several_threads_at_once_are_recorded_apart(
    replay_sample: Replay,
):
    """
    Threads that end a call at the same time do not write into each other's lines.
    """
    word = "apple"

    recording, _ = replay_sample(
        "before", "repeated_in_threads", {"word": word}, recorded="repeated"
    )

    assert [call.arguments for call in recording.calls] == [{"word": word}] * 8
