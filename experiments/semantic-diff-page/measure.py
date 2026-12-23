"""
Measures the variants on merged pull requests, and the page's own as its command runs.

Run from the repository's root, for example ``python experiments/semantic-diff-
page/measure.py 498 499 --output dev.json``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from statistics import median

from cyclopts import App

from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.json_model import ValidatedJSONModel
from basstler.locations import PackageLocation
from basstler.semantic_diff.code_part import CodePart
from basstler.semantic_diff.command_line import WrittenFile
from basstler.semantic_diff.document import SemanticDiffDocument
from basstler.semantic_diff.git_baseline import GitBaseline
from basstler.text_file import TextFile
from variants import CompiledCodeVariant, ReviewTriageVariant

# %% what is measured


class VariantName(StrEnum):
    """
    The ways of deciding what is the same.
    """

    REVIEW_TRIAGE = "A"
    """
    What the review triage proves.
    """

    NORMAL_FORM = "B"
    """
    The page's own.
    """

    COMPILED_CODE = "C"
    """
    What the compiler turns into the same code.
    """


class PartLines(ValidatedJSONModel):
    """
    The lines of one part of a pull request.
    """

    part: CodePart
    """
    The part.
    """

    git: int
    """
    What git shows, blank lines aside.
    """

    git_blank: int
    """
    The blank lines git shows besides.
    """

    left: dict[VariantName, int]
    """
    What each variant leaves.
    """

    def saved(self, variant: VariantName) -> float | None:
        """
        :param variant: A variant.
        :return: The share of git's lines it saves, ``None`` when git shows none.
        """
        return 1 - self.left[variant] / self.git if self.git else None


class PullRequestMeasure(ValidatedJSONModel):
    """
    What was measured of one pull request.
    """

    number: int
    """
    Its number.
    """

    parts: tuple[PartLines, ...]
    """
    Its lines.
    """

    seconds: tuple[float, ...]
    """
    How long each run of the command took.
    """

    load: tuple[float, ...]
    """
    The machine's load, over one minute, before each run.
    """

    is_reproducible: bool
    """
    Whether the runs, each with its own seed for hashing, wrote the same bytes.
    """

    @property
    def size(self) -> int:
        """
        The changed lines git shows.
        """
        return sum(part.git for part in self.parts)


# %% measuring


@dataclass(frozen=True)
class PullRequestMeasurement:
    """
    Measures one merged pull request: its merge commit against that one's first parent.
    """

    number: int
    """
    Its number.
    """

    branch: str = "origin/main"
    """
    The branch it merged into.
    """

    seeds: tuple[str, ...] = ("1", "2")
    """
    The seed for hashing of each run of the command.
    """

    git: GitCommandRunner = field(default_factory=lambda: GitCommandRunner(Path.cwd()))
    """
    The checkout.
    """

    @property
    def changes(self) -> CommitRange:
        """
        Its commits.
        """
        merge = self.git.run(
            *("log", self.branch, "--first-parent", "--format=%H"),
            *(f"--grep=Merge pull request #{self.number} ", "--max-count=1"),
        ).strip()
        base, _ = self.git.parents_of(merge)
        return CommitRange(self.git, base, merge)

    def measured(self) -> PullRequestMeasure:
        """
        :return: What was measured.
        """
        changes = self.changes
        seconds, loads, written = [], [], []
        with tempfile.TemporaryDirectory() as directory:
            for seed in self.seeds:
                output = Path(directory) / seed
                loads.append(round(os.getloadavg()[0], 1))
                start = time.perf_counter()
                subprocess.run(
                    [
                        *(sys.executable, "-m", PackageLocation.DIRECTORY.name),
                        *("semantic-diff", changes.base_commit, changes.head_commit),
                        *("--output", output.as_posix()),
                    ],
                    env={**os.environ, "PYTHONHASHSEED": seed},
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                seconds.append(round(time.perf_counter() - start, 1))
                written.append([(output / file).read_bytes() for file in WrittenFile])
            document = SemanticDiffDocument.from_json(
                json.loads(TextFile(output / WrittenFile.DOCUMENT).read())
            )
        git_lines = GitBaseline(changes).changed_lines()
        left = {
            VariantName.REVIEW_TRIAGE: ReviewTriageVariant(changes).lines_left(),
            VariantName.NORMAL_FORM: {
                count.part: count.lines_left for count in document.counts
            },
            VariantName.COMPILED_CODE: CompiledCodeVariant(changes).lines_left(),
        }
        return PullRequestMeasure(
            self.number,
            tuple(
                PartLines(
                    part,
                    git_lines[part].with_text,
                    git_lines[part].blank,
                    {variant: lines[part] for variant, lines in left.items()},
                )
                for part in CodePart
            ),
            tuple(seconds),
            tuple(loads),
            all(files == written[0] for files in written),
        )


# %% the table


@dataclass(frozen=True)
class MeasureTable:
    """
    The measures as a Markdown table with the medians.
    """

    measures: tuple[PullRequestMeasure, ...]
    """
    The measures.
    """

    large_pull_request: int = 1500
    """
    From how many changed lines on a pull request counts as large.
    """

    def text(self) -> str:
        """
        :return: The table, then the median and range of each variant and part.
        """
        lines = [
            "| pull request | part | git | A | B | C | B saves | seconds | same bytes |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for measure in self.measures:
            for part in measure.parts:
                if not part.git and not any(part.left.values()):
                    continue
                saved = part.saved(VariantName.NORMAL_FORM)
                cells = (
                    f"#{measure.number}",
                    part.part,
                    part.git,
                    *(part.left[variant] for variant in VariantName),
                    "-" if saved is None else f"{saved:.0%}",
                    ", ".join(map(str, measure.seconds)),
                    "yes" if measure.is_reproducible else "no",
                )
                lines.append(f"| {' | '.join(map(str, cells))} |")
        for title, measures in self.size_groups().items():
            lines += ["", f"{title}:", ""]
            for variant in VariantName:
                for part in CodePart:
                    lines.append(self.summary(measures, variant, part))
        return "\n".join(lines)

    def size_groups(self) -> dict[str, tuple[PullRequestMeasure, ...]]:
        """
        :return: The measures, all of them and by the size of the pull request.
        """
        limit = self.large_pull_request
        return {
            "All": self.measures,
            f"Under {limit} changed lines": tuple(
                measure for measure in self.measures if measure.size < limit
            ),
            f"{limit} changed lines and more": tuple(
                measure for measure in self.measures if measure.size >= limit
            ),
        }

    @staticmethod
    def summary(
        measures: tuple[PullRequestMeasure, ...], variant: VariantName, part: CodePart
    ) -> str:
        """
        :param measures: The measures to sum up.
        :param variant: A variant.
        :param part: A part.
        :return: The median and range of what it saves, and what it saves of all lines.
        """
        lines = [
            found
            for measure in measures
            for found in measure.parts
            if found.part is part and found.git
        ]
        saved = [found.saved(variant) for found in lines]
        if not saved:
            return f"- {variant}, {part}: no changed lines"
        git = sum(found.git for found in lines)
        left = sum(found.left[variant] for found in lines)
        return (
            f"- {variant}, {part}: median {median(saved):.1%} fewer lines over "
            f"{len(saved)} pull requests, from {min(saved):.1%} to {max(saved):.1%}; "
            f"all together {left} of {git} lines left, "
            f"{1 - left / git:.1%} fewer"
        )


# %% the command

app = App(help=__doc__)
"""
The measure's commands.
"""


@app.default
def measure(*numbers: int, output: Path, excluded: tuple[int, ...] = ()) -> None:
    """
    Measure merged pull requests and write what was found as JSON and as a table.

    :param numbers: The pull requests.
    :param output: The JSON file; the table goes beside it as Markdown.
    :param excluded: Those measured but left out of the medians.
    """
    measures: list[PullRequestMeasure] = []
    for number in numbers:
        measures.append(PullRequestMeasurement(number).measured())
        sys.stdout.write(f"{json.dumps(measures[-1].to_json())}\n")
        sys.stdout.flush()
        TextFile(output).write(
            f"{json.dumps([found.to_json() for found in measures], indent=1)}\n"
        )
    table = MeasureTable(
        tuple(found for found in measures if found.number not in excluded)
    ).text()
    TextFile(output.with_suffix(".md")).write(f"{table}\n")


if __name__ == "__main__":
    app()
