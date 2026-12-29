"""
Tests for :mod:`basstler.plan.kickoff_review`: the code review a kickoff's opening records
as owed, the turn end that asks for it once the work is pushed, and the later steps that
wait for it and its fixes.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import replace
from importlib.metadata import entry_points

import pytest

import basstler.git
import basstler.plan
import basstler.playbook.turn_end
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.locations import ClaudeCodeVariable, ProjectLocation
from basstler.text_file import TextFile

from basstler.plan.item_bootstrap.opening import WorkOpener
from basstler.plan.kickoff_review import (
    KickoffEnd,
    KickoffReviewStep,
    OwedReview,
    OwedReviewLedger,
    ReviewStage,
    request_review,
)
from basstler.playbook.built_in_skill import (
    CodeReviewInvocation,
    ReviewEffort,
    ReviewEffortBounds,
)
from basstler.playbook.contribution import ContributionEntryPointGroup
from basstler.playbook.playbook import DefaultPlaybook
from basstler.playbook.turn_end import (
    ContinuedTurn,
    EndingTurn,
    LaterStepsHeld,
    TurnEnd,
)
from basstler.review_triage.stop_hook import MarkViewedStep

from basstler_testing.constants.notes import ScratchBranch
from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet
from basstler_testing.imported_modules import ImportListingRunner, imported_modules
from basstler_testing.plugin_hooks import ending_turn
from basstler_testing.scratch_repository import ScratchRepository
from .bootstrap_scenario import (
    NEW_BRANCH,
    RecordingPullRequestOpener,
    open_request,
)

# %% fixtures

PULL_REQUEST_NUMBER = 143
"""
The number the opened item's pull request is given.
"""


@pytest.fixture
def opened_repository(
    bootstrap_repository: ScratchRepository, monkeypatch: pytest.MonkeyPatch
) -> ScratchRepository:
    """
    :return: The scratch repository with the item's work opened on :data:`NEW_BRANCH`,
        from a base it has published, in a session reporting no effort.
    """
    monkeypatch.delenv(ClaudeCodeVariable.EFFORT, raising=False)
    opener = WorkOpener(project_root=bootstrap_repository.project_root)
    bootstrap_repository.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, opener.remote, ScratchBranch.WORK
    )
    opener.open(
        request=open_request(),
        pull_request_opener=RecordingPullRequestOpener(number=PULL_REQUEST_NUMBER),
    )
    return bootstrap_repository


@pytest.fixture
def ledger(opened_repository: ScratchRepository) -> OwedReviewLedger:
    """
    :return: The owed reviews of the opened repository.
    """
    return OwedReviewLedger(git=opened_repository.git)


@pytest.fixture
def kickoff_end(opened_repository: ScratchRepository) -> KickoffEnd:
    """
    :return: The end of the opened item's kickoff, in the checkout it was opened in, at
        the default playbook's review efforts.
    """
    return KickoffEnd(
        git=opened_repository.git, review_efforts=KickoffReviewStep().review_efforts
    )


def commit_work(repository: ScratchRepository) -> None:
    """
    Commit a change to the checked-out branch, without pushing it.
    """
    repository.write(relative_path="implementation.txt", content="the item's work")
    repository.commit_everything(message="Implement the item")


def push_work(repository: ScratchRepository) -> None:
    """
    Push the checked-out branch to its upstream.
    """
    repository.run_git(RemoteSubcommand.PUSH, GitOption.QUIET)


def owed_review(
    repository: ScratchRepository, pull_request_number: int = PULL_REQUEST_NUMBER
) -> OwedReview:
    """
    :param repository: The checkout the item's work was opened in.
    :return: The review the opened item's branch owes on *pull_request_number*.
    """
    return OwedReview(
        branch=NEW_BRANCH,
        base_branch=ScratchBranch.WORK,
        remote=WorkOpener(project_root=repository.project_root).remote,
        pull_request_number=pull_request_number,
    )


def advance_published_base(repository: ScratchRepository) -> None:
    """
    Publish a commit on the base that the checkout's own copy of the base lacks.
    """
    repository.run_git(GitSubcommand.SWITCH, GitOption.QUIET, ScratchBranch.WORK)
    repository.write(
        relative_path="upstream.txt", content="work merged into the base meanwhile"
    )
    repository.commit_everything(message="Land other work")
    remote = WorkOpener(project_root=repository.project_root).remote
    repository.run_git(
        RemoteSubcommand.PUSH, GitOption.QUIET, remote, ScratchBranch.WORK
    )
    repository.run_git(
        GitSubcommand.RESET,
        GitOption.QUIET,
        GitOption.HARD,
        f"{SymbolicReference.HEAD}~1",
    )
    repository.run_git(GitSubcommand.SWITCH, GitOption.QUIET, NEW_BRANCH)


# %% what opening records


def test_opening_records_the_review_its_pull_request_is_owed(
    opened_repository: ScratchRepository, ledger: OwedReviewLedger
):
    """
    Opening the work records its branch, base and pull request as owing a review.
    """
    assert ledger.owed_by(branch=NEW_BRANCH) == owed_review(opened_repository)


def test_owing_again_replaces_what_the_branch_owed(
    opened_repository: ScratchRepository, ledger: OwedReviewLedger
):
    """
    A branch owes at most one review, the one recorded last.
    """
    reopened = owed_review(opened_repository, PULL_REQUEST_NUMBER + 1)
    ledger.owe(review=reopened)
    assert ledger.owed_by(branch=NEW_BRANCH) == reopened


# %% asking for the review


@pytest.fixture
def quiet_turn() -> EndingTurn:
    """
    :return: A turn ending with no agent running in the background.
    """
    return ending_turn(DatasetLocation.TURN_AWAITING_NO_SUBAGENT)


@pytest.fixture
def awaiting_turn() -> EndingTurn:
    """
    :return: A turn ending while the code review runs in the background.
    """
    return ending_turn(DatasetLocation.TURN_AWAITING_SUBAGENT)


def finish_work(repository: ScratchRepository) -> None:
    """
    Commit the item's work and push it.
    """
    commit_work(repository)
    push_work(repository)


def stage_of(ledger: OwedReviewLedger) -> ReviewStage | None:
    """
    :return: How far the opened branch's review has got, ``None`` once it is settled.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    return None if owed is None else owed.stage


def test_the_pushed_bootstrap_alone_is_not_yet_reviewed(
    kickoff_end: KickoffEnd, ledger: OwedReviewLedger, quiet_turn: EndingTurn
):
    """
    The empty bootstrap commit has nothing to review yet.
    """
    assert (kickoff_end.answer(turn=quiet_turn), stage_of(ledger)) == (
        None,
        ReviewStage.OWED,
    )


def test_pushed_work_is_asked_its_review(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
):
    """
    Work committed and pushed beyond the base keeps the turn going with the review.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    finish_work(opened_repository)
    assert (kickoff_end.answer(turn=quiet_turn), stage_of(ledger)) == (
        ContinuedTurn(reason=owed.review_request),
        ReviewStage.REQUESTED,
    )


def test_the_stop_hook_run_as_its_module_asks_for_the_review(
    opened_repository: ScratchRepository, ledger: OwedReviewLedger
):
    """
    Run as Claude Code runs it, ``python -m``, the turn's end finds the playbook's steps
    and keeps the turn going with the review.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    finish_work(opened_repository)

    completed = subprocess.run(
        [sys.executable, "-m", basstler.playbook.turn_end.__spec__.name],
        input=TextFile(path=DatasetLocation.TURN_AWAITING_NO_SUBAGENT).read(),
        capture_output=True,
        encoding="utf-8",
        env={
            **os.environ,
            ClaudeCodeVariable.PROJECT_DIRECTORY: str(opened_repository.project_root),
        },
        check=True,
    )

    assert (
        json.loads(completed.stdout)
        == ContinuedTurn(reason=owed.review_request).to_json()
    )


STOP_HOOK_SUBPACKAGES = {
    basstler.git.__name__,
    basstler.plan.__name__,
    basstler.playbook.__name__,
}
"""
The only subpackages of ``basstler`` a turn's end kept going by the review may load a
module of; naming another here makes every turn's end slower.
"""


def test_the_stop_hook_imports_only_what_the_review_needs(
    opened_repository: ScratchRepository,
):
    """
    A turn kept going by the review never loads the commands and skills the
    distributions contribute, nor a subpackage only the step held back needs.
    """
    finish_work(opened_repository)

    imported = imported_modules(
        ImportListingRunner(
            project_root=opened_repository.project_root,
            module_name=basstler.playbook.turn_end.__spec__.name,
            standard_input=TextFile(
                path=DatasetLocation.TURN_AWAITING_NO_SUBAGENT
            ).read(),
        ).run()
    )

    contributions = {
        entry.module
        for entry in entry_points(group=ContributionEntryPointGroup.CONTRIBUTIONS)
    }
    loaded_subpackages = {
        module_name.rpartition(".")[0]
        for module_name in imported
        if module_name.startswith(f"{basstler.__name__}.")
    } - {basstler.__name__}
    assert loaded_subpackages == STOP_HOOK_SUBPACKAGES
    assert imported & contributions == set()


def turn_with_transcript(transcript: DatasetLocation) -> EndingTurn:
    """
    :param transcript: The session's recorded transcript.
    :return: A turn ending with nothing running in the background, in that session.
    """
    return replace(
        ending_turn(DatasetLocation.TURN_AWAITING_NO_SUBAGENT),
        transcript_path=transcript.value,
    )


def test_the_session_is_handed_its_review_once_the_work_is_pushed(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
):
    """
    Right after pushing, the session reads the review it owes, recorded handed out.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    finish_work(opened_repository)

    assert (kickoff_end.hand_out(), stage_of(ledger)) == (
        owed.review_request,
        ReviewStage.HANDED_OUT,
    )


def test_a_handed_out_review_the_session_ran_is_not_asked_again(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
):
    """
    A transcript showing the review's run settles it once its fixes are pushed.
    """
    finish_work(opened_repository)
    kickoff_end.hand_out()

    answer = kickoff_end.answer(
        turn=turn_with_transcript(DatasetLocation.TRANSCRIPT_REVIEW_RUN)
    )

    assert (answer, stage_of(ledger)) == (None, None)


def test_a_handed_out_review_the_session_did_not_run_is_asked_for(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
):
    """
    A transcript without the review's run keeps the turn going with the review.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    finish_work(opened_repository)
    kickoff_end.hand_out()

    answer = kickoff_end.answer(
        turn=turn_with_transcript(DatasetLocation.TRANSCRIPT_REVIEW_NOT_RUN)
    )

    assert (answer, stage_of(ledger)) == (
        ContinuedTurn(reason=owed.review_request),
        ReviewStage.REQUESTED,
    )


def test_unpushed_work_owes_no_request_yet(
    opened_repository: ScratchRepository, kickoff_end: KickoffEnd
):
    """
    Before the work is pushed, the session is asked for no review.
    """
    commit_work(opened_repository)

    assert kickoff_end.hand_out() is None


def test_unpushed_work_is_not_yet_reviewed(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    quiet_turn: EndingTurn,
):
    """
    Work committed but not pushed is not finished yet.
    """
    commit_work(opened_repository)
    assert kickoff_end.answer(turn=quiet_turn) is None


def test_uncommitted_work_is_not_yet_reviewed(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    quiet_turn: EndingTurn,
):
    """
    A working tree with uncommitted changes is not finished yet.
    """
    finish_work(opened_repository)
    opened_repository.write(
        relative_path="implementation.txt", content="more work, not committed"
    )
    assert kickoff_end.answer(turn=quiet_turn) is None


def test_untracked_files_do_not_hold_the_review_back(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
):
    """
    A file git does not track is no unfinished work of the item.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    finish_work(opened_repository)
    opened_repository.write(relative_path="scratch.txt", content="left over from a run")
    assert kickoff_end.answer(turn=quiet_turn) == ContinuedTurn(
        reason=owed.review_request
    )


def test_a_base_the_checkout_lacks_is_not_yet_reviewed(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    quiet_turn: EndingTurn,
):
    """
    Once the published base is gone from the checkout, the work cannot be compared with
    it.
    """
    finish_work(opened_repository)
    opened_repository.run_git(
        GitSubcommand.UPDATE_REFERENCE,
        GitOption.DELETE_REFERENCE,
        f"{ReferenceNamespace.REMOTE_BRANCHES}/{owed_review(opened_repository).base_reference}",
    )
    assert kickoff_end.answer(turn=quiet_turn) is None


def test_a_published_base_merged_in_is_no_work_of_the_item(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    quiet_turn: EndingTurn,
):
    """
    Merging what landed on the base meanwhile, ahead of the checkout's own copy of the
    base, is not the item's work.
    """
    advance_published_base(opened_repository)
    opened_repository.run_git(
        GitSubcommand.MERGE,
        GitOption.QUIET,
        GitOption.NO_EDIT,
        str(owed_review(opened_repository).base_reference),
    )
    push_work(opened_repository)
    assert kickoff_end.answer(turn=quiet_turn) is None


def test_another_branch_checked_out_is_asked_nothing(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    quiet_turn: EndingTurn,
):
    """
    Only the checked-out branch's owed review is asked for.
    """
    finish_work(opened_repository)
    opened_repository.run_git(
        GitSubcommand.SWITCH, GitOption.QUIET, GitOption.CREATE, "unrelated-work"
    )
    assert kickoff_end.answer(turn=quiet_turn) is None


# %% the review's effort


def test_the_review_is_asked_for_at_the_sessions_effort(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A session at high effort is asked for a review at high effort, and the ledger
    records the effort asked for.
    """
    monkeypatch.setenv(ClaudeCodeVariable.EFFORT, ReviewEffort.HIGH)
    finish_work(opened_repository)

    answer = kickoff_end.answer(turn=quiet_turn)
    owed = ledger.owed_by(branch=NEW_BRANCH)

    assert (answer, owed.review_invocation) == (
        ContinuedTurn(reason=owed.review_request),
        CodeReviewInvocation(
            pull_request_number=PULL_REQUEST_NUMBER, effort=ReviewEffort.HIGH
        ),
    )


def test_the_review_is_handed_out_at_the_sessions_effort(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A session at high effort is handed a review at high effort, and the ledger records
    the effort handed out.
    """
    monkeypatch.setenv(ClaudeCodeVariable.EFFORT, ReviewEffort.HIGH)
    finish_work(opened_repository)

    request = kickoff_end.hand_out()
    owed = ledger.owed_by(branch=NEW_BRANCH)

    assert (request, owed.review_invocation) == (
        owed.review_request,
        CodeReviewInvocation(
            pull_request_number=PULL_REQUEST_NUMBER, effort=ReviewEffort.HIGH
        ),
    )


def test_a_review_run_below_the_effort_handed_out_is_asked_for(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    ledger: OwedReviewLedger,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A review handed out at high effort is not settled by a run at medium effort.
    """
    monkeypatch.setenv(ClaudeCodeVariable.EFFORT, ReviewEffort.HIGH)
    finish_work(opened_repository)
    kickoff_end.hand_out()

    answer = kickoff_end.answer(
        turn=turn_with_transcript(DatasetLocation.TRANSCRIPT_REVIEW_RUN)
    )

    assert (answer, stage_of(ledger)) == (
        ContinuedTurn(reason=ledger.owed_by(branch=NEW_BRANCH).review_request),
        ReviewStage.REQUESTED,
    )


def test_a_playbooks_review_efforts_let_the_review_match_the_sessions_maximum(
    opened_repository: ScratchRepository,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A kickoff review step whose highest effort is raised asks a session at maximum
    effort for a review at maximum effort.
    """
    monkeypatch.setenv(ClaudeCodeVariable.EFFORT, ReviewEffort.MAXIMUM)
    finish_work(opened_repository)
    step = KickoffReviewStep(
        review_efforts=ReviewEffortBounds(highest=ReviewEffort.MAXIMUM)
    )

    step.run(project_root=opened_repository.project_root, turn=quiet_turn)

    assert ledger.owed_by(branch=NEW_BRANCH).effort == ReviewEffort.MAXIMUM


def hand_out_under(
    repository: ScratchRepository,
    playbook: PlaybookSnippet,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Run the command handing out the review in *repository*, whose playbook module is
    the one of *playbook*.
    """
    TextFile(path=repository.project_root / ProjectLocation.PLAYBOOK).write(
        text=TextFile(path=playbook / ProjectLocation.PLAYBOOK).read()
    )
    monkeypatch.chdir(repository.project_root)
    request_review()


def test_the_command_hands_out_the_review_at_the_project_playbooks_efforts(
    opened_repository: ScratchRepository,
    ledger: OwedReviewLedger,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    The project's playbook, not the default one, bounds the effort of the review the
    command hands out.
    """
    monkeypatch.setenv(ClaudeCodeVariable.EFFORT, ReviewEffort.MAXIMUM)
    finish_work(opened_repository)

    hand_out_under(opened_repository, PlaybookSnippet.MAXIMUM_REVIEW, monkeypatch)

    owed = ledger.owed_by(branch=NEW_BRANCH)
    assert (owed.stage, owed.effort) == (ReviewStage.HANDED_OUT, ReviewEffort.MAXIMUM)


def test_a_playbook_without_the_kickoff_review_is_handed_it_at_the_default_efforts(
    opened_repository: ScratchRepository,
    ledger: OwedReviewLedger,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    A project whose playbook declares no kickoff review is still handed the review,
    within the default step's efforts.
    """
    monkeypatch.setenv(ClaudeCodeVariable.EFFORT, ReviewEffort.MAXIMUM)
    finish_work(opened_repository)

    hand_out_under(opened_repository, PlaybookSnippet.EMPTY, monkeypatch)

    owed = ledger.owed_by(branch=NEW_BRANCH)
    assert (owed.stage, owed.effort) == (
        ReviewStage.HANDED_OUT,
        KickoffReviewStep().review_efforts.highest,
    )


# %% waiting for the review and its fixes


@pytest.fixture
def requested(
    opened_repository: ScratchRepository,
    kickoff_end: KickoffEnd,
    quiet_turn: EndingTurn,
) -> KickoffEnd:
    """
    :return: The kickoff's end, once it has asked for the review of the pushed work.
    """
    finish_work(opened_repository)
    kickoff_end.answer(turn=quiet_turn)
    return kickoff_end


def test_the_later_steps_wait_while_the_review_runs_in_the_background(
    requested: KickoffEnd, ledger: OwedReviewLedger, awaiting_turn: EndingTurn
):
    """
    While the review runs as a background agent, the turn ends without the triage.
    """
    assert (requested.answer(turn=awaiting_turn), stage_of(ledger)) == (
        LaterStepsHeld(),
        ReviewStage.REQUESTED,
    )


def test_a_finished_review_with_its_fixes_pushed_lets_the_later_steps_run(
    opened_repository: ScratchRepository,
    requested: KickoffEnd,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
):
    """
    Once the review has finished and its fixes are pushed, the review is settled.
    """
    opened_repository.write(
        relative_path="implementation.txt", content="the review's fix"
    )
    opened_repository.commit_everything(message="Apply the review's fix")
    push_work(opened_repository)
    assert (requested.answer(turn=quiet_turn), stage_of(ledger)) == (None, None)


def test_a_finished_review_with_its_fixes_unpushed_asks_for_them_once(
    opened_repository: ScratchRepository,
    requested: KickoffEnd,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
):
    """
    Fixes the review left in the working tree keep the turn going once, to push them,
    and hold the later steps after that until they are pushed.
    """
    owed = ledger.owed_by(branch=NEW_BRANCH)
    opened_repository.write(
        relative_path="implementation.txt", content="the review's fix"
    )
    answers = (requested.answer(turn=quiet_turn), requested.answer(turn=quiet_turn))
    assert (answers, stage_of(ledger)) == (
        (ContinuedTurn(reason=owed.fixes_push_request), LaterStepsHeld()),
        ReviewStage.FIXES_PUSH_REQUESTED,
    )


def test_the_fixes_pushed_once_asked_for_settle_the_review(
    opened_repository: ScratchRepository,
    requested: KickoffEnd,
    ledger: OwedReviewLedger,
    quiet_turn: EndingTurn,
):
    """
    Pushing the fixes asked for lets the later steps run.
    """
    opened_repository.write(
        relative_path="implementation.txt", content="the review's fix"
    )
    requested.answer(turn=quiet_turn)
    opened_repository.commit_everything(message="Apply the review's fix")
    push_work(opened_repository)
    assert (requested.answer(turn=quiet_turn), stage_of(ledger)) == (None, None)


# %% what the turn's end says


def test_the_request_names_the_code_review_of_the_pull_request(
    ledger: OwedReviewLedger,
):
    """
    The request runs the code-review skill on the item's pull request.
    """
    assert (
        CodeReviewInvocation(pull_request_number=PULL_REQUEST_NUMBER).command_line
        in ledger.owed_by(branch=NEW_BRANCH).review_request
    )


def test_the_review_is_asked_for_before_the_pushed_work_is_marked_viewed():
    """
    The default playbook ends a turn with the kickoff's review before the triage.
    """
    steps = list(TurnEnd(playbook=DefaultPlaybook()).ordered_steps)
    assert steps.index(KickoffReviewStep()) < steps.index(MarkViewedStep())
