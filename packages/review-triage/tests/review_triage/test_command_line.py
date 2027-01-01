"""
Choosing on the command line where a pull request is triaged from.
"""

from __future__ import annotations

import pytest
from cyclopts import CycloptsError

from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.github.pull_request_changes import (
    CommitStart,
    LastCommitsStart,
    LastReviewStart,
    MergeBaseStart,
)
from basstler.review_triage.command_line import (
    ReviewTriageCommand,
    TriagePublication,
    review_triage_app,
)
from basstler.review_triage.declaration import TriageDeclaration
from basstler.review_triage.review_samples import ReviewSampling
from basstler.review_triage.recorded_plans import PlanRecord, RecordedPlan
from basstler.review_triage.viewed_states import ViewedStateStart

# %% the start chosen


@pytest.mark.parametrize(
    ("since", "last", "from_merge_base", "start"),
    [
        (
            "abc123",
            None,
            False,
            CommitStart(revision=UnresolvedRevision(expression="abc123")),
        ),
        (None, 3, False, LastCommitsStart(count=3)),
        (None, None, True, MergeBaseStart()),
        (None, None, False, ViewedStateStart()),
    ],
)
def test_the_options_choose_where_the_triage_starts(
    since, last, from_merge_base, start
):
    """
    The options choose where the triage starts.
    """
    publication = TriagePublication.from_arguments(
        pull_request=7,
        repository=None,
        declaration=TriageDeclaration(),
        since=since,
        last=last,
        from_merge_base=from_merge_base,
    )
    assert publication.start == start


def test_a_publication_starts_at_the_default_given_without_an_option():
    """
    A command with a default of its own, as the split has, starts there.
    """
    publication = TriagePublication.from_arguments(
        pull_request=7,
        repository=None,
        declaration=TriageDeclaration(),
        since=None,
        last=None,
        default_start=LastReviewStart(),
    )
    assert publication.start == LastReviewStart()


# %% the options refused


@pytest.mark.parametrize(
    "options",
    [
        ("--since", "abc123", "--last", "2"),
        ("--since", "abc123", "--from-merge-base"),
        ("--last", "0"),
    ],
)
@pytest.mark.parametrize(
    "command", [ReviewTriageCommand.REPORT, ReviewTriageCommand.MARK_VIEWED]
)
def test_conflicting_or_empty_starts_are_refused(command, options):
    """
    Conflicting or empty starts are refused.
    """
    with pytest.raises(CycloptsError):
        review_triage_app.parse_args(
            [command, "7", *options], exit_on_error=False, print_error=False
        )


# %% the type checker


@pytest.mark.parametrize(
    "command",
    [
        (ReviewTriageCommand.REPORT, "7"),
        (ReviewTriageCommand.MARK_VIEWED, "7"),
        (ReviewTriageCommand.MARK_VIEWED_IN_REVIEWS,),
    ],
)
def test_the_type_checker_can_be_turned_off(command: tuple[str, ...]):
    """
    Every triage command takes the option leaving receivers open.
    """
    _, bound, _ = review_triage_app.parse_args(
        [*command, "--no-type-checker"], exit_on_error=False, print_error=False
    )

    assert bound.arguments["type_checker"] is False


# %% the plans named


def test_a_plan_argument_is_a_record_of_the_commit_that_applied_it():
    """
    A plan given on the command line becomes a record of its commit.
    """
    argument = (
        f"abc123{PlanRecord.separator}{RecordedPlan.WORKSPACE_PACKAGES.recorded_name}"
    )

    publication = TriagePublication.from_arguments(
        pull_request=7,
        repository=None,
        declaration=TriageDeclaration(),
        since=None,
        last=None,
        plans=(argument,),
    )

    assert publication.plan_records == (
        PlanRecord(
            revision=UnresolvedRevision(expression="abc123"),
            plan=RecordedPlan.WORKSPACE_PACKAGES,
        ),
    )


@pytest.mark.parametrize(
    "command", [ReviewTriageCommand.REPORT, ReviewTriageCommand.MARK_VIEWED]
)
def test_the_plan_option_is_repeatable(command):
    """
    Each plan option adds a plan.
    """
    arguments = ("abc123=workspace-packages", "def456=workspace-packages")

    _, bound, _ = review_triage_app.parse_args(
        [command, "7", "--plan", arguments[0], "--plan", arguments[1]],
        exit_on_error=False,
        print_error=False,
    )

    assert bound.kwargs["plan"] == arguments


# %% samples


@pytest.mark.parametrize(
    ("options", "samples"),
    [((), True), (("--no-samples",), False)],
    ids=["by default", "--no-samples"],
)
@pytest.mark.parametrize(
    "command", [ReviewTriageCommand.REPORT, ReviewTriageCommand.MARK_VIEWED]
)
def test_samples_are_left_unless_turned_off(command, options, samples):
    """
    Each command leaves samples unless told not to.
    """
    _, bound, _ = review_triage_app.parse_args(
        [command, "7", *options], exit_on_error=False, print_error=False
    )
    assert bound.arguments.get("samples", True) is samples


@pytest.mark.parametrize(
    ("leaves_samples", "sampling"), [(True, ReviewSampling()), (False, None)]
)
def test_a_publication_leaves_samples_as_told(tmp_path, leaves_samples, sampling):
    """
    The triager picks samples only for a publication leaving them.
    """
    git = GitCommandRunner(working_directory=tmp_path)
    git.run(GitSubcommand.INITIALIZE, GitOption.QUIET)
    publication = TriagePublication.from_arguments(
        pull_request=7,
        repository=None,
        declaration=TriageDeclaration(),
        since=None,
        last=None,
        leaves_samples=leaves_samples,
    )
    assert publication.triager(git=git).sampling == sampling


# %% the split


@pytest.mark.parametrize(
    "options",
    [
        ("--since", "abc123", "--last", "2"),
        ("--since", "abc123", "--from-merge-base"),
    ],
)
def test_the_split_refuses_conflicting_starts(options):
    """
    The split refuses conflicting starts.
    """
    with pytest.raises(CycloptsError):
        review_triage_app.parse_args(
            [ReviewTriageCommand.SPLIT_MECHANICAL, "7", *options],
            exit_on_error=False,
            print_error=False,
        )


# %% marking every pull request under review


@pytest.mark.parametrize(
    "options", [("--since", "abc123"), ("--last", "2"), ("--from-merge-base",)]
)
def test_marking_the_reviews_takes_no_start_since_each_starts_where_last_viewed(
    options: tuple[str, ...],
):
    """
    Every pull request is marked from where the account last viewed each file.
    """
    with pytest.raises(CycloptsError):
        review_triage_app.parse_args(
            [ReviewTriageCommand.MARK_VIEWED_IN_REVIEWS, *options],
            exit_on_error=False,
            print_error=False,
        )
