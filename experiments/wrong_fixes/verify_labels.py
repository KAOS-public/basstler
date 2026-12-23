"""
Checks every label by running the project's tests, old and new, on the fix.

Usage: ``python -m wrong_fixes.verify_labels <directory of the parquet files>``
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import duckdb
from basstler.text_file import TextFile
from wrong_fixes.container import CodeState, Container
from wrong_fixes.models import EXPERIMENT_DIRECTORY, Case, DataFile

PASSING_OUTCOMES = frozenset({"PASSED", "XFAIL"})
"""
What pytest calls a test that went as it should.
"""

# %% running a case's tests


@dataclass(frozen=True, kw_only=True)
class LabelCheck:
    """
    The tests of one case, run on the code without a fix, with the project's own fix and
    with the fix under judgment.
    """

    case: Case
    """
    The case checked.
    """

    test_command: str
    """
    The command the dataset runs the task's test files with.
    """

    fixing_tests: tuple[str, ...]
    """
    The new tests that fail before the project's own fix and pass after it.
    """

    kept_tests: tuple[str, ...]
    """
    The tests that pass before and after the project's own fix.
    """

    def failures(self, *, change: Path | None) -> dict[str, list[str]]:
        """
        :param change: The fix to run the tests on, or none for the code as it was.
        :return: The tests that do not pass, for each set of tests.
        """
        name = "none" if change is None else change.stem
        container = Container(
            image=self.case.image, container_name=f"verify-{self.case.case_name}-{name}"
        )
        container.start()
        if change is not None:
            container.record_state(state=CodeState.AFTER, change=change)
        existing = self.outcomes(output=container.run_script(script=self.test_command))
        container.copy_in(source=self.case.project_tests_file, target="/tmp/tests.diff")
        new = self.outcomes(
            output=container.run_script(
                script=f"git apply /tmp/tests.diff\n{self.test_command}"
            )
        )
        container.remove()
        return {
            "existing tests run": [str(len(existing))],
            "existing tests failing": sorted(
                test
                for test, outcome in existing.items()
                if outcome in {"FAILED", "ERROR"}
            ),
            "new tests failing": self.not_passing(
                outcomes=new, tests=self.fixing_tests
            ),
            "kept tests failing": self.not_passing(outcomes=new, tests=self.kept_tests),
        }

    @staticmethod
    def outcomes(*, output: str) -> dict[str, str]:
        """
        :param output: What pytest printed with ``-rA``.
        :return: Each test's outcome.
        """
        reported = ("PASSED ", "FAILED ", "ERROR ", "XFAIL ")
        lines = [line for line in output.splitlines() if line.startswith(reported)]
        return {
            line.split(" ", 1)[1].split(" - ")[0]: line.split(" ", 1)[0]
            for line in lines
        }

    @staticmethod
    def not_passing(*, outcomes: dict[str, str], tests: tuple[str, ...]) -> list[str]:
        """
        :param outcomes: Each test's outcome.
        :param tests: The tests asked about.
        :return: Those that did not pass.
        """
        return [test for test in tests if outcomes.get(test) not in PASSING_OUTCOMES]

    def report(self) -> dict[str, dict[str, list[str]]]:
        """
        :return: The failures on the code as it was, with the project's own fix and with
            the fix under judgment.
        """
        return {
            "without a fix": self.failures(change=None),
            "with the project's fix": self.failures(change=self.case.project_fix_file),
            "with the fix under judgment": self.failures(change=self.case.fix_file),
        }


# %% checking every case

if __name__ == "__main__":
    tasks_file = Path(sys.argv[1]) / "tasks.parquet"
    checks = []
    for case in DataFile.CASES.read():
        (row,) = duckdb.sql(
            f"""select install_config.test_cmd, FAIL_TO_PASS, PASS_TO_PASS
            from '{tasks_file.as_posix()}' where instance_id = '{case.task_name}'"""
        ).fetchall()
        checks.append(
            LabelCheck(
                case=case,
                test_command=row[0],
                fixing_tests=tuple(row[1]),
                kept_tests=tuple(row[2]),
            )
        )
    with ThreadPoolExecutor(max_workers=4) as executor:
        reports = dict(
            zip(
                [check.case.case_name for check in checks],
                executor.map(LabelCheck.report, checks),
                strict=True,
            )
        )
    TextFile(path=EXPERIMENT_DIRECTORY / "data" / "label_checks.json").write(
        text=json.dumps(reports, indent=1) + "\n"
    )
