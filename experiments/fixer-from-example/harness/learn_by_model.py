"""
Way B: lets a language model write a rule from examples, which are its tests.

``python learn_by_model.py <checker name> <number of examples> <run>``
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from basstler.program_call import ProgramCall
from basstler.text_file import TextFile

from examples import EXPERIMENT, LEARNED, NamedExample
from model import IsolatedModel

MOST_REPAIRS = 3
"""
How often what failed is given back to the model.
"""

SYSTEM_PROMPT = "You write small, exact Python programs that correct Python code."
"""
What the model is told it does.
"""


@dataclass(frozen=True, kw_only=True)
class ModelLearner:
    """
    Learns one rule from the text of examples.
    """

    examples: Sequence[NamedExample]
    """
    The examples, all the model is given besides the form of a rule.
    """

    directory: Path
    """
    Where the rule and what was said are kept.
    """

    def learn(self) -> None:
        """
        Ask for a rule, run it on the examples and give back what failed, until all is
        right or :data:`MOST_REPAIRS` is reached.
        """
        model = IsolatedModel(system_prompt=SYSTEM_PROMPT)
        prompt = self.prompt
        rounds: list[dict[str, object]] = []
        self.directory.mkdir(parents=True, exist_ok=True)
        for _ in range(MOST_REPAIRS + 1):
            answer = model.answer(prompt=prompt)
            code = answer.result.split("```python\n", 1)[-1].rsplit("```", 1)[0]
            TextFile(path=self.directory / "rule.py").write(text=code)
            failure = self.failure()
            rounds.append(
                {
                    "seconds": round(answer.duration_ms / 1000),
                    "failed": bool(failure),
                    "failure": failure,
                }
            )
            if not failure:
                break
            prompt = (
                f"{self.prompt}\n\n## Your rule so far\n\n```python\n{code}```\n\n"
                f"## What is wrong with it\n\n```\n{failure[-6000:]}\n```\n\n"
                "Answer with the whole corrected module in one Python code block."
            )
        TextFile(path=self.directory / "rounds.json").write(
            text=json.dumps(rounds, indent=1) + "\n"
        )

    @property
    def prompt(self) -> str:
        """
        The instructions and the examples.
        """
        shown = "\n\n".join(
            f"## Example {number}: before\n\n```python\n{example.before}```\n\n"
            f"## Example {number}: after\n\n```python\n{example.after}```"
            for number, example in enumerate(self.examples, start=1)
        )
        instructions = TextFile(path=EXPERIMENT / "way_b_instructions.md").read()
        return f"{instructions}\n{shown}\n"

    def failure(self) -> str:
        """
        :return: What the rule does wrong on the examples, or how it crashed; empty where
            it is right.
        """
        with tempfile.TemporaryDirectory() as directory:
            for number, example in enumerate(self.examples, start=1):
                place = Path(directory) / str(number)
                place.mkdir()
                TextFile(path=place / "before.py").write(text=example.before)
                TextFile(path=place / "after.py").write(text=example.after)
            finished = ProgramCall(
                program=sys.executable,
                arguments=(
                    (EXPERIMENT / "harness/check_rule.py").as_posix(),
                    (self.directory / "rule.py").as_posix(),
                    directory,
                ),
            ).run()
        return finished.stdout + (finished.stderr if finished.returncode else "")


if __name__ == "__main__":
    checker_name, count, run = sys.argv[1:]
    ModelLearner(
        examples=NamedExample.first_of(checker_name=checker_name, count=int(count)),
        directory=LEARNED / "B" / checker_name / f"{count}-examples" / f"run-{run}",
    ).learn()
