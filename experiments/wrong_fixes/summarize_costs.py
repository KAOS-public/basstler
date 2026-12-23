"""
Computes what each arm cost, how long the conditions take to read, and how the
conditions fare on the other published fixes.

Usage: ``python -m wrong_fixes.summarize_costs``
"""

from __future__ import annotations

import json
from statistics import mean

from basstler.text_file import TextFile
from wrong_fixes.check_published_fixes import (
    PROJECT_FIX_NAME,
    RESULTS_FILE,
    PublishedFixResult,
)
from wrong_fixes.exact_tests import ObservedShare
from wrong_fixes.models import Arm, ConditionOutcome, DataFile, FixLabel, Run
from wrong_fixes.transcripts import COST_FILE, RunCost

# %% the three tables


def cost_table(*, costs: list[RunCost]) -> str:
    """
    :param costs: What each run cost.
    :return: The mean cost of a run, by arm.
    """
    lines = [
        "| arm | runs | actions | seconds | tokens written | tokens read for the"
        " first time | tokens read again |",
        "|---|---|---|---|---|---|---|",
    ]
    for arm in Arm:
        of_arm = [cost for cost in costs if cost.arm is arm]
        if not of_arm:
            continue
        lines.append(
            f"| {arm} | {len(of_arm)} | {mean(cost.tool_calls for cost in of_arm):.1f}"
            f" | {mean(cost.seconds for cost in of_arm):.0f}"
            f" | {mean(cost.output_tokens for cost in of_arm):,.0f}"
            f" | {mean(cost.new_input_tokens for cost in of_arm):,.0f}"
            f" | {mean(cost.repeated_input_tokens for cost in of_arm):,.0f} |"
        )
    return "\n".join(lines)


def reading_table(*, runs: list[Run]) -> str:
    """
    :param runs: The runs that wrote conditions.
    :return: The estimated minutes a person needs to confirm each condition.
    """
    lines = [
        "| case | words | lines of code | estimated minutes |",
        "|---|---|---|---|",
    ]
    for run in sorted(runs, key=lambda run: run.case_name):
        words = len(TextFile(path=run.directory / "condition.md").read().split())
        code = TextFile(path=run.condition_file).read().splitlines()
        code_lines = sum(bool(line.strip()) for line in code)
        minutes = words / 200 + code_lines / 15 + 1
        lines.append(f"| {run.case_name} | {words} | {code_lines} | {minutes:.1f} |")
    return "\n".join(lines)


def published_table(*, results: list[PublishedFixResult]) -> str:
    """
    :param results: What the conditions say about the other published fixes.
    :return: The refused fixes of each case, by published label.
    """
    lines = [
        "| case | project's own fix | published right fixes refused | no answer"
        " | published wrong fixes refused | no answer |",
        "|---|---|---|---|---|---|",
    ]
    for case_name in dict.fromkeys(result.case_name for result in results):
        of_case = [
            result
            for result in results
            if result.case_name == case_name and result.outcome is not None
        ]
        (project_fix,) = [
            result for result in of_case if result.trajectory_name == PROJECT_FIX_NAME
        ]
        cells = [case_name, str(project_fix.outcome)]
        for label in (FixLabel.RIGHT, FixLabel.WRONG):
            outcomes = [
                result.outcome
                for result in of_case
                if result.published_label is label and result is not project_fix
            ]
            refused = outcomes.count(ConditionOutcome.VIOLATED)
            cells += [
                f"{refused} of {len(outcomes)}",
                str(outcomes.count(ConditionOutcome.BROKE)),
            ]
        lines.append(f"| {' | '.join(cells)} |")
    return "\n".join(lines)


def published_total(*, results: list[PublishedFixResult], label: FixLabel) -> str:
    """
    :param results: What the conditions say about the other published fixes.
    :param label: The published label to look at.
    :return: How many fixes with that label the conditions refuse.
    """
    outcomes = [
        result.outcome
        for result in results
        if result.published_label is label
        and result.outcome is not None
        and result.trajectory_name != PROJECT_FIX_NAME
    ]
    refused = ObservedShare(
        count=outcomes.count(ConditionOutcome.VIOLATED), total=len(outcomes)
    )
    return f"Published {label} fixes refused by C's conditions: {refused}"


# %% the command

if __name__ == "__main__":
    runs = DataFile.RUNS.read()
    counted = {run.run_name for run in runs}
    costs = [
        RunCost.from_json(data=data)
        for data in json.loads(TextFile(path=COST_FILE).read())
        if data["run_name"] in counted
    ]
    results = [
        PublishedFixResult.from_json(data=data)
        for data in json.loads(TextFile(path=RESULTS_FILE).read())
    ]
    print(cost_table(costs=costs), end="\n\n")
    condition_runs = [run for run in runs if run.arm is Arm.CONDITION]
    print(reading_table(runs=condition_runs), end="\n\n")
    print(published_table(results=results), end="\n\n")
    for label in FixLabel:
        print(published_total(results=results, label=label))
