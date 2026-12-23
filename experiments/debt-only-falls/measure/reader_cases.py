"""
Write the cases the blind readers get: ``reader_cases.py``. ``worth.md`` holds every held-out
addition of a rule no checker enforces today, ``worth-again.md`` ten of them, and
``worth-checkers.md`` a draw of 26 from the rules a checker enforces.
"""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

from basstler.code_rules.debt.record import (
    DebtRecord,
    DebtRecordFile,
    RecordedViolation,
)
from basstler.code_rules.debt.rule import RuleEnforcement
from basstler.text_file import TextFile
from replay import MECHANICAL

HERE = Path(__file__).resolve().parents[1]
"""
The experiment's directory.
"""

SEED = 560
"""
The seed of every draw.
"""

RULE_TEXT_STARTS = {
    "missing-sections": "- Divide every file",
    "try-except": "- Never use try-except",
    "unfrozen-dataclass": "- A dataclass is `frozen=True`",
    "positional-boolean-FBT001": "- Make interfaces hard to misuse",
    "complex-function-C901": "- Reduce nesting and complexity",
    "magic-number-PLR2004": "- A magic number becomes",
    "path-as-text-PTH": "- A field, parameter or return value takes",
    "missing-docstring": "- Every module, class, function and field has a docstring",
    "prose-length": "- A docstring holds at most 4 lines",
    "text-file": "- Read and write text through",
    "posix-path-text": "- Turn a path into text",
}
"""
How the sentence of ``AGENTS.md`` each rule comes from starts.
"""


# %% the cases


def git(*arguments: str) -> str:
    """
    :return: What the git command prints.
    """
    return subprocess.run(
        ["git", *arguments], capture_output=True, encoding="utf-8", check=True
    ).stdout


def case(*, number: int, record: DebtRecord, violation: RecordedViolation) -> str:
    """
    :return: One case: the rule as that commit's ``AGENTS.md`` has it, or as today's has
        it for a rule written later, and the code.
    """
    rules = [
        line
        for commit in (record.commit, "HEAD")
        for line in git("show", f"{commit}:AGENTS.md").splitlines()
    ]
    start = RULE_TEXT_STARTS[violation.rule_name]
    rule = next(line for line in rules if line.startswith(start))
    path = violation.path.as_posix()
    source = git("show", f"{record.commit}:{path}").splitlines()
    first = max(violation.line - 25, 1)
    shown = "\n".join(
        f"{line:5} {text}"
        for line, text in enumerate(source, start=1)
        if first <= line <= violation.line + 45
    )
    return (
        f"## Case {number}\n\nRule: {rule.removeprefix('- ')}\n\n"
        f"Pull request #{record.pull_request_number} (`git diff {record.base[:12]} "
        f"{record.commit[:12]}`), `{path}` line {violation.line}. "
        f"Reported: {violation.description}\n\n````python\n{shown}\n````\n"
    )


if __name__ == "__main__":
    additions = [
        (record, violation)
        for record in DebtRecordFile(path=HERE / "data" / "held-out.jsonl").read()
        if record.pull_request_number != MECHANICAL
        for violation in record.added
    ]
    unchecked = [
        addition
        for addition in additions
        if addition[1].enforcement is not RuleEnforcement.CHECKER
    ]
    checked = [addition for addition in additions if addition not in unchecked]
    random.Random(SEED).shuffle(unchecked)
    numbered = list(enumerate(unchecked, start=1))
    draws = {
        "worth.md": numbered,
        "worth-again.md": random.Random(SEED).sample(numbered, 10),
        "worth-checkers.md": list(
            enumerate(random.Random(SEED).sample(checked, 26), start=1)
        ),
    }
    for name, cases in draws.items():
        TextFile(path=HERE / "readers" / name).write(
            text="\n".join(
                case(number=number, record=record, violation=violation)
                for number, (record, violation) in cases
            )
        )
        print(name, len(cases))
