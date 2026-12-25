"""
Write the questions about each pull request with a repaired function, as it was before its merge.

``python ask.py <clone> <results of read-first> <results>``
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from history import ChangedFile, History
from records import PullRequest, RepairedFunction, StoredRecord

from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

RUNS = (1, 2)
"""The runs: the first shows files and functions as the diff does, the second shuffles both."""

TUNING_COUNT = 5
"""How many pull requests the wording is tuned on."""

NOT_SHOWN = ("uv.lock",)
"""Files a program writes."""

MASKED = {
    "basstler": "toolkit",
    "Basstler": "Toolkit",
    "BASSTLER": "TOOLKIT",
    "KAOS-public": "owner",
    "KAOS-repositories": "owner",
}
"""What stands for the names of the project and its owner."""


class Question(StoredRecord):
    """A question about one pull request."""

    name: str
    """The name of its files."""
    run: int
    """The run it belongs to."""
    order: int
    """The order of the pull request."""
    positions: tuple[int, ...]
    """The functions in the order listed, by their place among the ranked ones."""

    def ranked(self, folder: Path) -> list[RankedFunction]:
        """:return: The functions in the order answered; those left out come last."""
        text = TextFile(path=folder / "answers" / f"{self.name}.jsonl").read()
        lines = [
            RankedFunction.from_json(data=json.loads(line))
            for line in text.splitlines()
            if line.startswith("{")
        ]
        known = {it.function: it for it in reversed(lines)}
        numbers = dict.fromkeys(it.function for it in lines)
        left_out = [it for it in self.numbers if it not in numbers]
        return [
            RankedFunction(
                function=self.positions[it - 1],
                mistake=known[it].mistake if it in known else "",
            )
            for it in (*numbers, *left_out)
            if it in self.numbers
        ]

    @property
    def numbers(self) -> range:
        """:return: The numbers the functions have in the list."""
        return range(1, len(self.positions) + 1)


class RankedFunction(ValidatedJSONModel):
    """A line of an answer."""

    function: int
    """The number of the function."""
    mistake: str
    """What may be wrong in it, empty when nothing was seen."""


@dataclass(frozen=True)
class FileDiff:
    """What a pull request changes in one file."""

    path: str
    """The file after it."""
    text: str
    """The part of the diff."""


@dataclass(frozen=True)
class UnmergedPullRequest:
    """A pull request as it was before its merge."""

    history: History
    """The history that knows it."""
    pull_request: PullRequest
    """Its facts."""

    @cached_property
    def words(self) -> str:
        """:return: Its title at the merge and the messages of its commits."""
        merge = self.pull_request.merge
        title, *_ = self.history.git("log", "-1", "--format=%b", merge).split("\n")
        messages = self.history.git(
            *("log", "--no-merges", "--reverse", "--format=- %B"),
            f"{merge}^1..{merge}^2",
        ).split("\n")
        kept = [it for it in messages if it.strip() and "-by: " not in it.lower()]
        return f"# {title}\n\n## Commit messages\n\n" + "\n".join(kept)

    @cached_property
    def files(self) -> list[FileDiff]:
        """:return: Its diff outside tests, file by file."""
        merge = self.pull_request.merge
        text = self.history.git("diff", "-M", "--no-color", f"{merge}^1", merge)
        parts = f"\n{text}".split("\ndiff --git ")[1:]
        files = [
            FileDiff(path=it.split("\n")[0].rpartition(" b/")[2], text=it)
            for it in parts
        ]
        return [
            it
            for it in files
            if ChangedFile(new_path=it.path).is_ranked
            and Path(it.path).name not in NOT_SHOWN
        ]

    def masked(self, text: str) -> str:
        """:return: A text without the names of the project, of people and of mailboxes."""
        authors = set(self.history.git("log", "--format=%an").splitlines())
        people = [it for it in authors if " " in it]
        parts = {part for it in people for part in it.split() if len(part) > 3}
        names = {*people, *(it.replace(" ", "") for it in people), *parts}
        for name in sorted(names, key=len, reverse=True):
            text = text.replace(name, "somebody")
        mailboxes = {
            word.strip("\"'<>,()")
            for word in text.split()
            if word.partition("@")[0][-1:].isalnum() and "." in word.partition("@")[2]
        }
        for mailbox in mailboxes:
            text = text.replace(mailbox, "mailbox") if "/" not in mailbox else text
        for name, stand_in in MASKED.items():
            text = text.replace(name, stand_in)
        return text

    def question(self, *, run: int) -> tuple[Question, str]:
        """:return: The question of one run and its text."""
        functions = self.pull_request.functions
        files, places = list(self.files), list(range(len(functions)))
        if run > 1:
            shuffler = random.Random(self.pull_request.number)
            shuffler.shuffle(files)
            shuffler.shuffle(places)
        question = Question(
            name=f"{run}_{self.pull_request.number:03}",
            run=run,
            order=self.pull_request.order,
            positions=tuple(places),
        )
        names = "\n".join(
            f"{number}. `{functions[it].qualified_name}` in {functions[it].path}, "
            f"{functions[it].changed_lines} changed lines"
            for number, it in enumerate(places, start=1)
        )
        diff = "\n".join(f"diff --git {it.text}" for it in files)
        text = f"{self.words}\n\n## Diff\n\n{diff}\n\n## Changed functions\n\n{names}\n"
        return question, self.masked(text)


if __name__ == "__main__":
    clone, earlier, folder = map(Path, sys.argv[1:])
    every = PullRequest.read_all(earlier / "pull_requests.jsonl")
    repaired = RepairedFunction.read_all(folder / "repaired.jsonl")
    wrong = sorted({it.writer for it in repaired})
    tuning = random.Random("tuning").sample(wrong, TUNING_COUNT)
    questions: list[Question] = []
    for order in wrong:
        for run in RUNS:
            unmerged = UnmergedPullRequest(History(clone), every[order])
            question, prompt = unmerged.question(run=run)
            questions.append(question)
            path = folder / "prompts" / f"{question.name}.md"
            TextFile(path=path).write(text=prompt)
    Question.write_all(questions, path=folder / "questions.jsonl")
    TextFile(path=folder / "tuning.json").write(text=f"{json.dumps(sorted(tuning))}\n")
