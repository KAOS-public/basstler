"""
Find the functions later pull requests repaired: collect cases, let readers judge them,
keep what both call wrong.

``python truth.py {collect|combine} <clone> <descriptions> <results folder> <prompts folder>``
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from functions import PythonFunction
from history import ChangedFile, Description, History
from records import Case, PullRequest, RepairedFunction, Verdict

from basstler.text_file import TextFile

READERS = (1, 2)
"""The numbers of the readers, which seed their orders."""


@dataclass
class CaseCollection:
    """The cases found so far."""

    history: History
    """The history they come from."""
    pull_requests: list[PullRequest]
    """The pull requests of the history."""
    cases: list[Case] = field(default_factory=list)
    """The cases."""
    untied: int = 0
    """How many have no ranked function of the earlier pull request."""

    def writers(self) -> dict[str, int]:
        """:return: The order of the pull request that brought each commit."""
        return {
            commit: it.order
            for it in self.pull_requests
            for commit in self.history.git(
                "rev-list", f"{it.merge}^1..{it.merge}"
            ).split()
        }

    def collect(self) -> None:
        """Find the cases of every candidate."""
        writers = self.writers()
        for repair in filter(lambda it: it.is_candidate, self.pull_requests):
            files = [
                it for it in self.history.changed_files(repair.merge) if it.is_ranked
            ]
            added = {line.strip() for it in files for line in it.added.values()}
            old_files = self.history.files(f"{repair.merge}^1")
            for file in files:
                removed = [
                    (line, function)
                    for line, text in file.removed.items()
                    if text.strip() not in added and any(map(str.isalnum, text))
                    for function in [old_files[file.old_path].function_at(line)]
                    if function
                ]
                if removed:
                    self.add(repair, file, removed, writers)

    def add(
        self,
        repair: PullRequest,
        file: ChangedFile,
        removed: list[tuple[int, PythonFunction]],
        writers: dict[str, int],
    ) -> None:
        """
        Add the cases of one file of a candidate.

        :param removed: The lines taken away, each with its function.
        """
        # The whole file: git follows a moved line only among the lines around it.
        blame = self.history.git(
            *("blame", "-w", "-M", "-C", "--line-porcelain"),
            *(f"{repair.merge}^1", "--", file.old_path),
        ).split("\n")
        functions = dict(removed)
        grouped: dict[tuple[str, int, int | None], list[int]] = defaultdict(list)
        # A line starts with a tab; the lines about it stand before it, its commit first.
        starts = [0, *(it + 1 for it, line in enumerate(blame) if line[:1] == "\t")]
        paths = [it.removeprefix("filename ") for it in blame if it[:9] == "filename "]
        for start, path in zip(starts, paths, strict=False):
            commit, written_line, line, *_ = blame[start].split()
            if commit not in writers or int(line) not in functions:
                continue
            origin = self.history.file(commit, path).function_at(int(written_line))
            position = origin and self.pull_requests[writers[commit]].position(
                path=path, qualified_name=origin.qualified_name
            )
            name = functions[int(line)].qualified_name
            grouped[name, writers[commit], position].append(int(line))
        for (name, writer, position), lines in grouped.items():
            if position is None:
                self.untied += 1
                continue
            self.cases.append(
                Case(
                    number=len(self.cases) + 1,
                    repair=repair.order,
                    writer=writer,
                    position=position,
                    path=file.old_path,
                    qualified_name=name,
                    lines=tuple(sorted(lines)),
                )
            )


@dataclass(frozen=True)
class Reading:
    """The cases as a reader sees them."""

    history: History
    """The history they come from."""
    pull_requests: list[PullRequest]
    """The pull requests of the history."""
    descriptions: dict[int, Description]
    """What the authors wrote."""
    cases: list[Case]
    """The cases."""

    def shown(self, case: Case) -> str:
        """:return: The change of the function, the lines in question marked ``-!``."""
        merge = self.pull_requests[case.repair].merge
        function = next(
            it
            for it in self.history.file(f"{merge}^1", case.path).functions
            if it.first_line <= case.lines[0] <= it.last_line
        )
        file = next(
            it for it in self.history.changed_files(merge) if it.old_path == case.path
        )
        arguments = ("diff", "-M", "-U6", f"{merge}^1", merge, "--")
        shown: list[str] = []
        old_line = 0
        paths = (file.old_path, *filter(None, [file.new_path]))
        for line in self.history.git(*arguments, *dict.fromkeys(paths)).split("\n"):
            if line.startswith("@@ "):
                old_line = int(line.split()[1][1:].partition(",")[0])
            elif function.first_line <= old_line <= function.last_line + 1:
                shown.append(
                    f"-!{line[1:]}"
                    if line[:1] == "-" and old_line in case.lines
                    else line
                )
            old_line += line[:1] in {"-", " "}
        return "\n".join(shown[:140])

    def prompts(self, reader: int) -> Iterator[str]:
        """:return: The cases in the order of one reader, in parts of a readable size."""
        shuffler = random.Random(reader)
        by_repair: dict[int, list[Case]] = defaultdict(list)
        for case in shuffler.sample(self.cases, len(self.cases)):
            by_repair[case.repair].append(case)
        part = ""
        for repair, cases in by_repair.items():
            description = self.descriptions[self.pull_requests[repair].number]
            part += f"\n# Repair: {description.title}\n\n{description.body[:5000]}\n"
            for case in cases:
                part += f"\n## Case {case.number}: `{case.qualified_name}` in {case.path}\n\n"
                part += f"```diff\n{self.shown(case)}\n```\n"
                if len(part) > 45_000:
                    yield part
                    part = f"\n# Repair: {description.title}\n\n{description.body[:5000]}\n"
        if "\n## Case " in part:
            yield part


def repaired_functions(folder: Path) -> list[RepairedFunction]:
    """:return: The functions in the cases every reader calls wrong."""
    wrong = {
        number
        for number, verdicts in answers(folder).items()
        if set(verdicts) == {"wrong"}
    }
    first: dict[tuple[int, int], int] = {}
    for case in Case.read_all(folder / "cases.jsonl"):
        if case.number in wrong:
            first.setdefault((case.writer, case.position), case.repair)
    return [
        RepairedFunction(writer=writer, position=position, first_repair=repair)
        for (writer, position), repair in sorted(first.items())
    ]


def answers(folder: Path) -> dict[int, tuple[str, ...]]:
    """:return: What the readers say about each case, by its number."""
    readers = [
        {
            it.case: it.verdict
            for it in Verdict.read_all(folder / f"reader_{reader}.jsonl")
        }
        for reader in READERS
    ]
    return {number: tuple(it[number] for it in readers) for number in readers[0]}


if __name__ == "__main__":
    step = sys.argv[1]
    clone, listed, folder, prompts = map(Path, sys.argv[2:])
    pull_requests = PullRequest.read_all(folder / "pull_requests.jsonl")
    if step == "combine":
        found = repaired_functions(folder)
        counted = {
            "answers of both readers": Counter(
                map(" / ".join, answers(folder).values())
            ),
            "repaired functions": len(found),
            "pull requests that wrote them": len({it.writer for it in found}),
            "pull requests that repaired them": len({it.first_repair for it in found}),
        }
        TextFile(path=folder / "truth.json").write(
            text=f"{json.dumps(counted, indent=1)}\n"
        )
        RepairedFunction.write_all(found, path=folder / "repaired.jsonl")
        sys.exit()
    collection = CaseCollection(History(clone), pull_requests)
    collection.collect()
    Case.write_all(collection.cases, path=folder / "cases.jsonl")
    print(
        len(collection.cases), "cases,", collection.untied, "without a ranked function"
    )
    reading = Reading(
        collection.history,
        pull_requests,
        Description.by_number(listed),
        collection.cases,
    )
    for reader in READERS:
        for number, prompt in enumerate(reading.prompts(reader)):
            TextFile(path=prompts / f"{reader}_{number:03}.md").write(text=prompt)
