"""
Ask a reader started fresh for each of 25 open pull requests which group it belongs to
(hypothesis H2). Those with an answer in ``data/readers.jsonl`` are not asked again.

Usage: ``python ask_readers.py CLONE``, a bare clone holding ``main`` as recorded and
every open head at ``refs/open/<number>``.
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from string import Template
from typing import Any

from recorded import Half, RecordedFile, RecordedPullRequest, Recording

from basstler.git.commands import GitCommandRunner
from basstler.open_pull_requests.groups import PileGroup
from basstler.text_file import TextFile

# %% the readers


@dataclass(frozen=True, kw_only=True)
class ReaderPanel:
    """
    Readers who each study one pull request without knowing the command's answer.
    """

    recording: Recording
    """
    What GitHub said.
    """

    answers: RecordedFile = RecordedFile(file_name="readers.jsonl")
    """
    Where the answers are kept.
    """

    size: int = 25
    """
    How many pull requests are drawn.
    """

    seed: int = 20261223
    """
    What the drawing starts from, named in the hypothesis.
    """

    @property
    def drawn(self) -> list[RecordedPullRequest]:
        """
        The pull requests asked about.
        """
        odd = [
            pull_request
            for pull_request in self.recording.pile.pull_requests
            if pull_request.number % len(Half) == Half.ODD
        ]
        ordered = sorted(odd, key=lambda pull_request: pull_request.number)
        return random.Random(self.seed).sample(ordered, self.size)

    def question(self, *, pull_request: RecordedPullRequest) -> str:
        """
        :param pull_request: A pull request.
        :return: What its reader is given.
        """
        results = [
            f"- {run['name']}: {run['conclusion'] or 'not finished'}"
            for checks in RecordedFile(file_name="checks.jsonl").entries
            if checks["commit"] == pull_request.head.commit
            for run in checks["check_runs"]
        ]
        others = [
            f"- #{other.number}, branch `{other.head.name}`, opened on "
            f"`{other.base.name}`: {other.title}"
            for other in self.recording.pile.pull_requests
        ]
        facts = [
            f"Number: #{pull_request.number}",
            f"Title: {pull_request.title}",
            f"Branch: `{pull_request.head.name}`, opened on `{pull_request.base.name}`",
            f"Opened: {pull_request.created_at:%d %B %Y}; today is 23 December 2026",
            f"Start of its description:\n\n{pull_request.description}",
            "Checks of its head:\n\n" + ("\n".join(results) or "none ran"),
            "Every open pull request:\n\n" + "\n".join(others),
        ]
        template = TextFile(path=Path(__file__).parent / "reader_prompt.md").read()
        return Template(template).substitute(facts="\n\n".join(facts))

    def ask(self, pull_request: RecordedPullRequest) -> dict[str, Any]:
        """
        :param pull_request: A pull request.
        :return: The number, and the group and the reason its reader gave.
        """
        said = subprocess.run(
            [
                "claude",
                "--print",
                "--setting-sources=",
                "--strict-mcp-config",
                "--disable-slash-commands",
                "--no-session-persistence",
                "--tools=Bash",
                "--allowedTools=Bash(git *)",
            ],
            input=self.question(pull_request=pull_request),
            cwd=self.recording.clone.working_directory,
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout
        answer = json.loads(said.strip().splitlines()[-1])
        print(pull_request.number, answer, flush=True)
        return {"number": pull_request.number, **answer}

    def run(self) -> None:
        """
        Ask about every pull request that has no answer yet, two at a time.
        """
        answered = {entry["number"] for entry in self.answers.entries}
        left = [one for one in self.drawn if one.number not in answered]
        with ThreadPoolExecutor(max_workers=2) as readers:
            for answer in readers.map(self.ask, left):
                with self.answers.path.open("a", encoding="utf-8") as file:
                    file.write(json.dumps(answer) + "\n")


# %% the comparison


def main() -> None:
    """
    Ask the readers and print where they and the command differ.
    """
    panel = ReaderPanel(
        recording=Recording(clone=GitCommandRunner(working_directory=Path(sys.argv[1])))
    )
    panel.run()
    pile = json.loads(TextFile(path=panel.answers.path.with_name("pile.json")).read())
    command = {entry["number"]: entry["group"] for entry in pile["pull_requests"]}
    entries = panel.answers.entries
    agreed = [entry for entry in entries if entry["group"] == command[entry["number"]]]
    print(f"H2: {len(agreed)} of {len(entries)} agree")
    for group in PileGroup:
        asked = [entry for entry in entries if command[entry["number"]] == group]
        same = [entry for entry in asked if entry in agreed]
        print(f"  {group}: {len(same)} of {len(asked)}")
    for entry in entries:
        if entry not in agreed:
            print(
                f"#{entry['number']}: command {command[entry['number']]}, "
                f"reader {entry['group']}: {entry['reason']}"
            )


if __name__ == "__main__":
    main()
