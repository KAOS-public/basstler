"""
Tests for :mod:`basstler.github.release_label_check`: the release a description
declares, compared with the pull request's label.
"""

from __future__ import annotations

from typing import Any

import pytest

from basstler.github import release_label_check
from basstler.github.release_label_check import (
    DescribedPullRequest,
    ReleaseDeclaration,
    ReleaseDescription,
    ReleaseLabelCheck,
    ReleaseLabelExitCode,
    ReleaseLabelMismatch,
)
from basstler.github.release_version import PullRequestLabel, VersionPart
from basstler.github.repository import Repository
from basstler.github.repository_access import PullRequestListState
from basstler.github.workflows import ActivityType, TriggerEvent, Workflow
from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.github.recorded_client import RecordedGitHubClient

REPOSITORY = Repository(owner="owner", name="project")
DECLARES_MINOR = "**Release:** minor: a new command."
DECLARES_PATCH = "No label: a bug fix."

# %% the release a description declares


@pytest.mark.parametrize(
    ("description", "parts"),
    [
        ("**Release:** minor: a new command.", [VersionPart.MINOR]),
        ("**Release:** label `release:minor`. It adds one.", [VersionPart.MINOR]),
        ("- **Release: minor (`release:minor`).** Adds.", [VersionPart.MINOR]),
        ("`release:major`: a flag is removed.", [VersionPart.MAJOR]),
        ("## Release\r\n\r\nMinor\r\n", [VersionPart.MINOR]),
        ("Tests pass. A patch release: it is a fix.", [VersionPart.PATCH]),
        ("- This PR releases as a patch: v0.1.8.", [VersionPart.PATCH]),
        ("No label: a bug fix.", [VersionPart.PATCH]),
        ("`bug` label, no release label: a patch.", [VersionPart.PATCH]),
        ("Unlabelled besides `bug`, so a patch.", [VersionPart.PATCH]),
        ("## Release label\n\nNone (patch): a fix.", [VersionPart.PATCH]),
        ("Release: minor.\n\nNo label: a fix.", [VersionPart.MINOR, VersionPart.PATCH]),
        ("Minor changes to the wording.", []),
        ("This is a minor change.", []),
        ("- patch, minor and major selection from labels", []),
        ("- `release:minor` labels are now read.", []),
        ("No label is shown on the button.", []),
        ("#219 was unlabelled, so the pass merges it.", []),
        ("", []),
    ],
)
def test_the_parts_a_description_declares(description: str, parts: list[VersionPart]):
    """
    Each description is listed beside the parts it declares as its release.
    """
    declarations = ReleaseDescription(text=description).declarations

    assert [declaration.part for declaration in declarations] == parts


def test_a_declaration_quotes_the_line_it_stands_on():
    """
    The line is quoted whole, without the lines around it.
    """
    description = f"Adds a command.\n\n{DECLARES_MINOR}\n\nMore."

    assert ReleaseDescription(text=description).declarations == (
        ReleaseDeclaration(part=VersionPart.MINOR, line=DECLARES_MINOR),
    )


# %% the comparison with the label


def pull_request(
    *, body: str | None, labels: tuple[str, ...] = (), number: int = 7
) -> dict[str, Any]:
    """
    :param body: Its description.
    :param labels: The names of its labels.
    :param number: Its number.
    :return: A merged pull request as REST answers it, reduced to what the check reads.
    """
    return {
        "number": number,
        "labels": [PullRequestLabel(name=name).to_json() for name in labels],
        "body": body,
        "merged_at": "2026-01-01T00:00:00Z",
    }


@pytest.mark.parametrize(
    ("body", "labels"),
    [
        (DECLARES_MINOR, (VersionPart.MINOR.label, "bug")),
        (DECLARES_PATCH, ("bug",)),
        ("Adds a command.", (VersionPart.MINOR.label,)),
        (None, ()),
    ],
    ids=["same part", "patch without a label", "nothing declared", "no description"],
)
def test_no_mismatch_is_reported(body: str | None, labels: tuple[str, ...]):
    """
    A label agreeing with the description passes, and so does any label when the
    description declares nothing.
    """
    described = DescribedPullRequest.from_json(
        data=pull_request(body=body, labels=labels)
    )

    assert described.mismatch is None


@pytest.mark.parametrize(
    ("body", "labels", "labelled_part"),
    [
        (DECLARES_MINOR, (), VersionPart.PATCH),
        (DECLARES_MINOR, (VersionPart.MAJOR.label,), VersionPart.MAJOR),
        (DECLARES_PATCH, (VersionPart.MINOR.label,), VersionPart.MINOR),
        (f"{DECLARES_MINOR}\n{DECLARES_PATCH}", ("bug",), VersionPart.PATCH),
    ],
    ids=["label missing", "another label", "label not declared", "two declared"],
)
def test_a_mismatch_names_the_label_and_what_is_declared(
    body: str, labels: tuple[str, ...], labelled_part: VersionPart
):
    """
    A mismatch carries the label's part and every declaration, and its text names both.
    """
    described = DescribedPullRequest.from_json(
        data=pull_request(body=body, labels=labels)
    )
    declarations = ReleaseDescription(text=body).declarations

    mismatch = described.mismatch

    assert mismatch == ReleaseLabelMismatch(
        number=described.number, labelled_part=labelled_part, declarations=declarations
    )
    assert labelled_part in str(mismatch)
    assert all(declaration.part in str(mismatch) for declaration in declarations)


# %% reading the pull requests


def test_the_merged_pull_requests_are_listed_by_number():
    """
    A pull request closed without merging is left out, and every page is read.
    """
    first = pull_request(body=DECLARES_PATCH, number=1)
    second = pull_request(body=DECLARES_MINOR, number=2)
    unmerged = pull_request(body=DECLARES_MINOR, number=3) | {"merged_at": None}
    listing = PullRequestListState.CLOSED.path_on(repository=REPOSITORY)
    client = RecordedGitHubClient(pages={listing: [[unmerged, second], [first]]})

    merged = ReleaseLabelCheck(
        repository=REPOSITORY, github=client
    ).merged_pull_requests()

    assert merged == tuple(
        DescribedPullRequest.from_json(data=data) for data in (first, second)
    )


@pytest.mark.parametrize(
    ("labels", "exit_code"),
    [
        ((), ReleaseLabelExitCode.MISMATCH),
        ((VersionPart.MINOR.label,), ReleaseLabelExitCode.SUCCESS),
    ],
    ids=["label missing", "labelled"],
)
def test_the_commands_fail_on_a_mismatch_and_write_nothing(
    monkeypatch: pytest.MonkeyPatch,
    labels: tuple[str, ...],
    exit_code: ReleaseLabelExitCode,
):
    """
    Checking one pull request and every merged one end alike, and no label is set.
    """
    data = pull_request(body=DECLARES_MINOR, labels=labels)
    number = data["number"]
    client = RecordedGitHubClient(
        responses={REPOSITORY.pull_request_path(number=number): data},
        pages={PullRequestListState.CLOSED.path_on(repository=REPOSITORY): [[data]]},
    )
    monkeypatch.setattr(release_label_check, "GitHubRestClient", lambda: client)

    assert release_label_check.pull_request(number, repository=REPOSITORY) is exit_code
    assert release_label_check.merged(repository=REPOSITORY) is exit_code
    assert client.writes == []


# %% the workflow


def test_the_workflow_runs_on_every_event_that_changes_the_answer():
    """
    The label, the description and the head commit a check is shown on each change it.
    """
    workflow = Workflow.at(path=RepositoryLocation.RELEASE_LABEL_WORKFLOW.value)

    assert workflow.trigger(
        event=TriggerEvent.PULL_REQUEST_TARGET
    ).activity_types == frozenset(
        {
            ActivityType.OPENED,
            ActivityType.REOPENED,
            ActivityType.EDITED,
            ActivityType.SYNCHRONIZE,
            ActivityType.LABELED,
            ActivityType.UNLABELED,
        }
    )
