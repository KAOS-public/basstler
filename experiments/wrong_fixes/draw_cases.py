"""
Draws tasks and candidate fixes by chance from the published runs.

Usage: ``python -m wrong_fixes.draw_cases <directory of the downloaded parquet files>``
"""

from __future__ import annotations

import json
import random
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import duckdb
from basstler.text_file import TextFile
from wrong_fixes.models import EXPERIMENT_DIRECTORY, Difficulty, FixLabel

# %% one drawn task


@dataclass(frozen=True, kw_only=True)
class DrawnTask:
    """
    A task that can give a case, with its candidate fixes in drawn order.
    """

    instance_id: str
    """
    The task's identifier in the dataset.
    """

    repo: str
    """
    The project it is about.
    """

    runs: int
    """
    How many published runs tried it.
    """

    solve_rate: float
    """
    The share of those runs that solved it.
    """

    candidates: dict[FixLabel, list[str]]
    """
    The published runs whose fixes to try, by published label.
    """


# %% the draw


@dataclass(frozen=True, kw_only=True)
class CaseDraw:
    """
    The draw of the tasks, the labels asked of them and their candidate fixes.
    """

    source: Path
    """
    The directory holding ``rb/*.parquet`` and ``tasks.parquet``.
    """

    seed: int = 20261223
    """
    The seed of every shuffle.
    """

    candidate_limit: int = 10
    """
    How many candidate fixes of each label a task lists.
    """

    def draw(self) -> Iterator[tuple[Difficulty, list[FixLabel], list[DrawnTask]]]:
        """
        :return: For each difficulty, the order of labels to fill and the drawn tasks.
        """
        connection = duckdb.connect()
        connection.execute(
            f"create view runs as select * from '{self.source.as_posix()}/rb/*.parquet'"
        )
        rows = connection.execute(
            f"""select instance_id, any_value(repo), count(*), avg(resolved) as solve_rate
            from runs join (select instance_id, len(PASS_TO_PASS) as kept_tests
                from '{self.source.as_posix()}/tasks.parquet') using (instance_id)
            group by instance_id
            having solve_rate between 0.05 and 0.97 and any_value(kept_tests) >= 5
            and count(distinct model_patch) filter (resolved = 0 and model_patch <> '') >= 3
            and count(distinct model_patch) filter (resolved = 1) >= 3
            order by instance_id"""
        ).fetchall()
        generator = random.Random(self.seed)
        for difficulty in Difficulty:
            tasks = [
                row
                for row in rows
                if Difficulty.from_solve_rate(solve_rate=row[3]) is difficulty
            ]
            generator.shuffle(tasks)
            labels = [FixLabel.WRONG] * 2 + [FixLabel.RIGHT] * 2
            generator.shuffle(labels)
            yield (
                difficulty,
                labels,
                [
                    DrawnTask(
                        instance_id=instance_id,
                        repo=repo,
                        runs=runs,
                        solve_rate=round(solve_rate, 3),
                        candidates={
                            label: self.candidates(
                                connection=connection,
                                generator=generator,
                                instance_id=instance_id,
                                label=label,
                            )
                            for label in FixLabel
                        },
                    )
                    for instance_id, repo, runs, solve_rate in tasks
                ],
            )

    def candidates(
        self,
        *,
        connection: duckdb.DuckDBPyConnection,
        generator: random.Random,
        instance_id: str,
        label: FixLabel,
    ) -> list[str]:
        """
        :param connection: The database holding the runs.
        :param generator: The source of chance.
        :param instance_id: The task.
        :param label: The published label to draw.
        :return: One run for each different fix with that label, in drawn order.
        """
        rows = connection.execute(
            """select min(trajectory_id) from runs
            where instance_id = ? and resolved = ? and model_patch <> ''
            group by model_patch order by 1""",
            [instance_id, int(label is FixLabel.RIGHT)],
        ).fetchall()
        names = [name for (name,) in rows]
        generator.shuffle(names)
        return names[: self.candidate_limit]


# %% writing the draw

if __name__ == "__main__":
    case_draw = CaseDraw(source=Path(sys.argv[1]))
    TextFile(path=EXPERIMENT_DIRECTORY / "data" / "draw.json").write(
        text=json.dumps(
            {
                "seed": case_draw.seed,
                "strata": {
                    difficulty: {
                        "label_order": labels,
                        "tasks": [asdict(task) for task in tasks],
                    }
                    for difficulty, labels, tasks in case_draw.draw()
                },
            },
            indent=1,
        )
        + "\n"
    )
