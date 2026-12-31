"""
Tests for :mod:`basstler.github.pull_request_state`: reading ``pr_data.json`` and
classifying a pull request's live state.
"""

from __future__ import annotations

import json
from datetime import datetime
from http import HTTPStatus

import pytest

from basstler.git.commit import GitCommit
from basstler.github.constants import MergeableState
from basstler.github.states import CombinedCheckState
from basstler.github.pull_request_description import (
    PullRequestDescription,
    UpstreamPullRequestLink,
)
from basstler.github.pull_request_record import (
    AccountField,
    PullRequestField,
    PullRequestHeadKey,
)
from basstler.github.exceptions import (
    MalformedPullRequestDataError,
    MissingMergeTimestampError,
)
from basstler.github.pull_request_state import (
    LivePullRequests,
    LiveState,
    PullRequestRecord,
)
from basstler.github.repository import Repository
from basstler.github.states import RestPullRequestState
from basstler.github.tooling_labels import GitHubLabel
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.site import SiteSampleText
from basstler_testing.constants.stack import StackLabel
from basstler_testing.github.pull_request_api import api_pull_request, refusal
from basstler_testing.github.pull_request_samples import (
    MERGED_PULL_REQUEST,
    OPEN_PULL_REQUEST,
)

# %% item-status and live-state labels


def test_live_state_display_labels_including_no_pull_request():
    """
    Live state display labels including no pull request.
    """
    assert LiveState.NO_PULL_REQUEST.display_label == "No pull request yet"
    assert LiveState.MERGED.display_label == "Merged"


# %% live-state classification


def test_classified_live_state_is_closed_unmerged_for_a_closed_unlabeled_pull_request():
    """
    Classified live state is closed unmerged for a closed unlabeled pull request.
    """
    repository = Repository(owner="owner", name="repo")
    pull_requests_by_repository = {
        repository: {"1": PullRequestRecord(state=RestPullRequestState.CLOSED)}
    }
    assert (
        LiveState.classify(
            pull_request_number=1,
            repository=repository,
            live_pull_requests=LivePullRequests(
                pull_requests_by_repository=pull_requests_by_repository
            ),
        )
        is LiveState.CLOSED_UNMERGED
    )


def test_classified_live_state_is_repository_unreadable_on_a_repository_not_read():
    """
    Classified live state is repository unreadable on a repository not read.
    """
    repository = Repository(owner="owner", name="repo")
    live_pull_requests = LivePullRequests(
        read_failures={repository: refusal(repository, HTTPStatus.NOT_FOUND)}
    )
    assert (
        LiveState.classify(
            pull_request_number=1,
            repository=repository,
            live_pull_requests=live_pull_requests,
        )
        is LiveState.REPOSITORY_UNREADABLE
    )


# %% PullRequestRecord.was_merged


def test_was_merged_true_when_github_recorded_a_merge():
    """
    Was merged true when github recorded a merge.
    """
    record = PullRequestRecord(
        state=RestPullRequestState.CLOSED, merged_at=datetime(2026, 1, 1)
    )
    assert record.was_merged


def test_was_merged_true_for_an_out_of_band_merge_marked_by_label():
    """
    Was merged true for an out of band merge marked by label.
    """
    # merged_at is never set for a pull request merged by pushing its branch directly
    # and closing by hand - this repo's convention is a "merged" label instead.
    record = PullRequestRecord(
        state=RestPullRequestState.CLOSED, labels=["in-review", "merged"]
    )
    assert record.was_merged


def test_was_merged_false_for_a_plain_closed_pull_request():
    """
    Was merged false for a plain closed pull request.
    """
    record = PullRequestRecord(state=RestPullRequestState.CLOSED, labels=["in-review"])
    assert not record.was_merged


def test_was_merged_false_for_an_open_pull_request():
    """
    Was merged false for an open pull request.
    """
    record = PullRequestRecord(state=RestPullRequestState.OPEN)
    assert not record.was_merged


# %% PullRequestRecord.conflicts_with_base


@pytest.mark.parametrize(
    ("mergeable_state", "labels", "conflicts"),
    [
        (MergeableState.DIRTY, [], True),
        (MergeableState.CLEAN, [StackLabel.NEEDS_RESOLUTION.value], False),
        (MergeableState.UNKNOWN, [StackLabel.NEEDS_RESOLUTION.value], True),
        (None, [StackLabel.NEEDS_RESOLUTION.value], True),
        (None, [], False),
    ],
)
def test_a_conflict_is_githubs_verdict_and_the_label_while_that_is_unread(
    mergeable_state, labels, conflicts
):
    """
    The label decides only while GitHub's verdict is missing or not computed yet.
    """
    record = PullRequestRecord(
        state=RestPullRequestState.OPEN, mergeable_state=mergeable_state, labels=labels
    )
    assert (
        record.conflicts_with_base(
            needs_resolution_label=StackLabel.NEEDS_RESOLUTION.value
        )
        is conflicts
    )


# %% whether a pull request is under review upstream


@pytest.mark.parametrize(
    ("record_fields", "is_under_review"),
    [
        ({}, False),
        ({"upstream_link": "https://example.org/pull/1"}, True),
        ({"is_listed_upstream": True}, True),
        ({"is_listed_upstream": None}, None),
        (
            {
                "is_listed_upstream": None,
                "upstream_link": "https://example.org/pull/1",
            },
            True,
        ),
    ],
)
def test_a_pull_request_is_under_review_upstream_once_linked_or_listed(
    record_fields, is_under_review
):
    """
    Either is enough: a pull request is listed before a maintenance pass links it, and
    linked where the upstream could not be read; without a link that one is unknown.
    """
    record = PullRequestRecord(state=RestPullRequestState.OPEN, **record_fields)

    assert record.is_under_review_upstream is is_under_review


# %% PullRequestRecord.from_mapping - the linked upstream pull request


def test_from_mapping_reads_the_upstream_pull_request_its_description_links():
    """
    From mapping reads the upstream pull request its description links.
    """
    link = UpstreamPullRequestLink(
        repository=Repository(owner="an-upstream-owner", name="a-project"), number=7
    )
    body = PullRequestDescription(text="Prose.").add_upstream_link(link=link)

    record = PullRequestRecord.from_mapping(
        data={
            PullRequestField.STATE.key: RestPullRequestState.OPEN,
            PullRequestField.BODY.key: body,
        }
    )

    assert record.upstream_link == link.url


def test_from_mapping_links_no_upstream_pull_request_without_a_description():
    """
    From mapping links no upstream pull request without a description.
    """
    assert (
        PullRequestRecord.from_mapping(
            data={PullRequestField.STATE.key: RestPullRequestState.OPEN}
        ).upstream_link
        is None
    )


# %% PullRequestRecord.from_mapping - merge signal


def test_from_mapping_rejects_a_closed_entry_without_a_merge_timestamp():
    """
    From mapping rejects a closed entry without a merge timestamp.
    """
    # An omitted key is a gatherer that never asked GitHub for merged_at, not a
    # statement that the pull request went unmerged - accepting it silently
    # reports every merged pull request as closed-unmerged.
    with pytest.raises(MissingMergeTimestampError):
        PullRequestRecord.from_mapping(
            data={"state": "closed", "draft": False, "labels": ["bug"]}
        )


def test_from_mapping_accepts_a_closed_entry_whose_merge_timestamp_is_null():
    """
    From mapping accepts a closed entry whose merge timestamp is null.
    """
    record = PullRequestRecord.from_mapping(
        data={"state": "closed", "draft": False, "merged_at": None, "labels": ["bug"]}
    )
    assert record == PullRequestRecord(
        state=RestPullRequestState.CLOSED, labels=["bug"]
    )


def test_from_mapping_accepts_an_open_entry_without_a_merge_timestamp():
    """
    From mapping accepts an open entry without a merge timestamp.
    """
    record = PullRequestRecord.from_mapping(data={"state": "open", "draft": True})
    assert record == PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)


# %% PullRequestRecord.was_merged by what GitHub's comparison shows


def test_an_open_pull_request_whose_commits_are_in_the_upstream_was_merged():
    """
    An open pull request whose commits are in the upstream was merged.
    """
    record = PullRequestRecord(state=RestPullRequestState.OPEN, landed_upstream=True)

    assert record.was_merged


@pytest.mark.parametrize("landed_upstream", [False, None])
def test_an_open_pull_request_not_shown_to_have_landed_was_not_merged(
    landed_upstream: bool | None,
):
    """
    An open pull request not shown to have landed was not merged.
    """
    record = PullRequestRecord(
        state=RestPullRequestState.OPEN, landed_upstream=landed_upstream
    )

    assert not record.was_merged


# %% PullRequestRecord.identified_labels


def test_identified_labels_recognizes_known_labels():
    """
    Identified labels recognizes known labels.
    """
    record = PullRequestRecord(
        state=RestPullRequestState.OPEN, labels=["in-review", "merged"]
    )
    assert record.identified_labels == {
        GitHubLabel.IN_REVIEW,
        GitHubLabel.MERGED,
    }


def test_identified_labels_silently_excludes_an_unrecognized_label():
    """
    Identified labels silently excludes an unrecognized label.
    """
    record = PullRequestRecord(
        state=RestPullRequestState.OPEN, labels=[StackLabel.SOMEBODY_ELSES]
    )
    assert record.identified_labels == frozenset()


def test_identified_labels_empty_when_no_labels():
    """
    Identified labels empty when no labels.
    """
    record = PullRequestRecord(state=RestPullRequestState.OPEN)
    assert record.identified_labels == frozenset()


# %% pull request data parsing


def test_pull_request_data_parsing_parses_every_repository_and_number():
    """
    Pull request data parsing parses every repository and number.
    """
    pull_requests_by_repository = PullRequestRecord.parse_by_repository(
        raw_pull_request_data={"owner/repo": {"1": {"state": "open", "draft": True}}}
    )
    assert pull_requests_by_repository[Repository(owner="owner", name="repo")][
        "1"
    ] == PullRequestRecord(state=RestPullRequestState.OPEN, draft=True)


def test_pull_request_data_parsing_joins_the_records_of_one_repository_in_two_spellings():
    """
    Pull requests listed under two letter cases of one repository are all kept.
    """
    pull_requests_by_repository = PullRequestRecord.parse_by_repository(
        raw_pull_request_data={
            "owner/repo": {"1": {"state": "open"}},
            "Owner/Repo": {"2": {"state": "open", "draft": True}},
        }
    )
    assert pull_requests_by_repository == {
        Repository(owner="owner", name="repo"): {
            "1": PullRequestRecord(state=RestPullRequestState.OPEN),
            "2": PullRequestRecord(state=RestPullRequestState.OPEN, draft=True),
        }
    }


def test_pull_request_data_parsing_reports_repository_and_number_for_a_missing_state():
    """
    Pull request data parsing reports repository and number for a missing state.
    """
    with pytest.raises(MalformedPullRequestDataError, match="owner/repo#1"):
        PullRequestRecord.parse_by_repository(
            raw_pull_request_data={"owner/repo": {"1": {"draft": True}}}
        )


def test_pull_request_data_parsing_reports_repository_and_number_for_an_invalid_state():
    """
    Pull request data parsing reports repository and number for an invalid state.
    """
    with pytest.raises(MalformedPullRequestDataError, match="owner/repo#7"):
        PullRequestRecord.parse_by_repository(
            raw_pull_request_data={"owner/repo": {"7": {"state": "sideways"}}}
        )


def test_pull_request_data_parsing_reports_repository_and_number_for_a_closed_entry_without_a_merge_timestamp():
    """
    Pull request data parsing reports repository and number for a closed entry without a
    merge timestamp.
    """
    with pytest.raises(MalformedPullRequestDataError, match="owner/repo#103"):
        PullRequestRecord.parse_by_repository(
            raw_pull_request_data={
                "owner/repo": {"103": {"state": "closed", "draft": False}}
            }
        )


def test_pull_request_data_parsing_rejects_data_without_its_repository_level():
    """
    Pull request data parsing rejects data without its repository level.
    """
    with pytest.raises(MalformedPullRequestDataError):
        PullRequestRecord.parse_by_repository(
            raw_pull_request_data=json.loads(
                DatasetLocation.PULL_REQUEST_DATA_KEYED_BY_NUMBER.value.read_text(
                    encoding="utf-8"
                )
            )
        )


def test_pull_request_data_parsing_rejects_an_entry_that_is_not_a_mapping():
    """
    Pull request data parsing rejects an entry that is not a mapping.
    """
    with pytest.raises(MalformedPullRequestDataError, match="owner/repo#1"):
        PullRequestRecord.parse_by_repository(
            raw_pull_request_data={"owner/repo": {"1": "open"}}
        )


# %% reading a pull request from the GitHub API


def test_from_api_reads_label_names():
    """
    From api reads label names.
    """
    labels = [GitHubLabel.BUG.value, GitHubLabel.MERGED.value]
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(
            MERGED_PULL_REQUEST,
            {PullRequestField.LABELS: [{"name": label} for label in labels]},
        )
    )
    assert record.labels == labels


def test_from_api_reads_the_base_and_title():
    """
    From api reads the base and title.
    """
    base, title = "a-parent", "A title"
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(
            OPEN_PULL_REQUEST,
            {PullRequestField.BASE: {"ref": base}, PullRequestField.TITLE: title},
        )
    )
    assert (record.base, record.title) == (base, title)


@pytest.mark.parametrize(
    ("base", "merges_into_default_branch"),
    [
        (
            {
                PullRequestHeadKey.REFERENCE: "main",
                PullRequestHeadKey.HEAD_REPOSITORY: {
                    PullRequestHeadKey.DEFAULT_BRANCH: "main"
                },
            },
            True,
        ),
        (
            {
                PullRequestHeadKey.REFERENCE: "a-parent",
                PullRequestHeadKey.HEAD_REPOSITORY: {
                    PullRequestHeadKey.DEFAULT_BRANCH: "main"
                },
            },
            False,
        ),
        ({PullRequestHeadKey.REFERENCE: "main"}, None),
    ],
)
def test_from_api_reads_whether_the_base_is_the_default_branch(
    base, merges_into_default_branch
):
    """
    A base whose repository is not described leaves it unknown.
    """
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.BASE: base})
    )
    assert record.merges_into_default_branch is merges_into_default_branch


def test_from_api_reads_a_merge():
    """
    From api reads a merge.
    """
    merged_at = "2026-10-01T12:00:00+00:00"
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(
            MERGED_PULL_REQUEST,
            {
                PullRequestField.STATE: RestPullRequestState.CLOSED.value,
                PullRequestField.MERGED_AT: merged_at,
            },
        )
    )
    assert record.was_merged
    assert record.merged_at.isoformat() == merged_at


@pytest.mark.parametrize(
    ("head", "head_repository"),
    [
        (
            {
                PullRequestHeadKey.HEAD_REPOSITORY: {
                    PullRequestHeadKey.FULL_NAME: OPEN_PULL_REQUEST.repository.full_name
                }
            },
            OPEN_PULL_REQUEST.repository,
        ),
        ({PullRequestHeadKey.HEAD_REPOSITORY: None}, None),
        ("a-branch", None),
    ],
    ids=["named", "deleted", "not described"],
)
def test_from_api_reads_the_repository_of_the_head(head, head_repository):
    """
    A deleted repository, or one the record does not describe, is unknown.
    """
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(OPEN_PULL_REQUEST, {PullRequestField.HEAD: head})
    )
    assert record.head_repository == head_repository


def test_from_api_reads_the_head_commit():
    """
    From api reads the head commit.
    """
    commit = SiteSampleText.HEAD_COMMIT.value
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(
            OPEN_PULL_REQUEST,
            {PullRequestField.HEAD: {PullRequestHeadKey.COMMIT: commit}},
        )
    )
    assert record.head_commit == GitCommit(object_hash=commit)


def test_from_api_without_a_head_reads_no_head_commit():
    """
    From api without a head reads no head commit.
    """
    assert (
        PullRequestRecord.from_api(
            api_record=api_pull_request(OPEN_PULL_REQUEST)
        ).head_commit
        is None
    )


def test_from_api_reads_the_assignee_logins():
    """
    From api reads the assignee logins.
    """
    logins = [SiteSampleText.ASSIGNEE.value]
    record = PullRequestRecord.from_api(
        api_record=api_pull_request(
            OPEN_PULL_REQUEST,
            {
                PullRequestField.ASSIGNEES: [
                    {AccountField.LOGIN: login} for login in logins
                ]
            },
        )
    )
    assert record.assignees == logins


@pytest.mark.parametrize(
    ("check_state", "running"),
    [
        (CombinedCheckState.PENDING, True),
        (CombinedCheckState.EXPECTED, True),
        (CombinedCheckState.SUCCESS, False),
        (CombinedCheckState.FAILURE, False),
        (CombinedCheckState.ERROR, False),
        (CombinedCheckState.NOT_REPORTED, False),
    ],
)
def test_checks_are_running_until_every_one_has_reported(check_state, running):
    """
    Only a check still to finish or to report counts as running.
    """
    assert check_state.is_running is running
