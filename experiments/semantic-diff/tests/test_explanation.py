"""
What the program says about each change of the dataset, and that it reproduces it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from change_samples import (
    DATASET,
    ChangeSample,
    ExpectedAction,
    SampleEntry,
    change_samples,
)

from semantic_diff.action import LONGEST_SENTENCE, Recognition
from semantic_diff.explanation import Explanation
from semantic_diff.kinds import kinds_in_order
from semantic_diff.unexplained import Unexplained
from semantic_diff.version_store import VersionStore


@pytest.fixture(params=change_samples(), ids=lambda sample: sample.directory.name)
def change(request: pytest.FixtureRequest) -> ChangeSample:
    """
    :return: Each change of the dataset in turn.
    """
    return request.param


@pytest.fixture
def store(tmp_path: Path) -> VersionStore:
    """
    :return: An empty store.
    """
    return VersionStore.created_in(tmp_path)


# %% what is said


def test_actions(change: ChangeSample) -> None:
    """
    The sentences and what they say about behaviour, in order.
    """
    found = tuple(
        ExpectedAction(step.action.sentence, step.judgement.effect)
        for step in change.explanation.steps
    )
    assert found == change.expected.actions


def test_new_definitions(change: ChangeSample) -> None:
    """
    What is new is listed to be read, never explained.
    """
    reached = change.explanation.replay(change.base)
    rest = Unexplained(Recognition(reached, change.head))
    sentences = tuple(definition.sentence for definition in rest.new_definitions)
    assert sentences == change.expected.new_definitions


def test_possible_matches(change: ChangeSample) -> None:
    """
    A match that is not certain is only listed as possible.
    """
    found = tuple(
        (one.before, one.after) for one in change.explanation.possible_matches
    )
    assert found == change.expected.possible_matches


def test_sentences_are_short(change: ChangeSample) -> None:
    """
    No sentence is longer than a reviewer is asked to read.
    """
    lengths = [len(step.action.sentence) for step in change.explanation.steps]
    assert [length for length in lengths if length > LONGEST_SENTENCE] == []


def test_every_kind_has_a_sample() -> None:
    """
    Each kind of action is found in some change of the dataset.
    """
    shown = {
        type(step.action)
        for sample in change_samples()
        for step in sample.explanation.steps
    }
    assert shown == set(kinds_in_order())


# %% that it is true


def test_recorded_actions_and_rest_give_the_head(
    change: ChangeSample, store: VersionStore
) -> None:
    """
    Replaying the recorded actions and applying the rest gives the head byte for byte.
    """
    recorded = json.loads(json.dumps(change.explanation.record))
    reached = Explanation.from_record(recorded).replay(change.base)
    state = store.tree(
        {path: source.text.encode() for path, source in reached.files.items()}
    )
    head = store.tree(change.files(SampleEntry.AFTER))
    assert store.patched(state, store.patch(state, head)) == head


def test_lines_left(change: ChangeSample, store: VersionStore) -> None:
    """
    Git shows as many lines after the actions as expected.
    """
    reached = change.explanation.replay(change.base)
    state = store.tree(
        {path: source.text.encode() for path, source in reached.files.items()}
    )
    head = store.tree(change.files(SampleEntry.AFTER))
    left = store.diff(state, head).written_lines
    assert len(left) == change.expected.lines_left


def test_same_input_gives_same_output(change: ChangeSample) -> None:
    """
    Two runs find the same actions.
    """
    again = ChangeSample(DATASET / change.directory.name)
    assert again.explanation == change.explanation
