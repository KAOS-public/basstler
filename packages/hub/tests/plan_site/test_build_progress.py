"""
Tests for telling how far a build is, and for its readers.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import pytest

from basstler.github.repository import Repository
from basstler.plan_site.build_progress import (
    BuildProgress,
    BuildStep,
    LatestProgress,
    ProgressLines,
    ProgressReader,
    ProgressTeller,
    StepProgress,
    UnreadSource,
)
from basstler.plan_site.terminal_progress import StepBars, StepLines, TerminalProgress
from basstler.recommender.observations import RepositoryListing

# %% a build to follow


@dataclass(kw_only=True)
class SteppingClock:
    """
    A clock on which every look takes two seconds.
    """

    now: float = 0.0
    """
    The seconds it read last.
    """

    def __call__(self) -> float:
        """
        Read it.
        """
        self.now += 2
        return self.now


@dataclass(kw_only=True)
class ToldStates(ProgressReader):
    """
    Keeps every state told.
    """

    states: list[BuildProgress] = field(default_factory=list)
    """
    The states, first first.
    """

    def show(self, *, progress: BuildProgress) -> None:
        self.states.append(progress)


def follow_bakery(*readers: ProgressReader) -> None:
    """
    Tell *readers* of a build that fetches two of three repositories.
    """
    teller = ProgressTeller(readers=readers, clock=SteppingClock())
    teller.begin(step=BuildStep.LIST_REPOSITORIES)
    teller.advance(count=3)
    teller.begin(step=BuildStep.FETCH_PLANS, total_count=3)
    teller.advance()
    teller.name_unread(name="bakery/recipes", reason="fatal: no password\nTry again.")
    teller.name_unread(name="bakery/recipes", reason="again")
    teller.advance()


UNREAD = UnreadSource(name="bakery/recipes", reason="fatal: no password")
"""
What that build could not read.
"""


# %% telling


def test_every_change_is_told_once():
    """
    A step ends when the next one begins, and what is unread is named once, on one line.
    """
    told = ToldStates()

    follow_bakery(told)

    listed = StepProgress(
        description=BuildStep.LIST_REPOSITORIES.value, done_count=3, seconds=2
    )
    assert told.states[-1] == BuildProgress(
        steps=(
            listed,
            StepProgress(
                description=BuildStep.FETCH_PLANS.value, done_count=2, total_count=3
            ),
        ),
        unread_sources=(UNREAD,),
    )
    assert len(told.states) == len(set(told.states)) == 7


def test_a_step_learns_of_more_to_go_through_while_it_runs():
    """
    What it is through with already stays.
    """
    told = ToldStates()
    teller = ProgressTeller(readers=(told,), clock=SteppingClock())
    teller.begin(step=BuildStep.FETCH_PLANS)

    teller.expect(count=2)
    teller.advance()
    teller.expect(count=3)

    assert [
        (step.done_count, step.total_count)
        for state in told.states
        for step in state.steps
    ] == [(0, None), (0, 2), (1, 2), (1, 5)]


@pytest.mark.parametrize(
    ("step", "measure"),
    [
        (StepProgress(description="Kneading"), ""),
        (StepProgress(description="Kneading", done_count=4), "4 found"),
        (StepProgress(description="Kneading", total_count=9), "0 of 9"),
        (StepProgress(description="Kneading", seconds=3.14), "3.1 s"),
        (
            StepProgress(
                description="Kneading", done_count=9, total_count=9, seconds=12
            ),
            "9 of 9, 12.0 s",
        ),
    ],
)
def test_the_measure_says_only_what_is_known(step: StepProgress, measure: str):
    """
    A count only where something is counted, the seconds only at the end.
    """
    assert step.measure == measure


def test_another_process_reads_the_lines_printed_for_it(
    capsys: pytest.CaptureFixture[str],
):
    """
    And takes no other line for one.
    """
    told = ToldStates()
    follow_bakery(told, ProgressLines())

    printed = capsys.readouterr().out.splitlines()

    assert [ProgressLines().progress_in(line=line) for line in printed] == told.states
    assert ProgressLines().progress_in(line="Ranking the work...") is None


def test_a_finished_build_leaves_only_what_it_could_not_read():
    """
    For the page shown after it.
    """
    latest = LatestProgress()
    follow_bakery(latest)

    latest.finish(failure=None)

    assert latest.progress == BuildProgress(unread_sources=(UNREAD,))


# %% what could not be read


@pytest.mark.parametrize(
    ("reason", "first_sentence"),
    [
        ("fatal: no password", "fatal: no password"),
        ("The oven is off. Turn it on. Wait.", "The oven is off."),
        (
            'GET /recipes failed with 403: {"message":"The shop is closed. Ask the '
            'baker.","documentation_url":"https://bakery.example/help"}',
            "GET /recipes failed with 403: The shop is closed.",
        ),
        (
            'GET /recipes failed with 404: {"message": "Not Found", "status": "404"}',
            "GET /recipes failed with 404: Not Found",
        ),
    ],
)
def test_what_is_unread_is_told_with_the_first_sentence_of_the_cause(
    reason: str, first_sentence: str
):
    """
    In words, where GitHub answered with a document.
    """
    unread = UnreadSource(name="bakery/recipes", reason=reason)

    assert unread.first_sentence == first_sentence
    assert unread.sentence.endswith(first_sentence)


@pytest.mark.parametrize(
    ("names", "told"),
    [
        (
            ("bakery/recipes", "garden/plants"),
            "2 repositories could not be read",
        ),
        (
            (
                "bakery/recipes",
                RepositoryListing.PULL_REQUESTS.source_name(
                    repository=Repository.parse(text="bakery/recipes")
                ),
            ),
            "1 repository could not be read",
        ),
    ],
)
def test_a_repository_that_could_not_be_read_is_counted_once(
    names: tuple[str, ...], told: str
):
    """
    Whatever of it was asked for.
    """
    progress = BuildProgress(
        unread_sources=tuple(
            UnreadSource(name=name, reason="no password") for name in names
        )
    )

    assert progress.unread_summary == told


# %% output that is no terminal


def test_output_that_is_no_terminal_gets_plain_lines(
    capsys: pytest.CaptureFixture[str],
):
    """
    One for each step that ended, and one for what could not be read.
    """
    reader = TerminalProgress.for_stream(stream=io.StringIO())
    follow_bakery(reader)
    reader.finish(failure="no space left")

    printed = capsys.readouterr()

    assert isinstance(reader, StepLines)
    assert printed.out == f"{BuildStep.LIST_REPOSITORIES}: 3 found, 2.0 s\n"
    assert printed.err == f"{UNREAD.sentence}\nno space left\n"


def test_the_next_build_is_told_from_its_first_step(
    capsys: pytest.CaptureFixture[str],
):
    """
    As the first one was.
    """
    reader = StepLines()
    for _ in range(2):
        follow_bakery(reader)
        reader.finish(failure=None)

    first, second = capsys.readouterr().out.splitlines()

    assert first == second


# %% a terminal


class TerminalStream(io.StringIO):
    """
    A terminal that keeps what was written to it.
    """

    def isatty(self) -> bool:
        """
        Say that it is one.
        """
        return True


@pytest.fixture
def terminal(monkeypatch: pytest.MonkeyPatch) -> TerminalStream:
    """
    A terminal wide enough for a step's line.
    """
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.setenv("COLUMNS", "120")
    return TerminalStream()


def test_a_terminal_gets_a_bar_for_each_step(terminal: TerminalStream):
    """
    With how far the step is, and what could not be read above them.
    """
    reader = TerminalProgress.for_stream(stream=terminal)
    with reader:
        follow_bakery(reader)
        lines = [
            f"{bar.description} {bar.fields['measure']}" for bar in reader.bars.tasks
        ]

    assert isinstance(reader, StepBars)
    assert lines == [
        f"{BuildStep.LIST_REPOSITORIES} 3 found, 2.0 s",
        f"{BuildStep.FETCH_PLANS} 2 of 3",
    ]


def test_a_terminal_is_left_with_its_cursor(terminal: TerminalStream):
    """
    Also when the server is stopped in the middle of a build.
    """
    hidden, shown = "\x1b[?25l", "\x1b[?25h"

    with TerminalProgress.for_stream(stream=terminal) as reader:
        follow_bakery(reader)
        before = terminal.getvalue()

    assert before.rindex(hidden) > before.find(shown)
    assert terminal.getvalue().rindex(shown) > terminal.getvalue().rindex(hidden)
