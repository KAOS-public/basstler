"""
What the rules would have said about the pull requests that ended more than a week after
they were opened, 1, 2 and 4 weeks before their end (hypothesis H3).

Usage: ``python measure_history.py CLONE [even|odd]``, where ``CLONE`` holds
``refs/pull/*/head``.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from recorded import Half, RecordedPullRequest, Recording

from basstler.git.commands import GitCommandRunner
from basstler.open_pull_requests.examination import ExaminedPullRequest
from basstler.open_pull_requests.groups import PileGroup, SortedPullRequest
from basstler.open_pull_requests.sorting import PullRequestSorter
from basstler.text_file import TextFile

PROPOSES_AN_END = {
    PileGroup.ALREADY_THERE,
    PileGroup.OVERTAKEN,
    PileGroup.NEVER_MERGES,
}
"""
The groups whose action ends a pull request without merging it as it is.
"""

SHORTEST_LIFE = timedelta(days=7)
"""
How long a pull request has to have been open to be asked about.
"""

SIMPLE_RULE_AGE = timedelta(days=14)
"""
The age at which the simple rule closes a pull request.
"""

# %% one question


@dataclass(frozen=True, kw_only=True)
class PastQuestion:
    """
    One ended pull request, asked about some weeks before its end.
    """

    pull_request: RecordedPullRequest
    """
    The pull request.
    """

    weeks_before: int
    """
    How many weeks before its end.
    """

    found: SortedPullRequest
    """
    What the rules said then.
    """

    asked_at: datetime
    """
    The moment.
    """

    @property
    def rules_are_right(self) -> bool:
        """
        Whether the rules proposed the end it had.
        """
        return (self.found.group in PROPOSES_AN_END) is not self.pull_request.merged

    @property
    def simple_rule_is_right(self) -> bool:
        """
        Whether closing by age alone proposed the end it had.
        """
        is_old = self.asked_at - self.pull_request.created_at > SIMPLE_RULE_AGE
        return is_old is not self.pull_request.merged


# %% the measurement


@dataclass(frozen=True, kw_only=True)
class HistoryMeasurement:
    """
    Every question about one half of the pull requests.
    """

    recording: Recording
    """
    The recorded pull requests.
    """

    half: Half
    """
    The half asked about.
    """

    def questions(self) -> list[PastQuestion]:
        """
        :return: Each question with its answer.
        """
        return [
            self._asked(pull_request=pull_request, weeks_before=weeks)
            for pull_request in self.recording.pull_requests
            if pull_request.closed_at is not None
            and pull_request.number % len(Half) == self.half
            and pull_request.closed_at - pull_request.created_at > SHORTEST_LIFE
            for weeks in (1, 2, 4)
            if pull_request.closed_at - timedelta(weeks=weeks) > pull_request.created_at
        ]

    def _asked(
        self, *, pull_request: RecordedPullRequest, weeks_before: int
    ) -> PastQuestion:
        """
        :param pull_request: An ended pull request.
        :param weeks_before: How many weeks before its end to ask.
        :return: The question with its answer.
        """
        moment = pull_request.closed_at - timedelta(weeks=weeks_before)
        pile = self.recording.pile_at(moment=moment)
        then = next(
            one for one in pile.pull_requests if one.number == pull_request.number
        )
        return PastQuestion(
            pull_request=pull_request,
            weeks_before=weeks_before,
            asked_at=moment,
            found=PullRequestSorter().sort_one(
                examined=ExaminedPullRequest(pull_request=then, pile=pile)
            ),
        )


def report(questions: list[PastQuestion]) -> str:
    """
    :param questions: Answered questions.
    :return: The hit rates of the rules and of the simple rule.
    """
    lines = []
    for name, weeks in (
        ("1 week", {1}),
        ("2 weeks", {2}),
        ("4 weeks", {4}),
        ("all", {1, 2, 4}),
    ):
        rates = []
        for merged in (False, True):
            asked = [
                one
                for one in questions
                if one.weeks_before in weeks and one.pull_request.merged is merged
            ]
            rules = sum(one.rules_are_right for one in asked)
            simple = sum(one.simple_rule_is_right for one in asked)
            rates.append((rules, simple, len(asked)))
        means = [
            sum(rate[index] / max(1, rate[2]) for rate in rates) / len(rates)
            for index in (0, 1)
        ]
        (closed_right, closed_simple, closed), (kept_right, kept_simple, kept) = rates
        lines.append(
            f"{name}: rules closed {closed_right}/{closed}, merged {kept_right}/{kept}, "
            f"mean {means[0]:.0%}; simple rule closed {closed_simple}/{closed}, merged "
            f"{kept_simple}/{kept}, mean {means[1]:.0%}"
        )
    return "\n".join(lines)


def main() -> None:
    """
    Ask about one half, write the answers to ``data/`` and print the hit rates.
    """
    clone, half_name = sys.argv[1:]
    half = Half[half_name.upper()]
    questions = HistoryMeasurement(
        recording=Recording(clone=GitCommandRunner(working_directory=Path(clone))),
        half=half,
    ).questions()
    for one in questions:
        end = "merged" if one.pull_request.merged else "closed"
        print(
            f"#{one.found.number} {end}, {one.weeks_before} weeks before: "
            f"{one.found.group}; {' '.join(one.found.evidence)}"
        )
    print(report(questions))
    answers = [
        {
            "number": one.found.number,
            "merged": one.pull_request.merged,
            "weeks_before": one.weeks_before,
            "asked_at": one.asked_at.isoformat(),
            "group": one.found.group,
            "evidence": list(one.found.evidence),
            "simple_rule_is_right": one.simple_rule_is_right,
            "rules_are_right": one.rules_are_right,
        }
        for one in questions
    ]
    TextFile(path=Path(__file__).parent / "data" / f"history_{half_name}.json").write(
        text=json.dumps(answers, indent=1)
    )


if __name__ == "__main__":
    main()
