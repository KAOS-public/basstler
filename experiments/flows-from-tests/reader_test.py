"""
Prepare and score the test whether readers understand a change better with its flows.

Usage: python experiments/flows-from-tests/reader_test.py draw <records> <materials>
python experiments/flows-from-tests/reader_test.py shuffle <reader test> python
experiments/flows-from-tests/reader_test.py score <reader test>
"""

from __future__ import annotations

import io
import json
import random
import statistics
import subprocess
import sys
import tarfile
from collections import defaultdict
from enum import StrEnum
from pathlib import Path

from draw_pages import document_of, read_record
from page_text import page_text

from basstler.flows_from_tests.flows_document import FlowsPage
from basstler.flows_from_tests.folding import PathAndNeighbours
from basstler.text_file import TextFile

SEED = 20261223
"""
What every random draw starts from.
"""

PULL_REQUESTS = 12
"""
How many pull requests the readers get.
"""

REPETITIONS = 10_000
"""
How often the pull requests are drawn again, and the groups are shuffled.
"""


class ReaderGroup(StrEnum):
    """
    What a reader is given.
    """

    DIFF = "diff"
    """
    The diff alone.
    """

    DIFF_AND_PAGE = "diff-and-page"
    """
    The same diff and the page's text.
    """


class ReaderFile(StrEnum):
    """
    The files kept of the test.
    """

    KEY = "key.json"
    """
    The questions with their right answers.
    """

    ANSWERS = "answers.json"
    """
    What each reader answered, with its group.
    """

    TO_MARK = "to-mark.json"
    """
    The answers as the marker sees them, without a group.
    """

    ORDER = "order.json"
    """
    The answers in the marker's order, with their group.
    """

    MARKS = "marks.json"
    """
    Whether each answer is right.
    """


def read_json(path: Path) -> object:
    """
    :return: What the file holds.
    """
    return json.loads(TextFile(path=path).read())


def write_json(path: Path, content: object) -> None:
    """
    :param content: What the file is to hold.
    """
    TextFile(path=path).write(text=json.dumps(content, indent=1) + "\n")


def draw(records: Path, materials: Path) -> None:
    """
    Draw the pull requests and write what the question writers and the readers get.
    """
    counted = [
        path
        for path in sorted(records.glob("*.pickle"))
        if read_record(path).observation.reached_names
    ]
    for path in sorted(random.Random(SEED).sample(counted, PULL_REQUESTS)):
        record = read_record(path)
        difference = subprocess.run(
            ["git", "diff", record.base, record.head],
            capture_output=True,
            encoding="utf-8",
            check=True,
        ).stdout
        document = document_of(record, "EntryFirst", PathAndNeighbours())
        page = FlowsPage(
            document=document, title=f"Pull request #{record.number}"
        ).html()
        page_path = materials / "pages" / f"{record.number}.html"
        page_path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=page_path).write(text=page)
        for group in ReaderGroup:
            directory = materials / group / str(record.number)
            directory.mkdir(parents=True, exist_ok=True)
            TextFile(path=directory / "change.diff").write(text=difference)
            if group is ReaderGroup.DIFF_AND_PAGE:
                TextFile(path=directory / "page.txt").write(text=page_text(page_path))
        writer = materials / "writer" / str(record.number)
        for side, commit in (("base", record.base), ("head", record.head)):
            archive = subprocess.run(
                ["git", "archive", commit], capture_output=True, check=True
            ).stdout
            with tarfile.open(fileobj=io.BytesIO(archive)) as files:
                files.extractall(writer / side, filter="data")
        TextFile(path=writer / "change.diff").write(text=difference)
        print(record.number, len(difference.splitlines()), "lines of diff")


def shuffle(directory: Path) -> None:
    """
    Write every answer beside its key in a random order that hides the groups.
    """
    key = read_json(directory / ReaderFile.KEY)
    answers = read_json(directory / ReaderFile.ANSWERS)
    random.Random(SEED).shuffle(answers)
    write_json(directory / ReaderFile.ORDER, answers)
    write_json(
        directory / ReaderFile.TO_MARK,
        [
            {
                "number": position,
                "pull_request": answer["pull_request"],
                "question": key[answer["pull_request"]][answer["question"]]["question"],
                "right_answer": key[answer["pull_request"]][answer["question"]][
                    "answer"
                ],
                "given_answer": answer["answer"],
            }
            for position, answer in enumerate(answers)
        ],
    )


def difference_in_points(rows: list[tuple[ReaderGroup, bool]]) -> float:
    """
    :param rows: The group and the mark of each answer.
    :return: By how many percentage points more answers were right with the page.
    """
    shares = {
        group: statistics.mean(right for each, right in rows if each == group)
        for group in ReaderGroup
    }
    return 100 * (shares[ReaderGroup.DIFF_AND_PAGE] - shares[ReaderGroup.DIFF])


def score(directory: Path) -> None:
    """
    Print the share right in each group, the difference and its range by chance.
    """
    marks = {
        mark["number"]: mark["right"]
        for mark in read_json(directory / ReaderFile.MARKS)
    }
    by_pull_request = defaultdict(list)
    by_question = defaultdict(list)
    for position, answer in enumerate(read_json(directory / ReaderFile.ORDER)):
        row = (ReaderGroup(answer["group"]), marks[position])
        by_pull_request[answer["pull_request"]].append(row)
        by_question[answer["question"]].append(row)
    rows = [row for each in by_pull_request.values() for row in each]
    for group in ReaderGroup:
        given = [right for each, right in rows if each == group]
        print(f"{group}: {sum(given)}/{len(given)} right, {statistics.mean(given):.1%}")
    observed = difference_in_points(rows)
    print(f"difference: {observed:.1f} points")
    for number, each in sorted(by_pull_request.items()):
        print(f"  #{number}: {difference_in_points(each):+.0f}")
    for number, each in sorted(by_question.items()):
        print(f"  question {number}: {difference_in_points(each):+.0f}")
    chance = random.Random(SEED)
    pull_requests = list(by_pull_request.values())
    drawn = sorted(
        difference_in_points(
            [
                row
                for each in chance.choices(pull_requests, k=len(pull_requests))
                for row in each
            ]
        )
        for _ in range(REPETITIONS)
    )
    print(
        f"95% range: {drawn[int(0.025 * REPETITIONS)]:.1f} to "
        f"{drawn[int(0.975 * REPETITIONS) - 1]:.1f} points"
    )
    as_large = 0
    for _ in range(REPETITIONS):
        shuffled = []
        for each in pull_requests:
            groups = [group for group, _ in each]
            chance.shuffle(groups)
            shuffled.extend(
                (group, right) for group, (_, right) in zip(groups, each, strict=True)
            )
        as_large += difference_in_points(shuffled) >= observed - 1e-9
    print(f"shuffled groups differ as much in {as_large / REPETITIONS:.2%} of draws")


if __name__ == "__main__":
    match sys.argv[1]:
        case "draw":
            draw(Path(sys.argv[2]), Path(sys.argv[3]))
        case "shuffle":
            shuffle(Path(sys.argv[2]))
        case "score":
            score(Path(sys.argv[2]))
