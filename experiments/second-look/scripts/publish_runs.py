"""Copies finished runs into the repository without mail addresses and pushes them.

Usage: publish_runs.py RUNS_FOLDER PUBLIC_FOLDER MESSAGE
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from basstler.regular_expression import CharacterClass, RegularExpression

ADDRESS = RegularExpression.sequence(
    RegularExpression.sequence(
        CharacterClass.WORD_CHARACTER.one_or_more(),
        RegularExpression.either(".", "+", "-"),
    ).zero_or_more(),
    CharacterClass.WORD_CHARACTER.one_or_more(),
    "@",
    CharacterClass.WORD_CHARACTER.one_or_more(),
    ".",
    CharacterClass.WORD_CHARACTER.one_or_more(),
).compiled()
"""A mail address, or enough of one to find it."""


def without_addresses(value: object) -> object:
    """:return: The value with every mail address in its texts replaced."""
    if isinstance(value, str):
        return ADDRESS.sub("<address>", value)
    if isinstance(value, list):
        return [without_addresses(one) for one in value]
    if isinstance(value, dict):
        return {key: without_addresses(one) for key, one in value.items()}
    return value


def main() -> None:
    """Writes what is new, then commits and pushes it."""
    source, target, message = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    target.mkdir(parents=True, exist_ok=True)
    for file in sorted(source.glob("*.json")):
        copy = target / file.name
        if not copy.exists():
            outcome = without_addresses(json.loads(file.read_text(encoding="utf-8")))
            copy.write_text(json.dumps(outcome, indent=1), encoding="utf-8")
    git = ["git", "-C", str(target)]
    subprocess.run([*git, "add", "."], check=True)
    if subprocess.run([*git, "diff", "--cached", "--quiet"]).returncode:
        subprocess.run([*git, "commit", "-q", "-s", "-m", message, "-m", "Made with AI assistance", "--", "."], check=True)  # fmt: skip
        subprocess.run([*git, "push", "-q", "origin", "experiment/second-look"], check=True)  # fmt: skip


if __name__ == "__main__":
    main()
