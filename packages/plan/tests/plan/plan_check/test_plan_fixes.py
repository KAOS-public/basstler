"""
The corrections of plans and tracking issues that are made without a question.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import PurePosixPath
from typing import Any

import pytest

from basstler.github.issue import (
    IssueClosing,
    IssueEventKind,
    IssueReopening,
    IssueState,
    IssueStateChange,
)
from basstler.locations import ProjectLocation
from basstler.personal_notes.branch import NotesBranchWriter, NotesFileChanges
from basstler.plan.model import ItemStatus, PlanDocument, PlanManifest
from basstler.plan.plan_check import command
from basstler.plan.plan_check.command import fix_plans
from basstler.plan.plan_check.exceptions import PlanCheckExitCode
from basstler.plan.plan_check.finding import Certainty, FaultKind, NotCheckedReason
from basstler.plan.plan_check.plan_fixing import PlanFixing
from basstler.plan.save_subject import PlanSaveSubject
from basstler.shell_configuration import FetchedBranchReference

from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from .conftest import (
    DATASET,
    REPOSITORY,
    Bakery,
    plan_files,
    tracking_issue,
)

# %% the plans to correct

LANDING_BY_ENTRY = {
    "#7": True,
    "#8": False,
    "#9": False,
    "#10": False,
    "#1": False,
    "#404": False,
    "stand/sold": True,
    "stand/parked": False,
    "stand/open": False,
    "stand/*": False,
    "stand/unheard-of": False,
    "stand/left-done": True,
    "stand/left-merged": True,
    "stand/left-done-merged": True,
    "stand/left-merged-elsewhere": False,
    "stand/left-unfinished": False,
    "bakery/left-done": False,
    "cook/courier:routes/bicycle": False,
}
"""
Whether what each entry names has landed.
"""


@pytest.fixture
def stand(bakery: Bakery) -> Bakery:
    """
    :return: The project with a plan ``stand``, five of whose items left it.
    """
    listed = [
        {"id": "sold", "status": ItemStatus.DONE.value},
        {"id": "parked", "status": ItemStatus.DEFERRED.value},
        {"id": "open"},
    ]
    left = [
        {"id": "left-done", "status": ItemStatus.DONE.value},
        {"id": "left-merged", "pull_request_number": 7},
        {
            "id": "left-done-merged",
            "status": ItemStatus.DONE.value,
            "pull_request_number": 7,
        },
        {"id": "left-merged-elsewhere", "pull_request_number": 10},
        {"id": "left-unfinished"},
    ]
    bakery.write_plan(identifier="stand", items=[*listed, *left])
    bakery.write_plan(identifier="stand", items=listed)
    return bakery


def fixing(
    *,
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    client: RecordedGitHubClient | None = None,
) -> PlanFixing:
    """
    :param bakery: The project.
    :param pull_requests: What GitHub says of pull requests and open issues.
    :param client: What it says of an issue's past, nothing by default.
    :return: The corrections of the latest notes.
    """
    return PlanFixing(
        check=bakery.check(pull_requests=pull_requests),
        client=client or RecordedGitHubClient(),
    )


def write_corrections(
    *, bakery: Bakery, pull_requests: RecordedPullRequestSource
) -> None:
    """
    Correct the published plans.

    :param bakery: The project.
    :param pull_requests: What GitHub says.
    """
    fixing(bakery=bakery, pull_requests=pull_requests).write(
        writer=NotesBranchWriter(branch=bakery.notes_branch, push_attempts=1)
    )


def published_plan(*, bakery: Bakery, identifier: str = "counter") -> PlanManifest:
    """
    :param bakery: The project.
    :param identifier: A plan's id.
    :return: The plan as published.
    """
    bakery.notes_branch.fetch()
    path = PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier=identifier)
    text = bakery.repository.git.run(
        "show", f"{FetchedBranchReference.PERSONAL_NOTES}:{path}"
    )
    return PlanManifest.from_yaml(text=text)


def corrected_items(
    *, bakery: Bakery, pull_requests: RecordedPullRequestSource
) -> list[str]:
    """
    :param bakery: The project.
    :param pull_requests: What GitHub says.
    :return: The id of each item of the plan ``counter`` with a correction.
    """
    plans = fixing(bakery=bakery, pull_requests=pull_requests).corrected_plans
    return [
        fix.item.item_identifier
        for plan in plans
        if plan.plan_identifier == "counter"
        for fix in plan.fixes
    ]


# %% waits that ended


def test_an_item_stops_waiting_for_what_landed_and_for_nothing_else(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Merged into another branch, closed, deferred, gone, another plan's or not known:
    none of these is landed work.
    """
    stand.write_plan(
        identifier="counter", items=[{"waits_for": list(LANDING_BY_ENTRY)}]
    )

    write_corrections(bakery=stand, pull_requests=pull_requests)

    (item,) = published_plan(bakery=stand).items
    assert item.awaited_work == [
        entry for entry, landed in LANDING_BY_ENTRY.items() if not landed
    ]


def test_a_wait_in_vain_is_asked_about(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    What was given up, or is gone, will never end the wait.
    """
    stand.write_plan(
        identifier="counter",
        items=[{"waits_for": [entry]} for entry in LANDING_BY_ENTRY],
    )
    not_known = {"#404", "cook/courier:routes/bicycle"}
    still_to_come = {"#8", "#1", "stand/open", "stand/*"}

    certainties = stand.certainty_by_counter_item(
        texts=tuple(LANDING_BY_ENTRY),
        pull_requests=pull_requests,
        kind=FaultKind.HELD_BY_ENDED_WORK,
    )

    assert certainties == {
        entry: None if entry in not_known | still_to_come else Certainty.CERTAIN
        for entry in LANDING_BY_ENTRY
    }


@pytest.mark.parametrize("entry", ["#7", "stand/left-merged", "stand/left-done-merged"])
@pytest.mark.parametrize("names_commit", [True, False])
def test_an_item_waits_on_for_work_that_was_reverted(
    stand: Bakery,
    pull_requests: RecordedPullRequestSource,
    entry: str,
    *,
    names_commit: bool,
):
    """
    Git's message names the commit, GitHub's only the pull request.
    """
    merge = stand.repository.git.commit_at(reference="HEAD~1")
    stand.start_day()
    stand.repository.run_git("revert", "-m", "1", "--no-edit", merge)
    if not names_commit:
        stand.repository.run_git(
            "commit",
            "--amend",
            "--quiet",
            "-m",
            f"Knead by hand\n\nReverts {REPOSITORY}#7",
        )
    stand.write_plan(identifier="counter", items=[{"waits_for": [entry]}])

    assert corrected_items(bakery=stand, pull_requests=pull_requests) == []


def test_a_revert_of_another_number_ends_the_wait(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Neither #71 nor another repository's #7 is this one's.
    """
    for reverted in (f"{REPOSITORY}#71", "cook/courier#7"):
        stand.start_day()
        stand.repository.run_git(
            "commit", "--allow-empty", "--quiet", "-m", f"Undo\n\nReverts {reverted}"
        )
    stand.write_plan(identifier="counter", items=[{"waits_for": ["#7"]}])

    assert corrected_items(bakery=stand, pull_requests=pull_requests) == ["item-0"]


def test_a_number_of_another_repository_is_not_checked(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Its #7 is another pull request.
    """
    stand.write_plan(
        identifier="counter",
        items=[{"waits_for": ["#7"], "repository": "cook/courier"}],
    )
    stand.write_plan(
        identifier="terrace",
        items=[{"waits_for": ["cook/courier:routes/bicycle"]}],
    )

    outcomes = fixing(bakery=stand, pull_requests=pull_requests).outcomes

    assert [(outcome.subject, outcome.reason) for outcome in outcomes] == [
        ("#7 of counter/item-0", NotCheckedReason.OTHER_REPOSITORY),
        ("cook/courier:routes/bicycle of terrace/item-0", NotCheckedReason.OTHER_NOTES),
    ]


# %% items folded into others


def test_a_folded_item_leaves_with_the_one_that_took_its_work(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    While that one is open, or left without landing, the folded one stays.
    """
    landing = {
        entry: landed for entry, landed in LANDING_BY_ENTRY.items() if "/" in entry
    }
    del landing["stand/*"]
    stand.write_plan(
        identifier="counter",
        items=[
            {"status": ItemStatus.DEFERRED.value, "folded_into": entry}
            for entry in landing
        ],
    )

    write_corrections(bakery=stand, pull_requests=pull_requests)

    assert [item.successor for item in published_plan(bakery=stand).items] == [
        entry for entry, landed in landing.items() if not landed
    ]


def test_what_depended_on_a_folded_item_is_released(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The item leaves as finished work does, and so does its branch.
    """
    stand.write_plan(
        identifier="counter",
        items=[
            {
                "status": ItemStatus.DEFERRED.value,
                "folded_into": "stand/sold",
                "branch": "old",
            },
            {"depends_on": ["item-0", "stand/open"], "branch": "new"},
        ],
    )

    write_corrections(bakery=stand, pull_requests=pull_requests)

    (item,) = published_plan(bakery=stand).items
    assert item.dependencies == ["stand/open"]
    index = stand.repository.published_file(
        path=PurePosixPath(ProjectLocation.PLAN_BRANCH_INDEX)
    )
    assert [line for line in index.splitlines() if line.endswith("\tcounter")] == [
        "new\tcounter"
    ]


def test_an_item_folded_into_open_work_is_no_fault(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Its field says where its work goes on.
    """
    stand.write_plan(
        identifier="counter",
        items=[
            {
                "status": ItemStatus.DEFERRED.value,
                "folded_into": "stand/open",
                "notes": "Dropped here.",
            }
        ],
    )

    findings = stand.report(pull_requests=pull_requests).findings

    assert "counter/item-0" not in {finding.part for finding in findings}


# %% how they are written


def test_a_correction_leaves_every_other_character_alone(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Comments, quotes, order and fields basstler does not know are the person's.
    """
    stand.write_notes(files=plan_files(directory=DATASET / "fields-before"))
    corrected = plan_files(directory=DATASET / "fields-after")

    write_corrections(bakery=stand, pull_requests=pull_requests)

    assert {
        path: stand.repository.published_file(path=PurePosixPath(path))
        for path in corrected
    } == corrected


def test_each_plan_is_one_commit_that_says_why(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    Its message holds a line for each correction, and reverting it brings them back.
    """
    for identifier in ("counter", "terrace"):
        stand.write_plan(
            identifier=identifier, items=[{"waits_for": ["#7", "stand/sold"]}]
        )
    stand.notes_branch.fetch()
    before = stand.check(pull_requests=pull_requests).plans.commit.object_hash

    write_corrections(bakery=stand, pull_requests=pull_requests)

    after = stand.check(pull_requests=pull_requests).plans.commit.object_hash
    messages = stand.repository.git.run(
        "log", "--reverse", "--format=%B%x00", f"{before}..{after}"
    )
    address = REPOSITORY.pull_request_url(number=7)
    assert [message.strip() for message in messages.split("\0")[:-1]] == [
        f"Correct plan {identifier}\n\n"
        f"- {identifier}/item-0 no longer waits for #7, merged on 2030-06-30 "
        f"({address})\n"
        f"- {identifier}/item-0 no longer waits for stand/sold, which is done"
        for identifier in ("counter", "terrace")
    ]


def test_a_preview_is_what_is_written_and_nothing_is_left_after(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    A dry run changes nothing, and a second run finds nothing to do.
    """
    stand.write_notes(files=plan_files(directory=DATASET / "fields-before"))
    corrections = fixing(bakery=stand, pull_requests=pull_requests)
    before = corrections.check.plans.commit.object_hash

    message, difference = corrections.preview

    assert (
        fixing(bakery=stand, pull_requests=pull_requests).check.plans.commit.object_hash
        == before
    )
    write_corrections(bakery=stand, pull_requests=pull_requests)
    again = fixing(bakery=stand, pull_requests=pull_requests)
    after = again.check.plans.commit.object_hash
    git = stand.repository.git
    assert git.run("log", "-1", "--format=%B", after) == message
    assert git.run("diff", "--no-color", before, after) == difference
    assert again.corrected_plans == ()


def test_a_save_made_meanwhile_is_kept(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The correction is made to the plan as it is then, where it still applies.
    """
    for identifier in ("counter", "terrace", "cellar"):
        stand.write_plan(identifier=identifier, items=[{"waits_for": ["#7"]}])
    corrections = fixing(bakery=stand, pull_requests=pull_requests)
    assert len(corrections.corrected_plans) == 3
    stand.write_plan(
        identifier="counter", items=[{"waits_for": ["#8", "#7"], "notes": "Bake."}]
    )
    stand.write_plan(identifier="terrace", items=[{"id": "other"}])
    remove_plan(bakery=stand, identifier="cellar", subject="Drop the cellar")

    corrections.write(
        writer=NotesBranchWriter(branch=stand.notes_branch, push_attempts=1)
    )

    (item,) = published_plan(bakery=stand).items
    assert (item.awaited_work, item.notes) == (["#8"], "Bake.")
    (other,) = published_plan(bakery=stand, identifier="terrace").items
    assert other.identifier == "other"
    cellar = PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier="cellar")
    assert stand.repository.published_file(path=cellar) is None


# %% what could not be read


def test_nothing_is_corrected_where_a_read_failed(
    stand: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    An open pull request may be one of those not read.
    """
    stand.write_plan(identifier="counter", items=[{"waits_for": ["#7", "stand/sold"]}])
    no_issues = replace(pull_requests, issues={})
    refused = replace(pull_requests, records={}, issues={})

    for source in (no_issues, refused):
        corrections = fixing(bakery=stand, pull_requests=source)
        assert corrections.failed_reads
        assert corrections.outcomes == corrections.failed_reads
        assert tuple(corrections.preview) == ()


# %% tracking issues


def remove_plan(*, bakery: Bakery, identifier: str, subject: str) -> None:
    """
    :param bakery: The project.
    :param identifier: The plan to take off the notes branch.
    :param subject: The commit's message.
    """
    bakery.start_day()
    directory = PurePosixPath(ProjectLocation.PLANS / identifier)
    NotesBranchWriter(branch=bakery.notes_branch, push_attempts=1).write(
        edit=NotesFileChanges(changes={directory: None}), message=subject
    )


def client_with_events(
    *, events: list[Mapping[str, Any]], number: int = 2
) -> RecordedGitHubClient:
    """
    :param events: What happened to an issue, oldest first.
    :param number: The issue's number.
    :return: GitHub saying so.
    """
    path = f"/{REPOSITORY.issue_events_path(number=number)}"
    return RecordedGitHubClient(pages={path: [events]})


def issue_event(*, kind: str, commit: str | None = None) -> dict[str, str | None]:
    """
    :param kind: What happened.
    :param commit: The hash of the commit that made it happen.
    :return: It as GitHub sends it.
    """
    return {"event": kind, "commit_id": commit}


CLOSED_BY_COMMIT = issue_event(kind=IssueEventKind.CLOSED, commit="b" * 40)
"""
A commit's message closed the issue.
"""

CLOSED_BY_HAND = issue_event(kind=IssueEventKind.CLOSED)
"""
A person did.
"""

REOPENED = issue_event(kind=IssueEventKind.REOPENED)
"""
A person opened it again.
"""

LABELED = issue_event(kind="labeled")
"""
The issue stayed open.
"""


def issue_writes(
    *,
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    client: RecordedGitHubClient,
) -> list[tuple[type[IssueStateChange], int, IssueState]]:
    """
    Make the corrections.

    :param bakery: The project.
    :param pull_requests: What GitHub says of open issues.
    :param client: What it says of an issue's past.
    :return: The kind, the issue and the new state of each change sent to GitHub.
    """
    fixing(bakery=bakery, pull_requests=pull_requests, client=client).write(
        writer=NotesBranchWriter(branch=bakery.notes_branch, push_attempts=1)
    )
    return [(type(write), write.number, write.state) for write in client.writes]


@pytest.mark.parametrize(
    ("events", "opens"),
    [
        ([LABELED, CLOSED_BY_COMMIT], True),
        ([CLOSED_BY_HAND, REOPENED, CLOSED_BY_COMMIT, LABELED], True),
        ([CLOSED_BY_HAND], False),
        ([CLOSED_BY_COMMIT, REOPENED, CLOSED_BY_HAND], False),
        ([], False),
    ],
)
def test_an_issue_a_commit_closed_is_opened_again(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    events: list[Mapping[str, Any]],
    *,
    opens: bool,
):
    """
    One a person closed is asked about instead.
    """
    bakery.write_plan(identifier="counter", items=[{}], tracking_issue=2)

    writes = issue_writes(
        bakery=bakery,
        pull_requests=pull_requests,
        client=client_with_events(events=events),
    )

    assert writes == ([(IssueReopening, 2, IssueState.OPEN)] if opens else [])


@pytest.mark.parametrize(
    "plan",
    [
        {"items": [{"status": ItemStatus.DONE.value}]},
        {"items": [{}], "default_repository": "cook/courier"},
    ],
)
def test_an_issue_that_tracks_nothing_open_here_stays_closed(
    bakery: Bakery, pull_requests: RecordedPullRequestSource, plan: dict[str, Any]
):
    """
    Its plan has ended, or it is another repository's.
    """
    bakery.write_plan(identifier="counter", tracking_issue=2, **plan)

    assert (
        issue_writes(
            bakery=bakery,
            pull_requests=pull_requests,
            client=client_with_events(events=[CLOSED_BY_COMMIT]),
        )
        == []
    )


def test_an_issue_whose_past_cannot_be_read_is_left_alone(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    It is said, for the closed and the open one alike.
    """
    bakery.write_plan(identifier="terrace", items=[{}], tracking_issue=3)
    remove_plan(
        bakery=bakery,
        identifier="terrace",
        subject=PlanSaveSubject.UPDATED.format(plan_identifier="terrace"),
    )
    bakery.write_plan(identifier="counter", items=[{}], tracking_issue=2)
    pull_requests.issues[REPOSITORY] += [
        tracking_issue(number=3, title="[plan-tracking] terrace")
    ]

    corrections = fixing(bakery=bakery, pull_requests=pull_requests)

    assert [outcome.subject for outcome in corrections.outcomes] == [
        "events of #2",
        "events of #3",
    ]


@pytest.mark.parametrize(
    ("subject", "fields", "events", "closes"),
    [
        ("Update plan manifest for terrace", {}, [LABELED], True),
        ("Record merged plan items", {}, [], True),
        ("Correct plan terrace", {}, [], True),
        ("Update plan manifest for counter", {}, [], False),
        ("Move the terrace plan to other notes", {}, [], False),
        ("Update plan manifest for terrace", {"handed_over": True}, [], False),
        ("Update plan manifest for terrace", {"tracking_issue": 4}, [], False),
        (
            "Update plan manifest for terrace",
            {"default_repository": "cook/courier"},
            [],
            False,
        ),
        ("Update plan manifest for terrace", {}, [CLOSED_BY_HAND, REOPENED], False),
    ],
)
def test_the_issue_of_a_plan_a_save_removed_is_closed(
    bakery: Bakery,
    pull_requests: RecordedPullRequestSource,
    subject: str,
    fields: dict[str, Any],
    events: list[Mapping[str, Any]],
    *,
    closes: bool,
):
    """
    A plan removed otherwise may go on elsewhere, and an issue someone opened again is
    wanted open.
    """
    bakery.write_plan(
        identifier="terrace", items=[{}], **{"tracking_issue": 3, **fields}
    )
    remove_plan(bakery=bakery, identifier="terrace", subject=subject)
    pull_requests.issues[REPOSITORY] += [
        tracking_issue(number=3, title="[plan-tracking] terrace")
    ]

    writes = issue_writes(
        bakery=bakery,
        pull_requests=pull_requests,
        client=client_with_events(events=events, number=3),
    )

    assert writes == ([(IssueClosing, 3, IssueState.CLOSED)] if closes else [])


def test_the_issue_of_a_plan_listed_again_stays_open(
    bakery: Bakery, pull_requests: RecordedPullRequestSource
):
    """
    The plan came back, and only its field was forgotten.
    """
    bakery.write_plan(identifier="terrace", items=[{}], tracking_issue=3)
    remove_plan(
        bakery=bakery,
        identifier="terrace",
        subject=PlanSaveSubject.UPDATED.format(plan_identifier="terrace"),
    )
    bakery.write_plan(identifier="terrace", items=[{}])
    pull_requests.issues[REPOSITORY] += [
        tracking_issue(number=3, title="[plan-tracking] terrace")
    ]

    assert (
        issue_writes(
            bakery=bakery,
            pull_requests=pull_requests,
            client=client_with_events(events=[], number=3),
        )
        == []
    )


# %% the command


@pytest.mark.parametrize("write", [False, True])
def test_the_command_writes_only_when_told_to(
    command_line: Bakery,
    pull_requests: RecordedPullRequestSource,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    *,
    write: bool,
):
    """
    Either way it prints the change.
    """
    monkeypatch.setattr(command, "GitHubRestClient", RecordedGitHubClient)
    command_line.write_plan(identifier="counter", items=[{"waits_for": ["#7"]}])
    asked = {"write": True} if write else {}

    exit_code = fix_plans(default_branch_commit="HEAD", **asked)

    assert exit_code is PlanCheckExitCode.SUCCESS
    assert "counter/item-0 no longer waits for #7" in caplog.text
    (item,) = published_plan(bakery=command_line).items
    assert item.awaited_work == ([] if write else ["#7"])


def test_the_command_says_that_a_read_failed(
    command_line: Bakery,
    pull_requests: RecordedPullRequestSource,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    Whoever runs it does not take silence for plans in order.
    """
    monkeypatch.setattr(command, "GitHubRestClient", RecordedGitHubClient)
    pull_requests.issues.clear()

    assert (
        fix_plans(default_branch_commit="HEAD") is PlanCheckExitCode.NOT_EVERYTHING_READ
    )
