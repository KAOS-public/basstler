"""
The markdown report of an upstream pull request's checks, reviews and threads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from basstler.markdown_code_block import CodeFenceMark
from basstler.github.post import MAXIMUM_BODY_LENGTH
from basstler.github.pull_request_models import (
    UpstreamPullRequestSnapshot,
)
from basstler.github.review_models import (
    ReviewThread,
)
from basstler.github.states import CombinedCheckState
from basstler.upstream_reviews.failure_logs import (
    FailureLog,
    FailureLogSource,
)

# %% report


class ReportText(StrEnum):
    """
    The fixed lines the report states rather than computes.
    """

    CHECKS_HEADING = "## Checks"
    NO_CHECKS = "No checks have reported."
    FAILURE_LOGS_HEADING = "## What each failed check left behind"
    QUOTED_LINES = (
        f"_At most {FailureLog.line_limit} lines of each: pytest's summary or the errors "
        "a step flagged, else the last lines the failed step printed. What went wrong "
        "may be in a line left out; the check's link leads to its log._"
    )
    NOTHING_TO_QUOTE = "_It holds nothing to quote._"
    LOG_NOT_QUOTED = (
        "_Left out: one comment has no room for it beside the rest of this report. The "
        "check's link leads to its log._"
    )
    REVIEWS_HEADING = "## Reviews"
    NO_REVIEWS = "No reviews submitted."
    NO_UNRESOLVED_HEADING = "## No unresolved review threads"
    NOTHING_TO_ACT_ON = "Nothing to act on."


@dataclass(kw_only=True)
class UpstreamPullRequestReport:
    """
    Renders a pull request's current upstream state as the markdown a session or a phone
    reads.
    """

    snapshot: UpstreamPullRequestSnapshot
    """
    The upstream state to describe.
    """

    include_resolved: bool = False
    """
    Whether threads already marked resolved are shown too.
    """

    failure_logs: list[FailureLog] = field(default_factory=list)
    """
    The excerpts to quote under the checks, empty where none were read.
    """

    character_limit: int = MAXIMUM_BODY_LENGTH - 1_000
    """
    How many characters the quoted excerpts may bring the whole report to, which leaves
    the rest of a comment to what it says about the report.
    """

    listed_check_limit: int = 50
    """
    How many checks each section names one by one.
    """

    def render(self) -> str:
        """:return: The report as markdown."""
        lines = [
            f"# Upstream pull request: #{self.snapshot.reference.number} {self.snapshot.title}",
            "",
            self.snapshot.reference.url,
            "",
        ]
        lines.extend(self._render_checks())
        discussion = [*self._render_reviews(), *self._render_threads()]
        room = self.character_limit - len("\n".join([*lines, *discussion]))
        return "\n".join(
            [*lines, *self._render_failure_logs(character_limit=room), *discussion]
        )

    def heading(self, *, shown_count: int) -> str:
        """
        Describe the set actually being listed, not just the unresolved one.

        :param shown_count: How many threads the section goes on to list.
        :return: The section heading.
        """
        unresolved_count = len(self.snapshot.unresolved_threads)
        if not unresolved_count:
            return ReportText.NO_UNRESOLVED_HEADING
        if self.include_resolved:
            return f"## {shown_count} review threads, {unresolved_count} unresolved"
        return f"## {unresolved_count} unresolved review threads"

    @property
    def shown_threads(self) -> list[ReviewThread]:
        """:return: The threads this report lists."""
        if self.include_resolved:
            return self.snapshot.threads
        return self.snapshot.unresolved_threads

    def _render_checks(self) -> list[str]:
        """:return: The checks section."""
        checks = self.snapshot.checks
        if checks is None:
            return [ReportText.CHECKS_HEADING, "", ReportText.NO_CHECKS, ""]
        unsuccessful = checks.unsuccessful
        succeeded = len(checks.results) - len(unsuccessful)
        lines = [
            f"{ReportText.CHECKS_HEADING}: {checks.tested_state} "
            f"({succeeded}/{len(checks.results)} passed)",
            "",
        ]
        severity_order = CombinedCheckState.severity_order()
        worst_first = sorted(
            unsuccessful,
            key=lambda result: severity_order.index(result.outcome.combined_state),
        )
        for result in worst_first[: self.listed_check_limit]:
            location = f" <{result.target_url}>" if result.target_url else ""
            lines.append(f"- **{result.name}** — {result.outcome}{location}")
        return [*lines, "", *self._note_unlisted(check_count=len(unsuccessful))]

    def _note_unlisted(self, *, check_count: int) -> list[str]:
        """
        :param check_count: How many checks a section has to name.
        :return: The lines saying how many of them it does not, empty where it names all.
        """
        unlisted_count = check_count - self.listed_check_limit
        if unlisted_count <= 0:
            return []
        subject = "check is" if unlisted_count == 1 else "checks are"
        return [f"_{unlisted_count} more {subject} not listed._", ""]

    def _render_failure_logs(self, *, character_limit: int) -> list[str]:
        """
        :param character_limit: How long the section may be.
        :return: The quoted-log section, empty where nothing was read.
        """
        if not self.failure_logs:
            return []
        lines = [ReportText.FAILURE_LOGS_HEADING, "", ReportText.QUOTED_LINES, ""]
        ending = self._note_unlisted(check_count=len(self.failure_logs))
        listed = self.failure_logs[: self.listed_check_limit]
        unquoted = [
            f"### {failure.check_name}\n\n{ReportText.LOG_NOT_QUOTED}\n"
            for failure in listed
        ]
        room = character_limit - len("\n".join([*lines, *unquoted, *ending]))
        for failure in listed:
            quoted = "\n".join(self._quote(failure=failure))
            further_length = len(quoted) - len(ReportText.LOG_NOT_QUOTED)
            if further_length > max(room, 0):
                quoted = f"{ReportText.LOG_NOT_QUOTED}\n"
            else:
                room -= further_length
            lines.extend([f"### {failure.check_name}", "", quoted])
        return [*lines, *ending]

    def _quote(self, *, failure: FailureLog) -> list[str]:
        """
        :param failure: What a failed check left behind.
        :return: Its excerpt in a code block, with what a reader has to know about it.
        """
        lines = []
        if failure.source is not FailureLogSource.JOB_LOG:
            lines.extend([failure.source.note, ""])
        if failure.text.strip():
            fence = CodeFenceMark.BACKTICKS.enclosing(content=failure.text)
            lines.extend([fence, failure.text, fence, ""])
        elif failure.source is not FailureLogSource.NOTHING_READABLE:
            lines.extend([ReportText.NOTHING_TO_QUOTE, ""])
        if failure.omission_note is not None:
            lines.extend([failure.omission_note, ""])
        return lines

    @property
    def silent_review_count(self) -> int:
        """
        How many reviews carry neither a body nor a verdict, which the report counts
        instead of listing.
        """
        return sum(not review.says_something for review in self.snapshot.reviews)

    def _render_reviews(self) -> list[str]:
        """:return: The submitted-reviews section."""
        if not self.snapshot.reviews:
            return [ReportText.REVIEWS_HEADING, "", ReportText.NO_REVIEWS, ""]
        lines = [ReportText.REVIEWS_HEADING, ""]
        for review in self.snapshot.reviews:
            if not review.says_something:
                continue
            lines.append(
                f"- **{review.author.login}** — {review.state} ({review.submitted_at})"
            )
            lines.extend(f"  > {line}" for line in review.body.strip().splitlines())
        if self.silent_review_count:
            lines.append(
                f"- {self.silent_review_count} more reviews without a body or verdict"
            )
        lines.append("")
        return lines

    def _render_threads(self) -> list[str]:
        """:return: The review-threads section."""
        shown = self.shown_threads
        lines = [self.heading(shown_count=len(shown)), ""]
        if not shown:
            lines.extend([ReportText.NOTHING_TO_ACT_ON, ""])
            return lines
        for thread in shown:
            lines.extend(self._render_thread(thread=thread))
        return lines

    def _render_thread(self, *, thread: ReviewThread) -> list[str]:
        """
        Render one thread with every comment in it.

        :param thread: The thread to render.
        :return: The thread's markdown lines.
        """
        markers = thread.markers
        suffix = f" _({', '.join(markers)})_" if markers else ""
        lines = [f"### `{thread.location}`{suffix}", ""]
        for comment in thread.comments:
            lines.append(f"- **{comment.author.login}**: {comment.body.strip()}")
        if thread.comments:
            lines.extend(["", f"<{thread.comments[0].page_url}>", ""])
        return lines
