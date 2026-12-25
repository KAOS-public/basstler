"""
The log behind a check a pull request did not pass, and the excerpt of it a report
quotes.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum, StrEnum

from basstler.class_property import classproperty
from basstler.github.pull_request_models import (
    CheckResult,
    CheckStatus,
)
from basstler.github.repository import MAXIMUM_ANNOTATIONS_PER_PAGE, Repository
from basstler.github.rest_models import CheckRunAnnotation
from basstler.github.states import CheckOutcome
from basstler.markdown_code_block import MAXIMUM_FENCE_LENGTH
from basstler.regular_expression import (
    Anchor,
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)
from basstler.upstream_reviews.clients import (
    JobOutputReader,
)

# %% the log behind a failed check


class LogFormatting(Enum):
    """
    What gets written around a log line's text that does not survive being quoted.
    """

    TERMINAL_ESCAPE = RegularExpression.sequence(
        "\x1b[",
        CharacterSet.any_of(CharacterRange.ASCII_DIGIT, ";").zero_or_more(),
        CharacterRange.ASCII_LETTER,
    ).compiled()
    r"""
    The colour a test runner writes around its own output.

    >>> LogFormatting.TERMINAL_ESCAPE.value.findall("\x1b[31;1mFAILED\x1b[0m")
    ['\x1b[31;1m', '\x1b[0m']
    """

    TIMESTAMP = RegularExpression.sequence(
        Anchor.LINE_START,
        CharacterClass.NON_WHITESPACE.one_or_more(),
        "Z ",
    ).compiled()
    """
    The timestamp a runner writes in front of every line it records.

    >>> LogFormatting.TIMESTAMP.value.findall("2026-11-23T00:11:26.1Z FAILED")
    ['2026-11-23T00:11:26.1Z ']
    """

    @classmethod
    def remove_from(cls, *, line: str) -> str:
        """
        :param line: One line of a job log.
        :return: The line's text alone.
        """
        for formatting in cls:
            line = formatting.value.sub("", line)
        return line


class LogMarker(StrEnum):
    """
    The lines in a runner's log that say where a failure is described.
    """

    PYTEST_SUMMARY = "short test summary info"
    """
    Opens pytest's own list of what failed, which is the answer wherever there is one.
    """

    COMMAND_GROUP = "##[group]Run "
    """
    Opens what a step prints by naming the command or action it runs.
    """

    ERROR_ANNOTATION = "##[error]"
    """
    Marks a line the runner itself flagged.
    """

    EXIT_CODE_ANNOTATION = f"{ERROR_ANNOTATION}Process completed with exit code"
    """
    Flags the end of a failed command by its exit code alone; what went wrong is in the
    lines the command printed above it.
    """


# %% what each failed step printed


@dataclass(frozen=True, kw_only=True)
class SharedLimit:
    """
    How much several parts may take up together.
    """

    maximum: int
    """
    The most they may take up.
    """

    def shares(self, *, sizes: Sequence[int]) -> list[int]:
        """
        Divide :attr:`maximum` evenly, a part smaller than its share leaving the rest of
        it to the others.

        >>> SharedLimit(maximum=40).shares(sizes=[5, 100, 30])
        [5, 18, 17]

        :param sizes: How large each part is.
        :return: How much of each part there is room for, in the same order.
        """
        shares = [0] * len(sizes)
        room = self.maximum
        smallest_first = sorted(range(len(sizes)), key=sizes.__getitem__)
        for shared_count, part in enumerate(smallest_first):
            shares[part] = min(sizes[part], room // (len(sizes) - shared_count))
            room -= shares[part]
        return shares


@dataclass(frozen=True, kw_only=True)
class FailedStep:
    """
    What a job printed up to where one of its steps failed.
    """

    lines: list[str]
    """
    What the step printed, or only the errors flagged where the log does not say which
    step failed.
    """

    @classmethod
    def all_in(cls, *, lines: list[str]) -> list[FailedStep]:
        """
        :param lines: The lines of a failed job's log.
        :return: Its failed steps, in order: each that ended with an exit code, the
            errors flagged between them, and what follows them when the runner flagged
            an error there or none did.
        """
        steps = []
        printed = []
        for line in lines:
            printed.append(line)
            if LogMarker.EXIT_CODE_ANNOTATION in line:
                steps.extend(cls.ended_by_exit_code(lines=printed))
                printed = []
        if not steps or any(LogMarker.ERROR_ANNOTATION in line for line in printed):
            steps.append(cls(lines=printed))
        return steps

    @classmethod
    def ended_by_exit_code(cls, *, lines: list[str]) -> list[FailedStep]:
        """
        :param lines: What a job printed up to where a step ended with an exit code.
        :return: That step, after the errors flagged in the steps before it, which may
            have failed or passed.
        """
        start = max(
            (
                index
                for index, line in enumerate(lines)
                if line.startswith(LogMarker.COMMAND_GROUP)
            ),
            default=0,
        )
        flagged = [line for line in lines[:start] if LogMarker.ERROR_ANNOTATION in line]
        earlier_steps = [cls(lines=flagged)] if flagged else []
        return [*earlier_steps, cls(lines=lines[start:])]

    @property
    def test_summary(self) -> list[str]:
        """
        Pytest's summary, up to where the runner flagged the failure, empty where pytest
        wrote none.
        """
        summary = self._from_marker(marker=LogMarker.PYTEST_SUMMARY)
        for index, line in enumerate(summary):
            if LogMarker.ERROR_ANNOTATION in line:
                return summary[: index + 1]
        return summary

    @property
    def explained_errors(self) -> list[str]:
        """
        The lines the runner flagged, empty where they say no more than an exit code.
        """
        annotations = [
            line for line in self.lines if LogMarker.ERROR_ANNOTATION in line
        ]
        if all(LogMarker.EXIT_CODE_ANNOTATION in line for line in annotations):
            return []
        return annotations

    @property
    def standout_lines(self) -> list[str]:
        """
        The lines written to say what went wrong, empty where there are none.
        """
        return self.test_summary or self.explained_errors

    @property
    def telling_lines(self) -> list[str]:
        """
        The lines worth quoting: the :attr:`standout_lines`, else everything printed.
        """
        return self.standout_lines or self.lines

    def excerpt(self, *, line_count: int) -> list[str]:
        """
        :param line_count: How many lines to keep, at most as many as there are
            :attr:`telling_lines`.
        :return: The first of the :attr:`standout_lines`, else the last printed.
        """
        if self.standout_lines:
            return self.standout_lines[:line_count]
        return self.lines[len(self.lines) - line_count :]

    def _from_marker(self, *, marker: LogMarker) -> list[str]:
        """
        :param marker: What opens the part worth keeping.
        :return: That line and everything after it, empty where it never appears.
        """
        for index, line in enumerate(self.lines):
            if marker in line:
                return self.lines[index:]
        return []


# %% the job behind a failed check


@dataclass(frozen=True, kw_only=True)
class FailedJob:
    """
    The Actions job behind a check that did not pass.
    """

    identifier: int
    """
    The job's own number, which is what a log read asks for.
    """

    @classproperty
    def identifier_group(cls) -> str:
        """
        What the job's number is called inside :attr:`link_pattern`.
        """
        return "identifier"

    @classproperty
    def link_pattern(cls) -> re.Pattern[str]:
        """
        Where a check's own output link carries the job that produced it.

        >>> pattern = FailedJob.link_pattern
        >>> link = pattern.search("https://github.com/o/r/actions/runs/123/job/456")
        >>> link[FailedJob.identifier_group]
        '456'
        """
        digits = CharacterSet.any_of(CharacterRange.ASCII_DIGIT).one_or_more()
        return RegularExpression.sequence(
            "/actions/runs/",
            digits,
            "/job/",
            digits.captured_as(group=cls.identifier_group),
        ).compiled()

    @classmethod
    def behind(cls, *, result: CheckResult) -> FailedJob | None:
        """
        Find the job a check's output link points at.

        A commit's checks also include statuses posted by services that are not Actions at all,
        and those link somewhere with no job behind them.

        :param result: The check to locate.
        :return: The job, or ``None`` where the link names none.
        """
        match = cls.link_pattern.search(result.target_url)
        if match is None:
            return None
        return cls(identifier=int(match.group(cls.identifier_group)))


class FailureLogSource(StrEnum):
    """
    What a failed job's excerpt was read from, as the report names it.
    """

    JOB_LOG = "its log"
    """
    The job's own log, which this credential may read.
    """

    CHECK_ANNOTATIONS = "its check run's annotations; its log is not readable here"
    """
    The lines the job's check run flagged, read where its log is refused.
    """

    NOTHING_READABLE = "nothing: neither its log nor its annotations are readable here"
    """
    Neither could be read, so only the check's own link is left.
    """

    @property
    def note(self) -> str:
        """:return: The line a report puts above a failure read from this source."""
        return f"_Read from {self}._"


@dataclass(frozen=True, kw_only=True)
class FailureLog:
    """
    The part of what a failed job left behind that says what went wrong.
    """

    check_name: str
    """
    The check whose job this came from.
    """

    lines: list[str]
    """
    The excerpt, oldest line first, with the runner's timestamps taken off.
    """

    source: FailureLogSource = FailureLogSource.JOB_LOG
    """
    What the excerpt was read from.
    """

    omitted_line_count: int = 0
    """
    How many lines worth quoting the excerpt leaves out.
    """

    omits_unread_annotations: bool = False
    """
    Whether the check run may have flagged further lines, which were not read.
    """

    @property
    def text(self) -> str:
        """
        The excerpt as one text.
        """
        return "\n".join(self.lines)

    @property
    def omission_note(self) -> str | None:
        """
        :return: The line a report puts below an excerpt that leaves something out,
            ``None`` below one that does not.
        """
        if not self.omitted_line_count:
            return None
        count = f"{self.omitted_line_count}{' or more' * self.omits_unread_annotations}"
        return f"_Cut at {self.line_limit} lines; {count} left out._"

    @classproperty
    def line_limit(cls) -> int:
        """
        How many lines of one job's log the report is willing to quote.
        """
        return 40

    @classproperty
    def quoted_step_limit(cls) -> int:
        """
        How many failed steps share :attr:`line_limit`, so that each has room for more
        than its exit code.
        """
        return 8

    @classproperty
    def line_length_limit(cls) -> int:
        """
        How many characters of one line the report is willing to quote, which keeps a
        fence longer than any run of backticks in it.
        """
        return MAXIMUM_FENCE_LENGTH - 1

    @classmethod
    def shortened(cls, *, line: str) -> str:
        """
        :param line: A line worth quoting.
        :return: The line, cut at :attr:`line_length_limit` with a note of how much is
            missing.
        """
        omitted_count = len(line) - cls.line_length_limit
        if omitted_count <= 0:
            return line
        return f"{line[: cls.line_length_limit]}… ({omitted_count} characters left out)"

    @classmethod
    def excerpt(cls, *, check_name: str, log: str) -> FailureLog:
        """
        Cut one whole job log down to the :attr:`FailedStep.telling_lines` of the last
        steps that failed, without timestamps or colour.

        :param check_name: The check the job reported for.
        :param log: The job log, exactly as the runner recorded it.
        :return: The excerpt.
        """
        steps = FailedStep.all_in(
            lines=[LogFormatting.remove_from(line=line) for line in log.splitlines()]
        )
        sizes = [len(step.telling_lines) for step in steps]
        shares = SharedLimit(maximum=cls.line_limit).shares(
            sizes=sizes[-cls.quoted_step_limit :]
        )
        return cls(
            check_name=check_name,
            lines=[
                cls.shortened(line=line)
                for step, share in zip(
                    steps[-cls.quoted_step_limit :], shares, strict=True
                )
                for line in step.excerpt(line_count=share)
            ],
            omitted_line_count=sum(sizes) - sum(shares),
        )

    @classmethod
    def from_annotations(
        cls, *, check_name: str, annotations: list[CheckRunAnnotation] | None
    ) -> FailureLog:
        """
        :param check_name: The check the job reported for.
        :param annotations: The first page of the lines its check run flagged, ``None``
            when they could not be read.
        :return: The excerpt they make, or an empty one read from nothing.
        """
        if annotations is None:
            return cls(
                check_name=check_name,
                lines=[],
                source=FailureLogSource.NOTHING_READABLE,
            )
        lines = [
            line
            for annotation in annotations
            for line in annotation.quoted_line.splitlines()
        ]
        return cls(
            check_name=check_name,
            lines=[cls.shortened(line=line) for line in lines[: cls.line_limit]],
            source=FailureLogSource.CHECK_ANNOTATIONS,
            omitted_line_count=max(len(lines) - cls.line_limit, 0),
            omits_unread_annotations=len(annotations) >= MAXIMUM_ANNOTATIONS_PER_PAGE,
        )


@dataclass(kw_only=True)
class FailureLogReader:
    """
    Reads what the job behind every check a pull request did not pass left behind.
    """

    failed_jobs: JobOutputReader
    """
    How one job's log is fetched.
    """

    upstream_repository: Repository
    """
    The repository whose jobs are read.
    """

    def read(self, *, checks: CheckStatus | None) -> list[FailureLog]:
        """
        Excerpt what each failed check's job left behind: its log where this credential
        may read it, else its check run's annotations.

        A check still running, skipped or neutral, or whose link names no job, has
        nothing to describe and is left out rather than reported empty.

        :param checks: The head commit's checks, where it reported any.
        :return: One excerpt per failed check with a job behind it.
        """
        if checks is None:
            return []
        excerpts = []
        for result in checks.holding_back:
            if result.outcome is CheckOutcome.PENDING:
                continue
            job = FailedJob.behind(result=result)
            if job is None:
                continue
            excerpts.append(self.excerpt(check_name=result.name, job=job))
        return excerpts

    def excerpt(self, *, check_name: str, job: FailedJob) -> FailureLog:
        """
        :param check_name: The check the job reported for.
        :param job: The job.
        :return: The excerpt of its log, else of its check run's annotations.
        """
        log = self.failed_jobs.read_job_log(
            repository=self.upstream_repository, job_identifier=job.identifier
        )
        if log is not None:
            return FailureLog.excerpt(check_name=check_name, log=log)
        return FailureLog.from_annotations(
            check_name=check_name,
            annotations=self.failed_jobs.read_check_annotations(
                repository=self.upstream_repository, job_identifier=job.identifier
            ),
        )
