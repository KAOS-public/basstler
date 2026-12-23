"""
Success number 3 for form B: whether its verdict on a pull request's own branch (merge
base to branch tip) is its verdict on the merge. ``branch_verdicts.py``.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from basstler.code_rules.debt.comparison import DebtComparison
from basstler.code_rules.debt.record import DebtRecord, DebtRecordFile
from basstler.code_rules.debt.scan import RuleChecks
from basstler.git.commands import GitCommandRunner
from replay import MECHANICAL

DATA = Path(__file__).resolve().parents[1] / "data"
"""
The directory of the held-out records.
"""

# %% one pull request


def branch_verdict(record: DebtRecord) -> str:
    """
    :return: One line saying what the branch adds and what the merge adds.
    """
    git = GitCommandRunner(working_directory=Path.cwd())
    tip = f"{record.commit}^2"
    merge_base = git.run("merge-base", f"{record.commit}^1", tip).strip()
    is_same_range = merge_base == git.run("rev-parse", f"{record.commit}^1").strip()
    comparison = DebtComparison.from_commits(
        git=git,
        base=merge_base,
        head=tip,
        checks=RuleChecks.from_project(project_root=Path.cwd()),
        worker_count=1,
    )
    on_branch = Counter(
        (violation.rule.rule_name, violation.path.as_posix(), violation.qualified_name)
        for violation in comparison.added
    )
    on_merge = Counter(
        (violation.rule_name, violation.path.as_posix(), violation.qualified_name)
        for violation in record.added
    )
    answer = "same" if on_branch == on_merge else "different"
    return (
        f"{record.pull_request_number} {answer} branch +{on_branch.total()} merge "
        f"+{on_merge.total()} main had moved: {'no' if is_same_range else 'yes'} "
        f"only branch {sorted(on_branch - on_merge)} only merge "
        f"{sorted(on_merge - on_branch)}"
    )


# %% all of them

if __name__ == "__main__":
    held_out = [
        record
        for record in DebtRecordFile(path=DATA / "held-out.jsonl").read()
        if record.pull_request_number != MECHANICAL
    ]
    with ProcessPoolExecutor(max_workers=4) as executor:
        for line in executor.map(branch_verdict, held_out):
            print(line, flush=True)
