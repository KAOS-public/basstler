"""
Asks ruff and pylint, with every rule they have, about the lines of the findings drawn.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Iterator
from pathlib import Path

from measurement import DrawnFinding, ExperimentFile, Record

# %% what is written


class OtherToolMessage(Record):
    """
    What another tool says at the first line of a finding.
    """

    identifier: str
    """
    :attr:`DrawnFinding.identifier`.
    """

    tool: str
    """
    The tool.
    """

    code: str
    """
    The rule it names.
    """

    text: str
    """
    What it says.
    """


# %% the tools


def output_of(*command: str) -> str:
    """
    :param command: A tool's command line, which fails when the tool finds something.
    :return: What it prints.
    """
    return subprocess.run(command, capture_output=True, encoding="utf-8").stdout


def ruff_messages(*, path: Path) -> Iterator[tuple[int, str, str, str]]:
    """
    :param path: The file to check.
    :return: The line, tool, code and text of each message of ruff.
    """
    command = ("ruff", "check", "--isolated", "--preview", "--select=ALL")
    printed = output_of(*command, "--ignore-noqa", "--output-format=json", str(path))
    for message in json.loads(printed):
        yield message["location"]["row"], "ruff", message["code"], message["message"]


def pylint_messages(*, path: Path) -> Iterator[tuple[int, str, str, str]]:
    """
    :param path: The file to check.
    :return: The line, tool, code and text of each message of pylint, with every
        extension.
    """
    options = ("--rcfile=/dev/null", "--enable-all-extensions", "--enable=all")
    printed = output_of(
        "uvx", "pylint", *options, "--output-format=json", "--disable=E0401", str(path)
    )
    for message in json.loads(printed):
        yield message["line"], "pylint", message["symbol"], message["message"]


# %% the command


def main() -> None:
    """
    Write what the tools say at the first line of every finding drawn.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("clones", type=Path, help="the directory of the clones")
    clones = parser.parse_args().clones
    drawn = DrawnFinding.read_all(path=ExperimentFile.SAMPLES)
    by_file: dict[Path, list[DrawnFinding]] = {}
    for one in drawn:
        by_file.setdefault(
            clones / one.finding.project_name / one.finding.path, []
        ).append(one)
    messages: list[OtherToolMessage] = []
    for path, findings in by_file.items():
        said = [*ruff_messages(path=path), *pylint_messages(path=path)]
        messages.extend(
            OtherToolMessage(identifier=one.identifier, tool=tool, code=code, text=text)
            for one in findings
            for line, tool, code, text in said
            if line == one.finding.first_line
        )
        Record.write_all(
            records=messages, path=ExperimentFile.DATA / "other-tools.jsonl"
        )


if __name__ == "__main__":
    main()
