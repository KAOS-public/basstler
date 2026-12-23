"""
Ask one blind reader about the drawn changes of one rule.

``python ask_reader.py <drawn.json> <AGENTS.md> <answer.json>``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from examples import EXPERIMENT
from model import IsolatedModel

from basstler.text_file import TextFile

if __name__ == "__main__":
    drawn_path, rules_path, answer_path = (Path(name) for name in sys.argv[1:])
    changes = json.loads(TextFile(path=drawn_path).read())["shown"]
    shown = "\n\n".join(
        f"## Change {number}\n\n```diff\n{change['difference']}\n```"
        for number, change in enumerate(changes, start=1)
    )
    answer = IsolatedModel(
        system_prompt=TextFile(path=EXPERIMENT / "reader_instructions.md").read()
    ).answer(
        prompt=(
            f"# The project's rules\n\n{TextFile(path=rules_path).read()}\n\n"
            f"# The changes\n\n{shown}\n"
        )
    )
    text = answer.result
    verdicts = json.loads(text[text.index("[") : text.rindex("]") + 1])
    if [verdict["number"] for verdict in verdicts] != list(range(1, len(changes) + 1)):
        raise SystemExit(f"the reader did not judge each change: {text}")
    TextFile(path=answer_path).write(text=json.dumps(verdicts, indent=1))
