"""
Writes the folders of the two readers who judge the planted edits, the second with the
prover's answer: ``python rival_folders.py <directory>``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from basstler.text_file import TextFile

from plant import EDITS_PATH, RecordedEdit
from sample import EXPERIMENT_DIRECTORY


def rendered(edit: RecordedEdit, *, has_answer: bool) -> str:
    """
    :param edit: A planted edit.
    :param has_answer: Whether to show what the prover says.
    :return: What a reader sees of it.
    """
    parts = [f"=== {edit.identifier}"]
    if edit.preparation:
        parts.append(f"Already there:\n{edit.preparation}\nThe edit:")
    parts.append(edit.diff)
    if has_answer:
        answer = "proven harmless" if edit.is_called_harmless else "not proven"
        parts.append(f"The program's answer: {answer}")
    return "\n".join(parts) + "\n"


def main() -> None:
    """
    Write both folders.
    """
    edits = [
        RecordedEdit.from_json(row) for row in json.loads(TextFile(EDITS_PATH).read())
    ]
    instructions = TextFile(EXPERIMENT_DIRECTORY / "RIVAL_INSTRUCTIONS.md").read()
    addition = TextFile(EXPERIMENT_DIRECTORY / "RIVAL_ADDITION.md").read()
    for name, has_answer in (("rival-alone", False), ("rival-with-prover", True)):
        folder = Path(sys.argv[1]) / name
        folder.mkdir(parents=True)
        text = "\n".join(rendered(edit, has_answer=has_answer) for edit in edits)
        TextFile(folder / "edits.txt").write(text)
        TextFile(folder / "INSTRUCTIONS.md").write(
            instructions + (addition if has_answer else "")
        )
        print(name, len(text))


if __name__ == "__main__":
    main()
