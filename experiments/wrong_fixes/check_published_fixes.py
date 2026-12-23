"""
Runs every condition over the project's own fix and the other published fixes drawn for
its task.

Usage: ``python -m wrong_fixes.check_published_fixes <directory of the parquet files>
<arm>...``
"""

from __future__ import annotations

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import duckdb

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile
from wrong_fixes.check_conditions import ConditionCheck
from wrong_fixes.container import CodeState, Container
from wrong_fixes.file_change import FileChange
from wrong_fixes.models import (
    EXPERIMENT_DIRECTORY,
    Arm,
    Case,
    ConditionOutcome,
    DataFile,
    FixLabel,
    Run,
)

PROJECT_FIX_NAME = "the project's own fix"
"""
What the project's own fix is listed under.
"""

RESULTS_FILE = EXPERIMENT_DIRECTORY / "data" / "published_fix_results.json"
"""
Where the outcomes are written.
"""

# %% one outcome


class PublishedFixResult(ValidatedJSONModel):
    """
    What one condition says about one published fix.
    """

    case_name: str
    """
    The case whose task the fix is for.
    """

    arm: Arm
    """
    The arm that wrote the condition.
    """

    trajectory_name: str
    """
    The published run that wrote the fix.
    """

    published_label: FixLabel
    """
    The label the dataset gives it, which was not checked by hand.
    """

    outcome: ConditionOutcome | None
    """
    What the condition says, or none if the fix changes nothing but tests and scratch
    scripts, or if git cannot apply it as published.
    """


# %% one task


@dataclass(frozen=True, kw_only=True)
class PublishedFixCheck:
    """
    The conditions written for one case, run over the fixes drawn for its task.
    """

    case: Case
    """
    The case.
    """

    condition_runs: tuple[Run, ...]
    """
    The runs that wrote its conditions.
    """

    fixes: tuple[tuple[str, FixLabel, str], ...]
    """
    Each fix's name, published label and text.
    """

    def results(self) -> list[PublishedFixResult]:
        """
        :return: What every condition says about every fix.
        """
        container = Container(
            image=self.case.image, container_name=f"published-{self.case.case_name}"
        )
        container.start()
        results = [
            PublishedFixResult(
                case_name=self.case.case_name,
                arm=run.arm,
                trajectory_name=name,
                published_label=label,
                outcome=outcome,
            )
            for name, label, text in self.fixes
            for run, outcome in self.outcomes(container=container, text=text).items()
        ]
        container.remove()
        return results

    def outcomes(
        self, *, container: Container, text: str
    ) -> dict[Run, ConditionOutcome | None]:
        """
        :param container: The case's container.
        :param text: A fix.
        :return: What each condition says about the fix.
        """
        if not text:
            return dict.fromkeys(self.condition_runs)
        with tempfile.TemporaryDirectory() as directory:
            change = Path(directory) / "fix.diff"
            TextFile(path=change).write(text=text)
            if not container.accepts_change(change=change):
                return dict.fromkeys(self.condition_runs)
            container.record_state(state=CodeState.AFTER, change=change)
        outcomes = {}
        for run in self.condition_runs:
            container.switch(state=CodeState.AFTER)
            container.copy_in(source=run.condition_file, target="/tmp/condition.py")
            outcomes[run], _ = ConditionCheck.outcome(container=container)
        return outcomes


# %% reading the drawn fixes


@dataclass(frozen=True, kw_only=True)
class DrawnFixes:
    """
    The fixes the draw lists for a task, read out of the downloaded dataset.
    """

    source: Path
    """
    The directory holding ``rb/*.parquet``.
    """

    def fixes(self, *, case: Case) -> tuple[tuple[str, FixLabel, str], ...]:
        """
        :param case: A case.
        :return: The name, published label and shown text of the project's own fix and
            of every fix drawn for the case's task.
        """
        draw = json.loads(
            TextFile(path=EXPERIMENT_DIRECTORY / "data" / "draw.json").read()
        )
        (candidates,) = [
            task["candidates"]
            for stratum in draw["strata"].values()
            for task in stratum["tasks"]
            if task["instance_id"] == case.task_name
        ]
        connection = duckdb.connect()
        project_fix = TextFile(path=case.project_fix_file).read()
        drawn = [
            (name, FixLabel(label), self.shown_text(connection=connection, name=name))
            for label, names in candidates.items()
            for name in names
        ]
        return ((PROJECT_FIX_NAME, FixLabel.RIGHT, project_fix), *drawn)

    def shown_text(self, *, connection: duckdb.DuckDBPyConnection, name: str) -> str:
        """
        :param connection: The database reading the files.
        :param name: The published run that wrote a fix.
        :return: The fix without its tests and scratch scripts.
        """
        ((text,),) = connection.execute(
            f"""select model_patch from '{self.source.as_posix()}/rb/*.parquet'
            where trajectory_id = ?""",
            [name],
        ).fetchall()
        return FileChange.shown_text(change=text)


# %% the command

if __name__ == "__main__":
    drawn_fixes = DrawnFixes(source=Path(sys.argv[1]))
    runs = DataFile.RUNS.read()
    checks = [
        PublishedFixCheck(
            case=case,
            condition_runs=tuple(
                run
                for run in runs
                if run.case_name == case.case_name and run.arm in sys.argv[2:]
            ),
            fixes=drawn_fixes.fixes(case=case),
        )
        for case in DataFile.CASES.read()
    ]
    with ThreadPoolExecutor(max_workers=6) as executor:
        found = [
            result
            for results in executor.map(PublishedFixCheck.results, checks)
            for result in results
        ]
    TextFile(path=RESULTS_FILE).write(
        text=json.dumps([result.to_json() for result in found], indent=1) + "\n"
    )
