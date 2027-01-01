"""
How far a build of the plan site is: one class tells it, the terminal and the page read
it.
"""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import TracebackType
from typing import Self

from basstler.json_model import ValidatedJSONModel
from basstler.plan.dependencies import PlanReference
from basstler.recommender.observations import RepositoryListing
from basstler.regular_expression import (
    CharacterSet,
    DoubleQuoted,
    RegularExpression,
    Separator,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which a build in a process of its own tells its server through.
"""

# %% what is told


class BuildStep(StrEnum):
    """
    The steps of building the site, in order.
    """

    READ_POLICY = "Reading your priority policy"
    LIST_REPOSITORIES = "Listing the repositories"
    FETCH_PLANS = "Fetching the repositories' plans"
    READ_PULL_REQUESTS = "Reading the plans' pull requests"
    WRITE_PLAN_PAGES = "Writing the plans' pages"
    RANK_WORK = "Ranking the work"
    WRITE_HUB_PAGE = "Writing the hub page"


class StepProgress(ValidatedJSONModel):
    """
    How far one step is.
    """

    description: str
    """
    What the step does.
    """

    done_count: int = 0
    """
    How many things it is through with.
    """

    total_count: int | None = None
    """
    How many there are, ``None`` where nobody knows before the end.
    """

    seconds: float | None = None
    """
    How long it took, ``None`` while it runs.
    """

    @property
    def is_running(self) -> bool:
        """
        Whether the step has not ended.
        """
        return self.seconds is None

    @property
    def measure(self) -> str:
        """
        How far it is and how long it took, empty while there is nothing to say.
        """
        if self.total_count is not None:
            count = f"{self.done_count} of {self.total_count}"
        else:
            count = f"{self.done_count} found" if self.done_count else ""
        seconds = "" if self.seconds is None else f"{self.seconds:.1f} s"
        return ", ".join(part for part in (count, seconds) if part)


class AnswerPart(StrEnum):
    """
    The named parts of :data:`GITHUB_ANSWER`.
    """

    MESSAGE = "message"


GITHUB_ANSWER = RegularExpression.sequence(
    "{",
    Separator.WHITESPACE.zero_or_more(),
    DoubleQuoted(AnswerPart.MESSAGE),
    Separator.WHITESPACE.zero_or_more(),
    ":",
    Separator.WHITESPACE.zero_or_more(),
    '"',
    CharacterSet.any_except('"').one_or_more().captured_as(group=AnswerPart.MESSAGE),
).compiled()
"""
The document GitHub refuses a request with, up to the end of its message.
"""


class UnreadSource(ValidatedJSONModel):
    """
    Something a build could not read and went on without.
    """

    name: str
    """
    What it is, such as a repository's full name.
    """

    reason: str
    """
    Why, on one line.
    """

    @property
    def sentence(self) -> str:
        """
        The line that names it.
        """
        return f"{self.name} could not be read: {self.first_sentence}"

    @property
    def first_sentence(self) -> str:
        """
        The first sentence of :attr:`reason`, in words where GitHub gave a document.
        """
        words = self.reason
        answer = GITHUB_ANSWER.search(words)
        if answer is not None:
            words = f"{words[: answer.start()]}{answer[AnswerPart.MESSAGE]}"
        sentence, end, _ = words.partition(". ")
        return f"{sentence}{end.strip()}"

    @property
    def repository_name(self) -> str:
        """
        The repository it is of, :attr:`name` itself where it names none.
        """
        name = self.name
        for listing in RepositoryListing:
            name = name.removeprefix(f"{listing} ")
        return name.partition(PlanReference.repository_separator)[0]


class BuildProgress(ValidatedJSONModel):
    """
    How far a build is.
    """

    steps: tuple[StepProgress, ...] = ()
    """
    The steps begun so far, in order.
    """

    unread_sources: tuple[UnreadSource, ...] = ()
    """
    What could not be read so far, each once.
    """

    lacks_connection: bool = False
    """
    Whether the build ended because something it needs could not be reached.
    """

    @property
    def running_step(self) -> StepProgress | None:
        """
        The step that runs, ``None`` before the first and between two of them.
        """
        if not self.steps or not self.steps[-1].is_running:
            return None
        return self.steps[-1]

    @property
    def unread_summary(self) -> str:
        """
        The line that says how many repositories could not be read.
        """
        count = len({source.repository_name for source in self.unread_sources})
        noun = "repository" if count == 1 else "repositories"
        return f"{count} {noun} could not be read"


# %% who reads it


class ProgressReader(ABC):
    """
    Shows somebody how far a build is.
    """

    @abstractmethod
    def show(self, *, progress: BuildProgress) -> None:
        """
        :param progress: How far the build is now.
        """


class BuildProgressReader(ProgressReader, ABC):
    """
    Follows one build after another.
    """

    @abstractmethod
    def finish(self, *, failure: str | None) -> None:
        """
        Take the build followed so far as ended.

        :param failure: Why it failed, ``None`` when it succeeded.
        """


@dataclass(kw_only=True)
class LatestProgress(BuildProgressReader):
    """
    Keeps how far the build followed last is, for a page that asks.
    """

    progress: BuildProgress = field(default_factory=BuildProgress)
    """
    How far it is.
    """

    def show(self, *, progress: BuildProgress) -> None:
        self.progress = progress

    def finish(self, *, failure: str | None) -> None:
        self.progress = replace(self.progress, steps=())


@dataclass(frozen=True, kw_only=True)
class ProgressLines(ProgressReader):
    """
    Prints each state on a line of its own, for the process that started this one.
    """

    opening: str = "basstler build progress: "
    """
    What tells such a line from every other one.
    """

    def show(self, *, progress: BuildProgress) -> None:
        logger.info(f"{self.opening}{json.dumps(progress.to_json())}")

    def last_progress_in(self, *, output: str) -> BuildProgress | None:
        """
        :param output: Everything another process printed.
        :return: The last state it holds, ``None`` when it holds none.
        """
        last_line = next(
            (
                line
                for line in reversed(output.splitlines())
                if line.startswith(self.opening)
            ),
            None,
        )
        return None if last_line is None else self.progress_in(line=last_line)

    def progress_in(self, *, line: str) -> BuildProgress | None:
        """
        :param line: A line another process printed.
        :return: The state it holds, ``None`` when it is another line.
        """
        if not line.startswith(self.opening):
            return None
        return BuildProgress.from_json(data=json.loads(line.removeprefix(self.opening)))


# %% who tells it


@dataclass(kw_only=True)
class ProgressTeller:
    """
    Tells every reader how far a build is, each time it gets further.
    """

    readers: tuple[ProgressReader, ...] = ()
    """
    Who is told, nobody by default.
    """

    clock: Callable[[], float] = time.monotonic
    """
    Tells the seconds since some moment.
    """

    progress: BuildProgress = field(default_factory=BuildProgress, init=False)
    """
    How far the build is.
    """

    step_began_at: float = field(default=0.0, init=False)
    """
    When the last step began, as :attr:`clock` tells it.
    """

    def begin(self, *, step: StrEnum, total_count: int | None = None) -> None:
        """
        Take the step before as ended and begin another.

        :param step: The step, whose value says what it does.
        :param total_count: How many things it goes through, ``None`` where nobody
            knows.
        """
        self.end()
        self.step_began_at = self.clock()
        begun = StepProgress(description=step.value, total_count=total_count)
        self._tell(progress=replace(self.progress, steps=(*self.progress.steps, begun)))

    def expect(self, *, count: int) -> None:
        """
        :param count: How many more things the running step turned out to go through.
        """
        self._change_running_step(
            change=lambda step: replace(
                step, total_count=(step.total_count or 0) + count
            )
        )

    def advance(self, *, count: int = 1) -> None:
        """
        :param count: How many more things the running step is through with.
        """
        self._change_running_step(
            change=lambda step: replace(step, done_count=step.done_count + count)
        )

    def end(self) -> None:
        """
        Take the running step as ended, if one runs.
        """
        seconds = self.clock() - self.step_began_at
        self._change_running_step(change=lambda step: replace(step, seconds=seconds))

    def name_unread(self, *, name: str, reason: str) -> None:
        """
        :param name: What could not be read; named twice, it is told once.
        :param reason: Why, of which only the first line is told.
        """
        unread = self.progress.unread_sources
        if any(source.name == name for source in unread):
            return
        first_line, *_ = reason.strip().splitlines() or [""]
        source = UnreadSource(name=name, reason=first_line)
        self._tell(progress=replace(self.progress, unread_sources=(*unread, source)))

    def __enter__(self) -> Self:
        """
        :return: This, to tell how a build is going in the block.
        """
        return self

    def __exit__(
        self,
        error_type: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """
        Tell when the block ended for lack of a connection.

        :return:``False``, so the error still reaches the caller.
        """
        if isinstance(error, ConnectionError):
            self._tell(progress=replace(self.progress, lacks_connection=True))
        return False

    def _change_running_step(
        self, *, change: Callable[[StepProgress], StepProgress]
    ) -> None:
        """
        :param change: Makes the running step's next state; not called when none runs.
        """
        running = self.progress.running_step
        if running is None:
            return
        steps = (*self.progress.steps[:-1], change(running))
        self._tell(progress=replace(self.progress, steps=steps))

    def _tell(self, *, progress: BuildProgress) -> None:
        """
        :param progress: How far the build is now.
        """
        self.progress = progress
        for reader in self.readers:
            reader.show(progress=progress)
