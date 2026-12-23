"""
Runs the three variants on the planted changes and on the harmless ones.

Run from the repository's root:
``PYTHONPATH=test_support python experiments/semantic-diff-page/measure_planted.py``.
"""

from __future__ import annotations

import sys
import tempfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from cyclopts import App

from basstler.git.commit_range import CommitRange
from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.semantic_diff.planted_cases import (
    CaseRun,
    CaseSide,
    PlantedCase,
    TouchedLine,
)
from measure import VariantName
from variants import (
    CompiledCodeVariant,
    GitDiffVariant,
    ReviewTriageVariant,
    Variant,
)

GIT_DIFF = "git's diff"
"""
What stands beside the variants: git's diff without whitespace changes, proving nothing.
"""

# %% one case


@dataclass(frozen=True)
class CaseMeasurement:
    """
    What each variant leaves of one case.
    """

    run: CaseRun
    """
    The case, written out as a repository.
    """

    def texts_left(self) -> dict[str, frozenset[TouchedLine]]:
        """
        :return: Every line each variant leaves to read.
        """
        changes = CommitRange(
            self.run.git,
            self.run.commits[CaseSide.BASE],
            self.run.commits[CaseSide.HEAD],
        )
        return {
            GIT_DIFF: self.lines_of(GitDiffVariant(changes)),
            VariantName.REVIEW_TRIAGE: self.lines_of(ReviewTriageVariant(changes)),
            VariantName.NORMAL_FORM: self.run.texts_left(),
            VariantName.COMPILED_CODE: self.lines_of(CompiledCodeVariant(changes)),
        }

    @staticmethod
    def lines_of(variant: Variant) -> frozenset[TouchedLine]:
        """
        :param variant: A variant.
        :return: Every line it leaves.
        """
        return frozenset(
            TouchedLine(side, left.path, text.strip())
            for left in variant.files_left()
            for side, lines in ((CaseSide.BASE, left.base), (CaseSide.HEAD, left.head))
            for text in lines.values()
        )


# %% a corpus


@dataclass(frozen=True)
class CorpusMeasurement:
    """
    What each variant gets wrong in one corpus.
    """

    corpus: DatasetLocation
    """
    The corpus.
    """

    declares_import_root: bool
    """
    Whether each project says where its imports start.
    """

    def lines(self) -> Iterator[str]:
        """
        :return: The count and the names, for each variant.
        """
        wrong: dict[str, list[str]] = {name: [] for name in (GIT_DIFF, *VariantName)}
        cases = tuple(PlantedCase.every(self.corpus))
        is_planted = self.corpus is DatasetLocation.PLANTED_CHANGES
        for case in cases:
            with tempfile.TemporaryDirectory() as directory:
                run = CaseRun(case, Path(directory) / "case", self.declares_import_root)
                for name, left in CaseMeasurement(run).texts_left().items():
                    is_wrong = (
                        left.isdisjoint(case.touched_lines) if is_planted else left
                    )
                    if is_wrong:
                        wrong[name].append(case.name)
        mistake = "called the same" if is_planted else "left to read"
        start = "says" if self.declares_import_root else "does not say"
        kinds = Counter(case.kind for case in cases)
        yield (
            f"{self.corpus.value.name}: {len(cases)} changes of {len(kinds)} kinds; "
            f"the project {start} where its imports start"
        )
        for name, found in wrong.items():
            yield f"  {name}: {len(found)} of {len(cases)} {mistake}"
            yield from (f"    {case_name}" for case_name in found)


# %% the command

app = App(help=__doc__)
"""
The measure's commands.
"""


@app.default
def measure_planted() -> None:
    """
    Print what each variant gets wrong in each corpus.
    """
    for corpus in (DatasetLocation.PLANTED_CHANGES, DatasetLocation.HARMLESS_CHANGES):
        for declares_import_root in (True, False):
            for line in CorpusMeasurement(corpus, declares_import_root).lines():
                sys.stdout.write(f"{line}\n")


if __name__ == "__main__":
    app()
