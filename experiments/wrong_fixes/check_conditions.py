"""
The program that decides: runs each condition before the fix, with it, and with it taken
out again.

Usage: ``python -m wrong_fixes.check_conditions <arm>...``
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from basstler.text_file import TextFile
from wrong_fixes.container import CodeState, Container
from wrong_fixes.models import (
    Case,
    ConditionOutcome,
    ConditionResult,
    DataFile,
    Run,
)

# %% one condition


@dataclass(frozen=True, kw_only=True)
class ConditionCheck:
    """
    One written condition and the case it is about.
    """

    run: Run
    """
    The run that wrote the condition.
    """

    case: Case
    """
    The case it is about.
    """

    @property
    def condition_file(self) -> Path:
        """
        The condition's script.
        """
        return self.run.directory / "condition.py"

    def check(self) -> ConditionResult:
        """
        :return: What the condition says around the fix under judgment.
        """
        container = Container(
            image=self.case.image, container_name=f"check-{self.run.run_name}"
        )
        container.start()
        container.copy_in(source=self.condition_file, target="/tmp/condition.py")
        before, _ = self.outcome(container=container)
        container.record_state(state=CodeState.AFTER, change=self.case.fix_file)
        after, output = self.outcome(container=container)
        container.switch(state=CodeState.BEFORE)
        undone, _ = self.outcome(container=container)
        container.remove()
        return ConditionResult(
            case_name=self.case.case_name,
            arm=self.run.arm,
            before=before,
            after=after,
            undone=undone,
            output=output[-3000:],
        )

    @staticmethod
    def outcome(*, container: Container) -> tuple[ConditionOutcome, str]:
        """
        :param container: The container, with the condition copied in and the code in
            the state to check.
        :return: The outcome on that code and what the check printed.
        """
        output = container.run_script(script="timeout 120 python /tmp/condition.py")
        last_line = output.strip().rsplit("\n", 1)[-1].strip()
        answers = {ConditionOutcome.HOLDS, ConditionOutcome.VIOLATED}
        if last_line not in answers:
            return ConditionOutcome.BROKE, output
        return ConditionOutcome(last_line), output


# %% the command

if __name__ == "__main__":
    cases = {case.case_name: case for case in DataFile.CASES.read()}
    checks = [
        ConditionCheck(run=run, case=cases[run.case_name])
        for run in DataFile.RUNS.read()
        if run.arm in sys.argv[1:]
    ]
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(ConditionCheck.check, checks))
    for check, result in zip(checks, results, strict=True):
        shown = {
            state: result.to_json()[state] for state in ("before", "after", "undone")
        }
        TextFile(path=check.run.directory / "condition_result.json").write(
            text=json.dumps(shown, indent=1) + "\n"
        )
    kept = (
        [
            result
            for result in DataFile.CONDITION_RESULTS.read()
            if result.arm not in sys.argv[1:]
        ]
        if DataFile.CONDITION_RESULTS.path.exists()
        else []
    )
    DataFile.CONDITION_RESULTS.write(records=kept + results)
