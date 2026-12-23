"""
Compare the program's release decisions with the labels people gave.

Run from the repository's root, in a clone holding every commit of pull_requests.json::

    python experiments/release_label/measure.py tuning
    python experiments/release_label/measure.py held-out-a held-out-b
"""

from __future__ import annotations

import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from cyclopts import App
from pydantic import TypeAdapter

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.github.release_decision.decision import ReleaseDecision, ReleasePolicy
from basstler.github.release_version import VersionPart
from basstler.json_model import ValidatedJSONModel
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

EXPERIMENT_DIRECTORY = Path(__file__).parent
"""
Where the experiment keeps its data and results.
"""

# %% the data


class PullRequestSet(StrEnum):
    """
    The sets PROTOCOL.md divides the merged pull requests into.
    """

    TUNING = "tuning"
    """
    The pull requests the program was adjusted on.
    """

    HELD_OUT_A = "A"
    """
    Pull requests 521 to 560.
    """

    HELD_OUT_B = "B"
    """
    Pull requests below 521 whose number ends in 6 or 7.
    """


class LabelledPullRequest(ValidatedJSONModel):
    """
    A merged pull request and the release a person decided for it.
    """

    number: int
    """
    Its number.
    """

    base: str
    """
    The commit it was merged onto.
    """

    head: str
    """
    Its merge commit.
    """

    label: VersionPart
    """
    The release its label names, the patch when it has none.
    """

    set: PullRequestSet
    """
    The set it belongs to.
    """


# %% one comparison


@dataclass(frozen=True, kw_only=True)
class Comparison:
    """
    The program's decision on one pull request beside its label.
    """

    pull_request: LabelledPullRequest
    """
    The pull request.
    """

    decision: ReleaseDecision
    """
    What the program decided.
    """

    seconds: float
    """
    How long deciding took.
    """

    @classmethod
    def measure(cls, pull_request: LabelledPullRequest) -> Comparison:
        """
        :param pull_request: A pull request whose commits the working directory's
            repository holds.
        :return: The program's decision on it.
        """
        started = time.monotonic()
        decision = ReleasePolicy().decide_for_commits(
            commits=CommitRange(
                git=GitCommandRunner(working_directory=Path.cwd()),
                base_commit=pull_request.base,
                head_commit=pull_request.head,
            )
        )
        return cls(
            pull_request=pull_request,
            decision=decision,
            seconds=time.monotonic() - started,
        )

    @property
    def agrees(self) -> bool:
        """
        Whether the program decided what the label says.
        """
        return self.decision.part is self.pull_request.label

    @property
    def report(self) -> str:
        """
        The label, the decision and its reasons, in Markdown.
        """
        verdict = "agrees" if self.agrees else "DISAGREES"
        heading = (
            f"- #{self.pull_request.number}: label {self.pull_request.label}, "
            f"program {self.decision.part}, {verdict}"
        )
        return "\n".join(
            (heading, *(f"  - {reason.sentence}" for reason in self.decision.reasons))
        )


# %% the command

logger = StandardStreamHandler.logger_for(module_name="basstler.github.release_version")
"""
What the counts and reports are printed through.
"""

app = App(help=__doc__)
"""
The command.
"""


@app.default
def measure(*sets: PullRequestSet) -> None:
    """
    Print the counts of each set and write every decision to ``results_<set>.md``.

    :param sets: The sets to measure.
    """
    pull_requests = TypeAdapter(tuple[LabelledPullRequest, ...]).validate_json(
        TextFile(path=EXPERIMENT_DIRECTORY / "pull_requests.json").read()
    )
    for chosen in sets:
        members = [
            pull_request for pull_request in pull_requests if pull_request.set is chosen
        ]
        with ProcessPoolExecutor() as executor:
            comparisons = tuple(executor.map(Comparison.measure, members))
        counts = Counter(
            (comparison.pull_request.label, comparison.decision.part)
            for comparison in comparisons
        )
        lines = [
            f"# Decisions on set {chosen}",
            "",
            f"Agreement: {sum(comparison.agrees for comparison in comparisons)} of "
            f"{len(comparisons)}. Slowest: "
            f"{max(comparison.seconds for comparison in comparisons):.1f} s.",
            "",
            "| label | program: patch | minor | major |",
            "| --- | --- | --- | --- |",
            *(
                f"| {label} | "
                + " | ".join(str(counts[label, part]) for part in VersionPart)
                + " |"
                for label in VersionPart
            ),
        ]
        logger.info("\n".join(lines))
        reports = (comparison.report for comparison in comparisons)
        TextFile(path=EXPERIMENT_DIRECTORY / f"results_{chosen}.md").write(
            text="\n".join((*lines, "", *reports, ""))
        )


if __name__ == "__main__":
    app()
