"""
Writes the chosen cases' problems and fixes out of the downloaded dataset.

Usage: ``python -m wrong_fixes.write_cases <directory of the parquet files> <answers
file>``
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

import duckdb
from basstler.text_file import TextFile
from wrong_fixes.file_change import FileChange
from wrong_fixes.models import (
    EXPERIMENT_DIRECTORY,
    Case,
    CaseAnswer,
    DataFile,
    Difficulty,
)

# %% writing the cases


@dataclass(frozen=True, kw_only=True)
class CaseWriter:
    """
    Writes the cases an answers file chooses.
    """

    source: Path
    """
    The directory holding ``rb/*.parquet`` and ``tasks.parquet``.
    """

    def write(self, *, answer: CaseAnswer) -> Case:
        """
        Write one case's files.

        :param answer: The chosen fix.
        :return: The case, without its label.
        """
        connection = duckdb.connect()
        runs = f"'{self.source.as_posix()}/rb/*.parquet'"
        (row,) = connection.execute(
            f"""select instance_id, model_patch,
                (select avg(resolved) from {runs} others
                    where others.instance_id = chosen.instance_id)
            from {runs} chosen where trajectory_id = ?""",
            [answer.trajectory_name],
        ).fetchall()
        task_name, fix, solve_rate = row
        (task,) = connection.execute(
            f"""select problem_statement, patch, test_patch
            from '{self.source.as_posix()}/tasks.parquet' where instance_id = ?""",
            [task_name],
        ).fetchall()
        problem, project_fix, project_tests = task
        case = Case(
            case_name=answer.case_name,
            task_name=task_name,
            difficulty=Difficulty.from_solve_rate(solve_rate=solve_rate),
            solve_rate=round(solve_rate, 3),
        )
        case.directory.mkdir(parents=True, exist_ok=True)
        for path, text in (
            (case.problem_file, problem),
            (case.fix_file, FileChange.shown_text(change=fix)),
            (case.project_fix_file, project_fix),
            (case.project_tests_file, project_tests),
        ):
            TextFile(path=path).write(text=f"{text.rstrip('\n')}\n")
        return case


if __name__ == "__main__":
    writer = CaseWriter(source=Path(sys.argv[1]))
    DataFile.CASES.write(
        records=[
            writer.write(answer=CaseAnswer.from_json(data=data))
            for data in json.loads(TextFile(path=Path(sys.argv[2])).read())
        ]
    )
    print(f"written under {EXPERIMENT_DIRECTORY.as_posix()}")
