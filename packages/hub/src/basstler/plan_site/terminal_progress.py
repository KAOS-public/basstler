"""
Showing how far a build of the plan site is in the terminal that serves it.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, field
from typing import Self, TextIO

from rich.console import Console
from rich.progress import BarColumn, Progress, TaskID, TextColumn

from basstler.plan_site.build_progress import (
    BuildProgress,
    BuildProgressReader,
    StepProgress,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which prints every line that is no bar.
"""


@dataclass(kw_only=True)
class TerminalProgress(BuildProgressReader):
    """
    Gives each step one line, and names what could not be read and why a build failed.
    """

    named_source_count: int = field(default=0, init=False)
    """
    How many unread sources of the build were named.
    """

    @classmethod
    def for_stream(cls, *, stream: TextIO) -> TerminalProgress:
        """
        :param stream: Where the command prints.
        :return: Bars for a terminal, plain lines for anything else.
        """
        if stream.isatty():
            return StepBars(console=Console(file=stream))
        return StepLines()

    def __enter__(self) -> Self:
        """
        Show nothing before the first step.
        """
        return self

    def __exit__(self, *_: object) -> None:
        """
        Leave the terminal as it was found, also in the middle of a build.
        """
        self.close()

    def show(self, *, progress: BuildProgress) -> None:
        for source in progress.unread_sources[self.named_source_count :]:
            logger.warning(source.sentence)
        self.named_source_count = len(progress.unread_sources)
        for position, step in enumerate(progress.steps):
            self.show_step(position=position, step=step)

    def finish(self, *, failure: str | None) -> None:
        self.close()
        self.named_source_count = 0
        if failure is not None:
            logger.warning(failure)

    @abstractmethod
    def show_step(self, *, position: int, step: StepProgress) -> None:
        """
        :param position: The step's position among those of the build.
        :param step: How far it is, which may be what was shown before.
        """

    @abstractmethod
    def close(self) -> None:
        """
        Forget the steps shown, so that the next build starts anew.
        """


@dataclass(kw_only=True)
class StepLines(TerminalProgress):
    """
    Prints a plain line when a step ends.
    """

    printed_count: int = field(default=0, init=False)
    """
    How many steps of the build were printed.
    """

    def show_step(self, *, position: int, step: StepProgress) -> None:
        if step.is_running or position < self.printed_count:
            return
        self.printed_count += 1
        logger.info(f"{step.description}: {step.measure}")

    def close(self) -> None:
        self.printed_count = 0


@dataclass(kw_only=True)
class StepBars(TerminalProgress):
    """
    Draws a bar for each step, which moves while the step runs.
    """

    console: Console
    """
    The terminal.
    """

    bars: Progress | None = field(default=None, init=False)
    """
    The bars of the build, ``None`` before its first step.
    """

    def show_step(self, *, position: int, step: StepProgress) -> None:
        if self.bars is None:
            self.bars = Progress(
                TextColumn("{task.description}", markup=False),
                BarColumn(),
                TextColumn("{task.fields[measure]}", markup=False),
                console=self.console,
            )
            self.bars.start()
        if position == len(self.bars.tasks):
            self.bars.add_task(step.description, total=None, measure="")
        # A step nobody could count is whole once it ended.
        total = step.total_count or (None if step.is_running else 1)
        self.bars.update(
            TaskID(position),
            total=total,
            completed=step.done_count if step.is_running else total,
            measure=step.measure,
        )

    def close(self) -> None:
        if self.bars is not None:
            self.bars.stop()
        self.bars = None
