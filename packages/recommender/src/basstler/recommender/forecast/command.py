"""
The ``basstler plan`` commands: when plans are done, and which open pull request to
review next.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter, validators

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.client import GitHubClient, GitHubRestClient
from basstler.github.repository import Repository
from basstler.github.repository_option import RepositoryOption
from basstler.plan.item_bootstrap.documents import ProjectCheckout
from basstler.recommender.forecast.completion import CompletionForecast, RunShare
from basstler.recommender.forecast.exceptions import NothingLeftToForecast
from basstler.recommender.forecast.pace import ONE_DAY, WorkHistory
from basstler.recommender.forecast.plan_history import (
    PlanHistory,
    SavedManifestReader,
)
from basstler.recommender.forecast.pull_request_history import PullRequestHistory
from basstler.recommender.forecast.review_order import (
    PLAYED_DAY_COUNT,
    ReviewGain,
    ReviewOrder,
)
from basstler.recommender.forecast.track_record import Forecaster, TrackRecord
from basstler.shell_configuration import FetchedBranchReference
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% exit statuses


class PlanForecastExitCode(ExitCode):
    """
    What a ``basstler plan`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command printed what was asked for.
    """

    FORECAST_WITHHELD = 1
    """
    Earlier forecasts did not come true often enough for a new one to be printed.
    """

    REPOSITORY_UNREADABLE = 3
    """
    GitHub does not let this session read the repository.
    """

    UNKNOWN_WORK = 4
    """
    A name given is no plan or item with open work.
    """


# %% what the commands read


@dataclass(frozen=True, kw_only=True)
class CheckoutHistory:
    """
    Reads the history a checkout's notes branch and its repository hold.
    """

    project_root: Path
    """
    The checkout.
    """

    repository: Repository
    """
    The repository whose work is forecast.
    """

    client: GitHubClient = field(default_factory=GitHubRestClient)
    """
    The client its pull requests are read with.
    """

    @classmethod
    def of_working_directory(cls, *, repository: Repository | None) -> CheckoutHistory:
        """
        :param repository: The repository to forecast, ``None`` for the one the checkout
            was cloned from.
        :return: The history of the current directory's checkout.
        """
        project_root = Path.cwd()
        return cls(
            project_root=project_root,
            repository=repository
            or Repository.from_configured_remote(
                git=GitCommandRunner(working_directory=project_root)
            ),
        )

    def is_readable(self) -> bool:
        """
        Print why when it is not.

        :return: Whether GitHub answers for the repository.
        """
        failure = self.client.attempt_get(path=f"/{self.repository.api_path}").failure
        if failure is None:
            return True
        logger.error(
            f"{self.repository.full_name} cannot be read. Check its name, and that "
            f"this session's GitHub token may read it.\n{failure.error_message()}"
        )
        return False

    @staticmethod
    def forecast_day() -> date:
        """
        :return: The day whose first moment is the next to come, so that everything up
            to now is known; the running day counts as a past one.
        """
        return datetime.now(tz=UTC).date() + ONE_DAY

    def read(self, *, counts_lines: bool = False) -> WorkHistory:
        """
        :param counts_lines: Whether the lines of each open pull request are read, one
            request each.
        :raises NotesBranchUnavailableError: If the notes branch cannot be fetched.
        :return: The work on every day up to :meth:`forecast_day`.
        """
        ProjectCheckout(project_root=self.project_root).fetch_notes_branch()
        pull_requests = PullRequestHistory.read(
            client=self.client, repository=self.repository
        )
        if counts_lines:
            pull_requests = pull_requests.with_open_lines_counted(
                client=self.client, repository=self.repository
            )
        return WorkHistory(
            plan_history=PlanHistory(
                repository=self.repository,
                manifests=SavedManifestReader(
                    git=GitCommandRunner(working_directory=self.project_root),
                    notes_reference=FetchedBranchReference.PERSONAL_NOTES,
                ).read(),
                last_day=self.forecast_day(),
            ),
            pull_requests=pull_requests,
        )


# %% what the commands say


@dataclass(frozen=True, kw_only=True)
class ForecastReport:
    """
    A forecast of named work in plain words, with no date when earlier ones were wrong.
    """

    names: tuple[str, ...]
    """
    What was asked for.
    """

    forecast: CompletionForecast
    """
    When it is done.
    """

    track_record: TrackRecord
    """
    How earlier forecasts did.
    """

    target_day: date | None = None
    """
    The day it should be done by, ``None`` when none was given.
    """

    @property
    def lines(self) -> list[str]:
        """
        The report, line by line.
        """
        heading = f"{', '.join(self.names)}: {len(self.forecast.steps)} open steps."
        if not self.track_record.is_honest:
            return [heading, self._withheld_line, self._deciding_line]
        return [
            heading,
            f"Done in half of the runs {self._day_text(share=RunShare.HALF)}, in 9 of "
            f"10 {self._day_text(share=RunShare.NINE_OF_TEN)}.",
            *self._target_lines,
            self._deciding_line,
            f"Of {self.track_record.decided_count} earlier 9-of-10 dates that have "
            f"passed, {self.track_record.true_count} came true.",
        ]

    @property
    def _withheld_line(self) -> str:
        """
        Why no date is printed.
        """
        if not self.track_record.has_enough_decided:
            return (
                f"No date: only {self.track_record.decided_count} earlier forecasts "
                "can be checked yet, too few to trust a new one."
            )
        return (
            f"No date: of {self.track_record.decided_count} earlier 9-of-10 dates that "
            f"have passed, only {self.track_record.true_count} came true. The pace has "
            "changed, so a date would be a guess."
        )

    @property
    def _target_lines(self) -> list[str]:
        """
        Whether the target day holds, no line without one.
        """
        if self.target_day is None:
            return []
        share = self.forecast.share_done_by(day=self.target_day)
        if share >= RunShare.NINE_OF_TEN:
            verdict = "on track"
        elif share >= RunShare.HALF:
            verdict = "at risk"
        else:
            verdict = "late"
        return [f"Target {self.target_day}: {verdict}, met in {share:.0%} of the runs."]

    @property
    def _deciding_line(self) -> str:
        """
        Which steps decide the end.
        """
        chain = self.forecast.deciding_chain
        return (
            f"What decides it: {' -> '.join(step.name for step in chain.steps)} "
            f"(last to land in {chain.run_share:.0%} of the runs)."
        )

    def _day_text(self, *, share: RunShare) -> str:
        """
        :return: The day the work is done in that share of the runs.
        """
        day = self.forecast.done_by(share=share)
        if day is None:
            return f"not within {self.forecast.future.day_count} days"
        return f"by {day}"


@dataclass(frozen=True, kw_only=True)
class ReviewReport:
    """
    Why one pull request is worth reviewing next, in one plain line.
    """

    gain: ReviewGain
    """
    What merging it does for the rest.
    """

    @property
    def line(self) -> str:
        """
        The pull request, what waits on it and what reading it costs.
        """
        pull_request = self.gain.step.pull_request
        size = f"{self.gain.changed_line_count} lines"
        subject = f"#{pull_request.number} {pull_request.title}"
        waiting_count = len(self.gain.waiting_steps)
        if not waiting_count:
            return f"{subject}: {size}, and nothing waits on it."
        saved = f"{self.gain.days_saved:.1f} days earlier"
        if waiting_count == 1:
            return f"{subject}: {size}; 1 step waits on it and lands {saved}."
        return (
            f"{subject}: {size}; {waiting_count} steps wait on it and land {saved} "
            "added together."
        )


# %% the commands

plan_app = App(
    name="plan",
    help="Forecast when plans are done, and pick the pull request to review next.",
)
"""
The ``plan`` command group.
"""


@plan_app.command(name="forecast")
def forecast_work(
    names: Annotated[tuple[str, ...], Parameter(negative=())],
    *,
    target: date | None = None,
    repository: RepositoryOption = None,
) -> PlanForecastExitCode:
    """
    Print by when plans or items are done in half of the runs and in 9 of 10, and what
    decides it; no date when the forecasts of the last weeks were wrong too often.

    :param names: Each a ``<plan-id>`` or a ``<plan-id>/<item-id>``, such as the targets
        of a goal; done means all of them.
    :param target: The day it should be done by.
    :param repository: The repository the work lands in, by default the one the checkout
        was cloned from.
    :raises HistoryTooShort: If the plans are too young to forecast from.
    """
    checkout = CheckoutHistory.of_working_directory(repository=repository)
    if not checkout.is_readable():
        return PlanForecastExitCode.REPOSITORY_UNREADABLE
    day = checkout.forecast_day()
    forecaster = Forecaster(history=checkout.read())
    known_names = forecaster.history.work_on(day=day).positions_by_name
    unknown = tuple(name for name in names if name not in known_names)
    if unknown:
        logger.error(NothingLeftToForecast(names=unknown))
        return PlanForecastExitCode.UNKNOWN_WORK
    report = ForecastReport(
        names=names,
        forecast=CompletionForecast.of_named_work(
            future=forecaster.future_from(day=day), names=names
        ),
        track_record=forecaster.track_record_on(day=day),
        target_day=target,
    )
    for line in report.lines:
        logger.info(line)
    if not report.track_record.is_honest:
        return PlanForecastExitCode.FORECAST_WITHHELD
    return PlanForecastExitCode.SUCCESS


@plan_app.command(name="review-next")
def review_next(
    *,
    count: Annotated[int, Parameter(validator=validators.Number(gte=1))] = 5,
    repository: RepositoryOption = None,
) -> PlanForecastExitCode:
    """
    Print the open pull requests to review first: those that let the most waiting work
    land earlier for each line read.

    :param count: How many to print, at least one.
    :param repository: The repository they are open on, by default the one the checkout
        was cloned from.
    :raises HistoryTooShort: If the plans are too young to forecast from.
    """
    checkout = CheckoutHistory.of_working_directory(repository=repository)
    if not checkout.is_readable():
        return PlanForecastExitCode.REPOSITORY_UNREADABLE
    day = checkout.forecast_day()
    forecaster = Forecaster(
        history=checkout.read(counts_lines=True),
        day_count=PLAYED_DAY_COUNT,
    )
    gains = ReviewOrder(future=forecaster.future_from(day=day)).pick(count=count)
    for rank, gain in enumerate(gains, start=1):
        logger.info(f"{rank}. {ReviewReport(gain=gain).line}")
    return PlanForecastExitCode.SUCCESS


if __name__ == "__main__":
    plan_app()
