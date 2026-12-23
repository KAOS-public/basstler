"""
Tests for github/pull_request_record.py: reading GitHub's own answer for a pull request.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pytest

from basstler.github.pull_request_record import (
    MissingPullRequestFieldError,
    RestPullRequestDetails,
)
from basstler_testing.constants.paths import DatasetLocation
from basstler.text_file import TextFile

# %% the recorded answer


@pytest.fixture
def answer() -> dict[str, Any]:
    """
    :return: What GitHub answered for a pull request read on its own.
    """
    return json.loads(
        TextFile(path=DatasetLocation.REST_PULL_REQUEST_READ_ALONE).read()
    )


def test_every_field_reads_what_github_answers_under_its_key(answer):
    """
    Each field holds the value GitHub's own answer gives it.
    """
    pull_request = RestPullRequestDetails.from_json(data=answer)

    assert pull_request.number == answer["number"]
    assert pull_request.state == answer["state"]
    assert pull_request.draft == answer["draft"]
    assert pull_request.title == answer["title"]
    assert pull_request.body == answer["body"]
    assert pull_request.merged_at == datetime.fromisoformat(answer["merged_at"])
    assert pull_request.label_names == [label["name"] for label in answer["labels"]]
    assert pull_request.assignees == answer["assignees"]
    assert pull_request.requested_reviewers == answer["requested_reviewers"]
    assert pull_request.mergeable_state == answer["mergeable_state"]
    assert pull_request.additions == answer["additions"]
    assert pull_request.deletions == answer["deletions"]
    assert pull_request.head.branch == answer["head"]["ref"]
    assert pull_request.head.commit == answer["head"]["sha"]
    assert pull_request.head.repository.full_name == answer["head"]["repo"]["full_name"]
    assert pull_request.base.branch == answer["base"]["ref"]
    assert (
        pull_request.base.repository.default_branch
        == answer["base"]["repo"]["default_branch"]
    )


def test_github_answers_every_key_a_field_reads(answer):
    """
    An optional field whose key GitHub does not send would stay empty unnoticed.
    """
    keys = {
        field.alias or name
        for name, field in RestPullRequestDetails.__pydantic_fields__.items()
    }

    assert keys <= answer.keys()


# %% an answer without one of the two ends


@pytest.mark.parametrize("end", ["head", "base"])
def test_an_answer_whose_end_is_null_is_rejected(answer, end):
    """
    An end GitHub answers with null is as missing as one it leaves out.
    """
    answer[end] = None

    with pytest.raises(MissingPullRequestFieldError) as raised:
        RestPullRequestDetails.from_json(data=answer)

    assert raised.value.field_name == end
    assert raised.value.pull_request_number == answer["number"]


@pytest.mark.parametrize("end", ["head", "base"])
def test_an_answer_without_an_end_is_rejected(answer, end):
    """
    An answer that leaves an end out is refused by the end's name.
    """
    del answer[end]

    with pytest.raises(MissingPullRequestFieldError) as raised:
        RestPullRequestDetails.from_json(data=answer)

    assert raised.value.field_name == end
    assert raised.value.pull_request_number == answer["number"]
