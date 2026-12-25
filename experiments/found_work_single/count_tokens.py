"""
Counts what an agent read for the first time or wrote, from its transcript, as the found-
work experiment counted.
"""

from __future__ import annotations

import json
from pathlib import Path

from cyclopts import App

from basstler.text_file import TextFile

app = App(help="Count the tokens of an agent's transcript.")
"""
The one command.
"""


@app.default
def count(transcript: Path, *, until: str = "9999") -> None:
    """
    Print the tokens an agent read for the first time or wrote, each answer counted once.

    :param transcript: The agent's transcript, one JSON record in a line.
    :param until: The last time that counts, as the transcript writes it.
    """
    records = map(json.loads, TextFile(path=transcript).read().splitlines())
    usages = {
        record["message"]["id"]: record["message"]["usage"]
        for record in records
        if record["type"] == "assistant" and record["timestamp"] <= until
    }
    total = sum(
        usage["input_tokens"]
        + usage["cache_creation_input_tokens"]
        + usage["output_tokens"]
        for usage in usages.values()
    )
    print(total)


if __name__ == "__main__":
    app()
