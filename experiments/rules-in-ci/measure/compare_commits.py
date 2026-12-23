"""
Form B on one pull request: ``compare_commits.py <base> <head>`` prints, as JSON lines,
the violations only the head has, for the rules a checker enforces.

It runs in the repository, with the ``debt`` package of ``experiment/debt-only-falls``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from basstler.code_rules.debt.comparison import DebtComparison
from basstler.code_rules.debt.rule import RuleEnforcement
from basstler.code_rules.debt.scan import RuleChecks
from basstler.git.commands import GitCommandRunner

# %% the comparison

if __name__ == "__main__":
    base, head = sys.argv[1:]
    checks = RuleChecks.from_project(project_root=Path.cwd()).checks
    comparison = DebtComparison.from_commits(
        git=GitCommandRunner(working_directory=Path.cwd()),
        base=base,
        head=head,
        checks=RuleChecks(
            checks=tuple(
                check
                for check in checks
                if check.rule.enforcement is RuleEnforcement.CHECKER
            )
        ),
        worker_count=1,
    )
    for violation in comparison.added:
        if violation.rule.enforcement is RuleEnforcement.CHECKER:
            print(
                json.dumps(
                    {
                        "path": violation.path.as_posix(),
                        "line": violation.line,
                        "description": violation.description,
                        "rule": violation.rule.rule_name,
                    }
                )
            )
