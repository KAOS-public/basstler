"""
Way A: learns every rule from the examples by program and keeps the printed rules.
"""

from __future__ import annotations

from basstler.code_learning.generalisation import LearnedRewrites
from basstler.code_learning.rule_file import RuleSource
from basstler.text_file import TextFile

from examples import CHECKER_NAMES, LEARNED, NamedExample

if __name__ == "__main__":
    for checker_name in CHECKER_NAMES:
        for count in range(1, NamedExample.count_of(checker_name=checker_name) + 1):
            examples = NamedExample.first_of(checker_name=checker_name, count=count)
            learned = LearnedRewrites.from_examples(
                examples=[example.versions for example in examples]
            )
            directory = LEARNED / "A" / checker_name / f"{count}-examples"
            directory.mkdir(parents=True, exist_ok=True)
            TextFile(path=directory / "rule.py").write(
                text=RuleSource(
                    rule=learned.rule,
                    correction_count=sum(len(form.edits) for form in learned.forms),
                ).text
            )
