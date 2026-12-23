"""
Recomputes every number of the README and the report from the files in ``data/``.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Iterable, Iterator

from basstler.json_model import ValidatedJSONModel

from ask_other_tools import OtherToolMessage
from check_pull_requests import PullRequestFinding
from fix_project import FixedFile
from measurement import (
    DrawnFinding,
    ExperimentFile,
    Finding,
    ProjectCount,
    Record,
    Verdict,
)
from write_rival_tasks import Instructions, WrittenCode

# %% what is read


class ReviewRequest(Record):
    """
    A line of a pull request for which the reviewer asked what a rule says.
    """

    number: int
    """
    The pull request's number.
    """

    rule: str
    """
    The rule.
    """

    path: str
    """
    The file.
    """

    first_line: int
    """
    The line.
    """


class SuiteRun(Record):
    """
    A project's tests without and with the fixes.
    """

    project_name: str
    """
    The project.
    """

    before: str
    """
    The outcome on the code as it is.
    """

    after: str
    """
    The outcome on the fixed code.
    """

    newly_failing: tuple[str, ...]
    """
    The tests that fail on the fixed code alone.
    """


# %% what is counted


class SampleCount(ValidatedJSONModel):
    """
    What the readers say of one draw of one rule's findings.
    """

    rule: str
    """
    The rule.
    """

    draw: int
    """
    Which draw it is.
    """

    findings: int
    """
    How many findings were drawn.
    """

    accepted_by_author: int
    """
    How many the author of the checkers accepts.
    """

    accepted_by_sonnet: int
    """
    How many the model that sees only the rule and the code accepts.
    """

    accepted_by_both: int
    """
    How many both accept.
    """

    agreed: int
    """
    Of how many both say the same.
    """

    still_reported: int
    """
    How many of the findings the checker reports as it is now.
    """

    @property
    def chance_corrected_agreement(self) -> float:
        """
        Cohen's kappa: 1 is full agreement, 0 what chance alone gives.
        """
        author = self.accepted_by_author / self.findings
        sonnet = self.accepted_by_sonnet / self.findings
        by_chance = author * sonnet + (1 - author) * (1 - sonnet)
        return (self.agreed / self.findings - by_chance) / (1 - by_chance or 1)


def sample_counts() -> Iterator[SampleCount]:
    """
    :return: The count of each draw.
    """
    author, sonnet = (
        {one.identifier: one.accept for one in Verdict.read_all(path=path)}
        for path in (
            ExperimentFile.DATA / "author-verdicts.jsonl",
            ExperimentFile.VERDICTS,
        )
    )
    reported = {
        (one.rule, one.project_name, one.path, one.first_line)
        for one in Finding.read_all(path=ExperimentFile.FINDINGS)
    }
    still_reported = set()
    draws: dict[tuple[str, int], list[str]] = {}
    for drawn in DrawnFinding.read_all(path=ExperimentFile.SAMPLES):
        found = drawn.finding
        if (found.rule, found.project_name, found.path, found.first_line) in reported:
            still_reported.add(drawn.identifier)
        draw = int(drawn.identifier.split("-")[-2])
        draws.setdefault((drawn.finding.rule, draw), []).append(drawn.identifier)
    for (rule, draw), identifiers in sorted(draws.items()):
        both = [(author[one], sonnet[one]) for one in identifiers]
        yield SampleCount(
            rule=rule,
            draw=draw,
            findings=len(both),
            accepted_by_author=sum(first for first, _ in both),
            accepted_by_sonnet=sum(second for _, second in both),
            accepted_by_both=sum(first and second for first, second in both),
            agreed=sum(first == second for first, second in both),
            still_reported=len(still_reported.intersection(identifiers)),
        )


# %% printing


def show(*, title: str, rows: Iterable[object]) -> None:
    """
    Print a heading and a line for each row.

    :param rows: What to print beneath it.
    """
    print(f"\n{title}")
    for row in rows:
        print(f"  {row}")


def show_findings() -> None:
    """
    Print each rule's findings, in all and per 1,000 lines.
    """
    counts = ProjectCount.read_all(path=ExperimentFile.COUNTS)
    lines = {count.project_name: count.lines for count in counts}
    show(title="lines read", rows=[*lines.items(), ("all", sum(lines.values()))])
    found = Counter(
        (finding.rule, finding.project_name)
        for finding in Finding.read_all(path=ExperimentFile.FINDINGS)
    )
    for rule in sorted({rule for rule, _ in found}):
        total = sum(found[rule, project] for project in lines)
        show(
            title=f"{rule}: {total} findings, "
            f"{1000 * total / sum(lines.values()):.3f} per 1,000 lines",
            rows=(
                f"{project}: {found[rule, project]}, "
                f"{1000 * found[rule, project] / size:.3f}"
                for project, size in lines.items()
            ),
        )


def show_fixes_and_pull_requests() -> None:
    """
    Print what the fixes did to other projects and what was found before reviews.
    """
    fixed = Counter()
    for one in FixedFile.read_all(path=ExperimentFile.DATA / "fixed-files.jsonl"):
        fixed[one.project_name] += one.fixed_places
    show(title=f"places fixed: {fixed.total()}", rows=fixed.items())
    show(
        title="tests",
        rows=SuiteRun.read_all(path=ExperimentFile.DATA / "suite-runs.jsonl"),
    )
    before_review = PullRequestFinding.read_all(
        path=ExperimentFile.DATA / "pull_request_findings.jsonl"
    )
    reported = {
        (one.number, one.rule, one.path, one.first_line) for one in before_review
    }
    requests = [
        one
        for one in ReviewRequest.read_all(
            path=ExperimentFile.DATA / "review_requests.jsonl"
        )
        if (one.number, one.rule, one.path, one.first_line) in reported
    ]
    show(
        title="found before review: findings, gone when merged, pull requests, asked",
        rows=(
            (
                rule,
                sum(one.rule == rule for one in before_review),
                sum(
                    one.rule == rule and one.is_gone_when_merged
                    for one in before_review
                ),
                len({one.number for one in before_review if one.rule == rule}),
                sum(one.rule == rule for one in requests),
                len({one.number for one in requests if one.rule == rule}),
            )
            for rule in sorted({one.rule for one in before_review})
        ),
    )


def show_rival() -> None:
    """
    Print how often the writer broke each rule under each kind of instructions.
    """
    answers = WrittenCode.read_all(path=ExperimentFile.DATA / "rival-answers.jsonl")
    rules = sorted({answer.identifier.rpartition("-")[0] for answer in answers})
    for rule in rules:
        rows = []
        for kind in Instructions:
            chosen = [
                answer
                for answer in answers
                if answer.instructions is kind
                and answer.identifier.rpartition("-")[0] == rule
            ]
            rows.append(
                f"{kind}: {sum(len(answer.violations) for answer in chosen)} "
                f"violations in {sum(bool(answer.violations) for answer in chosen)} "
                f"of {len(chosen)} answers, "
                f"{sum(not answer.is_valid_python for answer in chosen)} not checkable"
            )
        show(title=f"written code, {rule}", rows=rows)


def main() -> None:
    """
    Print every number.
    """
    argparse.ArgumentParser(description=main.__doc__).parse_args()
    show_findings()
    show(
        title="findings read",
        rows=(
            f"{json.dumps(count.to_json())} "
            f"kappa {count.chance_corrected_agreement:.2f}"
            for count in sample_counts()
        ),
    )
    show_fixes_and_pull_requests()
    show_rival()
    messages = OtherToolMessage.read_all(path=ExperimentFile.DATA / "other-tools.jsonl")
    said = Counter(
        (one.identifier.rsplit("-", 2)[0], one.tool, one.code) for one in messages
    )
    show(title="other tools at the same lines", rows=sorted(said.items()))


if __name__ == "__main__":
    main()
