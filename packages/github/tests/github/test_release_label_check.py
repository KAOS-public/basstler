"""
Tests for :mod:`basstler.github.release_label_check`: the release a description
declares, compared with the pull request's label.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from basstler.github import release_label_check
from basstler.github.release_label_check import (
    DescribedPullRequest,
    ReleaseDeclaration,
    ReleaseLabelMismatch,
)
from basstler.github.release_version import PullRequestLabel, VersionPart
from basstler.github.repository import Repository
from basstler.github.workflows import ActivityType, TriggerEvent, Workflow
from basstler.text_file import TextFile
from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.github.recorded_client import RecordedGitHubClient

DECLARES_MINOR = "**Release:** minor: a new command."
DECLARES_PATCH = "Release: patch."


def pull_request(*, body: str | None, part: VersionPart) -> dict[str, Any]:
    """
    :param body: Its description.
    :param part: The part its labels ask for.
    :return: A pull request as REST answers it, reduced to what the check reads.
    """
    release_labels = () if part is VersionPart.PATCH else (part.label,)
    return {
        "number": 7,
        "labels": [
            PullRequestLabel(name=name).to_json() for name in ("bug", *release_labels)
        ],
        "body": body,
    }


# %% the release a description declares


@pytest.mark.parametrize(
    ("description", "part"),
    [
        ("**Release:** minor: a new command.", VersionPart.MINOR),
        ("**Release:** label `release:minor`. It adds one.", VersionPart.MINOR),
        ("- **Release: minor (`release:minor`).** Adds.", VersionPart.MINOR),
        ("`release:major`: a flag is removed.", VersionPart.MAJOR),
        ("## Release\r\n\r\nMinor\r\n", VersionPart.MINOR),
        ("Tests pass. A patch release: it is a fix.", VersionPart.PATCH),
        ("```\r\nRelease: minor.\r\n```\r\nRelease: patch.\r\n", VersionPart.PATCH),
        ("```release``` is read.\n\nRelease: minor.", VersionPart.MINOR),
        ("Minor changes to the wording.", None),
        ("This is a minor change.", None),
        ("- patch, minor and major selection from labels", None),
        ("- `release:minor` labels are now read.", None),
        ("No label: a bug fix.", None),
        (None, None),
    ],
)
def test_the_part_a_description_declares(
    description: str | None, part: VersionPart | None
):
    """
    Each description is listed beside the part it declares, if any.
    """
    declaration = DescribedPullRequest.from_json(
        data=pull_request(body=description, part=VersionPart.PATCH)
    ).declaration

    assert (declaration and declaration.version_part) == part


def test_a_declaration_quotes_the_line_it_stands_on():
    """
    The line is quoted whole, without the lines around it.
    """
    described = DescribedPullRequest.from_json(
        data=pull_request(
            body=f"Adds a command.\n\n{DECLARES_MINOR}\n\nMore.", part=VersionPart.MINOR
        )
    )

    assert described.declaration == ReleaseDeclaration(
        version_part=VersionPart.MINOR, line=DECLARES_MINOR
    )


# %% the comparison with the label


@pytest.mark.parametrize(
    ("description_path", "part"),
    [
        (DatasetLocation.MINOR_BESIDE_NO_LABEL_LINES, VersionPart.MINOR),
        (DatasetLocation.PATCH_BESIDE_FENCED_CODE, VersionPart.PATCH),
        (DatasetLocation.PATCH_BESIDE_INDENTED_CODE, VersionPart.PATCH),
        (DatasetLocation.MINOR_LANDING_PARTS, VersionPart.MINOR),
        (DatasetLocation.PATCH_EDITED_TO_MINOR, VersionPart.MINOR),
    ],
    ids=lambda value: value.stem if isinstance(value, Path) else value,
)
def test_a_correct_label_passes_whatever_else_the_description_says(
    description_path: Path, part: VersionPart
):
    """
    Only the label for the highest part declared outside code passes.
    """
    description = TextFile(path=description_path).read()

    passing = [
        labelled
        for labelled in VersionPart
        if DescribedPullRequest.from_json(
            data=pull_request(body=description, part=labelled)
        ).mismatch
        is None
    ]

    assert passing == [part]


def test_a_description_declaring_nothing_passes_with_any_label():
    """
    A description that declares no release is no mismatch.
    """
    described = DescribedPullRequest.from_json(
        data=pull_request(body="Adds a command.", part=VersionPart.MINOR)
    )

    assert described.mismatch is None


@pytest.mark.parametrize(
    ("body", "labelled_part"),
    [
        (DECLARES_MINOR, VersionPart.PATCH),
        (DECLARES_MINOR, VersionPart.MAJOR),
        (DECLARES_PATCH, VersionPart.MINOR),
    ],
    ids=["label missing", "another label", "label not declared"],
)
def test_a_mismatch_names_the_label_and_the_declaration(
    body: str, labelled_part: VersionPart
):
    """
    A mismatch carries the label's part and the declaration, and its text names both.
    """
    described = DescribedPullRequest.from_json(
        data=pull_request(body=body, part=labelled_part)
    )

    mismatch = described.mismatch

    assert mismatch == ReleaseLabelMismatch(
        number=described.number,
        labelled_part=labelled_part,
        declaration=described.declaration,
    )
    assert labelled_part in str(mismatch)
    assert body in str(mismatch)


# %% the command


REPOSITORY = Repository(owner="owner", name="project")


def client_answering(
    *, data: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> RecordedGitHubClient:
    """
    :param data: A pull request as REST answers it.
    :param monkeypatch: What puts the client in place of the live one.
    :return: The client the command reads that pull request from.
    """
    client = RecordedGitHubClient(
        responses={REPOSITORY.pull_request_path(number=data["number"]): data}
    )
    monkeypatch.setattr(release_label_check, "GitHubRestClient", lambda: client)
    return client


def test_the_command_ends_with_the_mismatch_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The command exits with the mismatch's text, and sets no label.
    """
    data = pull_request(body=DECLARES_MINOR, part=VersionPart.PATCH)
    client = client_answering(data=data, monkeypatch=monkeypatch)

    with pytest.raises(SystemExit) as ended:
        release_label_check.check(data["number"], repository=REPOSITORY)

    assert ended.value.code == str(DescribedPullRequest.from_json(data=data).mismatch)
    assert client.writes == []


def test_the_command_succeeds_when_the_label_agrees(monkeypatch: pytest.MonkeyPatch):
    """
    The command returns without a failure.
    """
    data = pull_request(body=DECLARES_MINOR, part=VersionPart.MINOR)
    client_answering(data=data, monkeypatch=monkeypatch)

    assert release_label_check.check(data["number"], repository=REPOSITORY) is None


# %% the workflow


def test_the_workflow_checks_every_description_and_head_commit_without_a_condition():
    """
    A job a condition skips counts as passed, so the check has none.
    """
    workflow = Workflow.at(path=RepositoryLocation.RELEASE_LABEL_WORKFLOW.value)
    (job,) = workflow.jobs

    assert workflow.trigger(
        event=TriggerEvent.PULL_REQUEST_TARGET
    ).activity_types == frozenset(
        {
            ActivityType.OPENED,
            ActivityType.REOPENED,
            ActivityType.EDITED,
            ActivityType.SYNCHRONIZE,
        }
    )
    assert job.condition == ""
