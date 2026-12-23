"""
Runs a rule file on examples and prints what failed, nothing where all is right.

``python check_rule.py <rule.py> <directory of examples, each with before.py and
after.py>``
"""

from __future__ import annotations

import sys
from pathlib import Path

from basstler.code_learning.checks import ExampleOutcome
from basstler.code_learning.edits import CodeVersions
from basstler.code_learning.rule_file import RuleFile

if __name__ == "__main__":
    rule = RuleFile(path=Path(sys.argv[1])).load()
    for directory in sorted(Path(sys.argv[2]).iterdir()):
        outcome = ExampleOutcome.from_example(
            name=directory.name,
            rule=rule,
            versions=CodeVersions.from_paths(
                before=directory / "before.py", after=directory / "after.py"
            ),
        )
        if outcome.is_right:
            continue
        print(f"Example {outcome.name}:")
        if outcome.difference:
            print(outcome.difference)
        if outcome.changed_again:
            print(
                f"The rule would change {outcome.changed_again} place(s) in the file "
                "after the correction, which it must leave alone."
            )
