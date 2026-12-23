"""
Tests for playing the rest of the work through and what is read off the runs.
"""

from __future__ import annotations

from datetime import timedelta

import numpy
import pytest
from cyclopts import ValidationError

from basstler.recommender.forecast.command import (
    CheckoutHistory,
    ForecastReport,
    ReviewReport,
    plan_app,
)
from basstler.recommender.forecast.completion import CompletionForecast, RunShare
from basstler.recommender.forecast.exceptions import (
    HistoryTooShort,
    NothingLeftToForecast,
)
from basstler.recommender.forecast.known_work import WorkStep
from basstler.recommender.forecast.played_future import FutureDays, PlayedFuture
from basstler.recommender.forecast.review_order import ReviewOrder
from basstler.recommender.forecast.track_record import (
    DoneByStatement,
    Forecaster,
    TrackRecord,
)
from basstler_testing.fixture_plans import PLAN_UNDER_TEST_ID
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.manifest_builders import manifest_item

from .history_builders import (
    FIRST_DAY,
    FORECAST_DAY,
    REPOSITORY,
    daily_merges,
    pull_request,
    saved_plan,
    work_history,
)

ONE_DAY = timedelta(days=1)
"""
The step between two days.
"""

OPENED_ON = FORECAST_DAY - 2 * ONE_DAY
"""
The day the open pull requests under test were opened.
"""


@pytest.fixture
def history():
    """
    A chain of three open pull requests, each on an item, beside a fourth nothing waits
    on; pull requests no plan names merged every day so far.
    """
    return work_history(
        saved_plan(
            manifest_item("first", pull_request_number=1),
            manifest_item("second", pull_request_number=2, depends_on=["first"]),
            manifest_item("third", pull_request_number=3, depends_on=["second"]),
            manifest_item("alone", pull_request_number=4),
        ),
        pull_requests=[
            *daily_merges(),
            *(
                pull_request(number, opened_on=OPENED_ON, additions=100, deletions=0)
                for number in (1, 2, 3, 4)
            ),
        ],
    )


@pytest.fixture
def future(history) -> PlayedFuture:
    """
    Ten days of that work, played through.
    """
    return PlayedFuture.play(
        history=history, day=FORECAST_DAY, day_count=10, run_count=200
    )


def position_of(future: PlayedFuture, number: int) -> int:
    """
    :return: Where the step of a pull request stands.
    """
    return future.work.positions_by_pull_request[number]


# %% the days


def test_coming_days_copy_only_past_days_within_a_runs_memory():
    """
    Every run remembers the last five of twenty days.
    """
    days = FutureDays.draw(
        random=numpy.random.default_rng(0),
        past_day_count=20,
        run_count=50,
        day_count=8,
        memory_day_counts=(5,),
    )
    assert days.past_day_indices.shape == (50, 8)
    assert set(numpy.unique(days.past_day_indices)) == {15, 16, 17, 18, 19}


def test_a_history_of_a_few_days_is_refused():
    """
    There is too little to copy.
    """
    history = work_history(
        saved_plan(), pull_requests=[], last_day=FIRST_DAY + 5 * ONE_DAY
    )
    with pytest.raises(HistoryTooShort) as refusal:
        history.pace_on(day=FIRST_DAY + 5 * ONE_DAY)
    assert refusal.value.known_day_count == 4


# %% the runs


def test_no_step_lands_before_what_it_waits_on(future):
    """
    In every run.
    """
    landing = [future.landing_days[position_of(future, number)] for number in (1, 2, 3)]
    assert (landing[0] <= landing[1]).all()
    assert (landing[1] <= landing[2]).all()


def test_nothing_that_happens_later_changes_a_forecast(history):
    """
    A merge on the forecast day is not known yet.
    """
    later = work_history(
        *history.plan_history.manifests,
        pull_requests=[
            *(
                known
                for known in history.pull_requests.pull_requests
                if known.number != 4
            ),
            pull_request(
                4,
                opened_on=OPENED_ON,
                merged_on=FORECAST_DAY,
                additions=100,
                deletions=0,
            ),
        ],
        last_day=FORECAST_DAY + ONE_DAY,
    )
    played = [
        PlayedFuture.play(
            history=known, day=FORECAST_DAY, day_count=10, run_count=50
        ).landing_days
        for known in (history, later)
    ]
    numpy.testing.assert_array_equal(*played)


def test_merging_a_step_moves_only_the_steps_waiting_on_it(future):
    """
    They land no later than before.
    """
    first, second, third, alone = (
        position_of(future, number) for number in (1, 2, 3, 4)
    )
    moved = future.landing_days_with(landed=frozenset({first}))
    assert set(moved) == {second, third}
    assert (moved[second] <= future.landing_days[second]).all()
    assert (moved[second] < future.landing_days[second]).any()


# %% by when


def test_nine_of_ten_runs_take_at_least_as_long_as_half_of_them(future):
    """
    The named day is the first by whose end the share of runs is done.
    """
    forecast = CompletionForecast(future=future, positions=(position_of(future, 1),))
    half, most = (forecast.done_by(share=share) for share in RunShare)
    assert half <= most
    assert forecast.share_done_by(day=most) >= RunShare.NINE_OF_TEN
    assert forecast.share_done_by(day=most - ONE_DAY) < RunShare.NINE_OF_TEN


def test_a_plan_is_named_by_its_id_and_an_item_by_both(future):
    """
    A plan stands for each of its open steps.
    """
    whole = CompletionForecast.of_named_work(future=future, names=(PLAN_UNDER_TEST_ID,))
    one = CompletionForecast.of_named_work(
        future=future, names=(f"{PLAN_UNDER_TEST_ID}/alone",)
    )
    assert len(whole.steps) == 4
    assert one.positions == (position_of(future, 4),)


def test_work_nobody_knows_is_refused(future):
    """
    Rather than reported as done.
    """
    with pytest.raises(NothingLeftToForecast) as refusal:
        CompletionForecast.of_named_work(future=future, names=("no-such-plan",))
    assert refusal.value.names == ("no-such-plan",)


def test_the_chain_that_decides_the_end_runs_from_what_is_waited_on(future):
    """
    The third step waits on the second, which waits on the first.
    """
    forecast = CompletionForecast.of_named_work(
        future=future, names=(PLAN_UNDER_TEST_ID,)
    )
    assert [step.pull_request.number for step in forecast.deciding_chain.steps] == [
        1,
        2,
        3,
    ]


# %% earlier forecasts


def statement_on(step: WorkStep, *, done_by) -> DoneByStatement:
    """
    :return: A forecast made on the forecast day that one step is done by a day.
    """
    return DoneByStatement(made_on=FORECAST_DAY, done_by=done_by, steps=(step,))


def test_a_forecast_is_judged_once_its_day_has_passed(history):
    """
    The step merged two days after the forecast: a statement naming that day came true,
    one naming the day before did not, and one naming a later day is not decided.
    """
    merged_on = FORECAST_DAY + 2 * ONE_DAY
    known_later = work_history(
        *history.plan_history.manifests,
        pull_requests=[
            pull_request(1, opened_on=OPENED_ON, merged_on=merged_on),
            *daily_merges(),
        ],
        last_day=merged_on + ONE_DAY,
    )
    work = known_later.work_on(day=FORECAST_DAY)
    step = work.steps[work.positions_by_pull_request[1]]
    record = TrackRecord.before(
        day=merged_on + ONE_DAY,
        statements=[
            statement_on(step, done_by=merged_on - ONE_DAY),
            statement_on(step, done_by=merged_on),
            statement_on(step, done_by=merged_on + ONE_DAY),
        ],
        history=known_later,
    )
    assert (record.true_count, record.decided_count) == (1, 2)


@pytest.mark.parametrize(
    ("true_count", "decided_count", "is_honest"),
    [(9, 9, False), (8, 10, True), (7, 10, False)],
)
def test_too_few_or_too_many_wrong_forecasts_are_no_honest_record(
    true_count, decided_count, is_honest
):
    """
    At least ten have to be decided, and 8 of 10 have to have come true.
    """
    record = TrackRecord(true_count=true_count, decided_count=decided_count)
    assert record.is_honest is is_honest


def test_the_replayed_forecasts_are_those_of_earlier_days(history):
    """
    Every one names a day before the one looked at from.
    """
    forecaster = Forecaster(history=history, day_count=10, run_count=50)
    record = forecaster.track_record_on(day=FORECAST_DAY)
    assert record.decided_count <= sum(
        len(forecaster.statements_on_steps(day=FORECAST_DAY - days * ONE_DAY))
        for days in range(1, 28, 2)
        if (FORECAST_DAY - FIRST_DAY).days - days > history.fewest_day_count
    )


# %% what to review next


def test_the_pull_request_most_work_waits_on_is_reviewed_first(future):
    """
    The second of the chain can be read only once the first is; then nothing waits.
    """
    gains = ReviewOrder(future=future).pick(count=4)
    assert [gain.step.pull_request.number for gain in gains[:2]] == [1, 2]
    assert [len(gain.waiting_steps) for gain in gains] == [2, 1, 0, 0]
    assert gains[0].days_saved > gains[1].days_saved > 0
    assert [gain.days_saved for gain in gains[2:]] == [0, 0]


# %% the words


@pytest.fixture
def forecast(future) -> CompletionForecast:
    """
    The forecast of the lone pull request.
    """
    return CompletionForecast(future=future, positions=(position_of(future, 4),))


def test_a_date_is_withheld_when_earlier_ones_were_wrong(forecast):
    """
    No line of the report names a day.
    """
    report = ForecastReport(
        names=("alone",),
        forecast=forecast,
        track_record=TrackRecord(true_count=1, decided_count=20),
        target_day=FORECAST_DAY,
    )
    named_days = [forecast.done_by(share=share).isoformat() for share in RunShare] + [
        FORECAST_DAY.isoformat()
    ]
    assert not any(day in line for day in named_days for line in report.lines)


def test_an_honest_forecast_names_both_days_and_judges_the_target(forecast):
    """
    A target on the 9-of-10 day is on track.
    """
    safe_day = forecast.done_by(share=RunShare.NINE_OF_TEN)
    report = ForecastReport(
        names=("alone",),
        forecast=forecast,
        track_record=TrackRecord(true_count=19, decided_count=20),
        target_day=safe_day,
    )
    text = "\n".join(report.lines)
    assert forecast.done_by(share=RunShare.HALF).isoformat() in text
    assert f"Target {safe_day}: on track" in text


def test_a_review_line_says_what_waits_and_what_it_costs(future):
    """
    The first of the chain has two steps waiting on it.
    """
    gain = ReviewOrder(future=future).pick(count=1)[0]
    line = ReviewReport(gain=gain).line
    assert line.startswith("#1 Pull request 1: 100 lines; 2 steps wait on it")


def test_one_waiting_step_is_written_in_the_singular(future):
    """
    Once the first of the chain is picked, only the third waits on the second.
    """
    gain = ReviewOrder(future=future).pick(count=2)[1]
    assert "; 1 step waits on it and lands " in ReviewReport(gain=gain).line


# %% what the commands refuse


@pytest.mark.parametrize("count", ["0", "-1"])
def test_printing_no_pull_request_is_refused(count):
    """
    Before anything is read.
    """
    with pytest.raises(ValidationError):
        plan_app(["review-next", "--count", count], exit_on_error=False)


@pytest.mark.parametrize("is_recorded", [True, False])
def test_a_repository_github_refuses_is_not_readable(is_recorded, tmp_path):
    """
    A recorded client refuses every path it holds no answer for.
    """
    answers = {f"/{REPOSITORY.api_path}": {}} if is_recorded else {}
    checkout = CheckoutHistory(
        project_root=tmp_path,
        repository=REPOSITORY,
        client=RecordedGitHubClient(responses=answers),
    )
    assert checkout.is_readable() is is_recorded


def test_one_unknown_name_among_known_ones_is_refused(future):
    """
    Only the unknown one is named.
    """
    with pytest.raises(NothingLeftToForecast) as refusal:
        CompletionForecast.of_named_work(
            future=future, names=(PLAN_UNDER_TEST_ID, "no-such-plan")
        )
    assert refusal.value.names == ("no-such-plan",)
