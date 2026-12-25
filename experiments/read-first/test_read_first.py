"""
A made-up history in which the answer is known, run through every step but the readers.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from functions import PythonText
from history import Description, History, pull_requests
from measure import RANKINGS, Measurement, ReadPullRequest, measured
from records import (
    ChangedFunction,
    PullRequest,
    RepairedFunction,
    StoredRecord,
    Verdict,
)
from truth import READERS, CaseCollection, repaired_functions

from basstler.text_file import TextFile

# %% the made-up history

WRITERS = 8
"""
How many pull requests of the made-up history write a wrong function.
"""


def simple_function(name: str) -> str:
    """:return: A function without a branch."""
    steps = "".join(f"    step_{it} = {it}\n" for it in range(6))
    return f"def {name}():\n{steps}    return step_0\n\n\n"


def complex_function(name: str, *, answer: str) -> str:
    """:return: A function with branches, which gives *answer* at the end."""
    checks = "".join(f"    if value == {it}:\n        return {it}\n" for it in range(3))
    return f"def {name}(value):\n{checks}    return {answer}\n"


class MadeUpRepository:
    """
    A repository whose pull requests are written by the test.
    """

    def __init__(self, root: Path) -> None:
        """:param root: Where the repository is made."""
        self.root = root
        self.titles: list[str] = []
        root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "Start")
        self.git("tag", "start")

    def git(self, *arguments: str) -> None:
        """
        Run a git command as a made-up author.
        """
        author = ("-c", "user.name=Nobody", "-c", "user.email=nobody@example.com")
        subprocess.run(("git", "-C", self.root, *author, *arguments), check=True)

    def merge(self, *, title: str, files: dict[str, str]) -> None:
        """
        Merge a pull request that gives files a new text.
        """
        self.titles.append(title)
        self.git("checkout", "-q", "-b", f"branch-{len(self.titles)}")
        for path, text in files.items():
            (self.root / path).parent.mkdir(exist_ok=True)
            TextFile(path=self.root / path).write(text=text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", title)
        self.git("checkout", "-q", "main")
        message = f"Merge pull request #{len(self.titles)} from nobody/branch"
        self.git("merge", "-q", "--no-ff", f"branch-{len(self.titles)}", "-m", message)

    @property
    def history(self) -> History:
        """:return: What the pull requests brought."""
        return History(self.root, commits="start..main")

    def pull_requests(self) -> list[PullRequest]:
        """:return: The pull requests with their facts."""
        descriptions = {
            number: Description(
                number=number, title=title, body="", branch="", labels=()
            )
            for number, title in enumerate(self.titles, start=1)
        }
        return list(pull_requests(self.history, descriptions))


@pytest.fixture
def repository(tmp_path: Path) -> MadeUpRepository:
    """:return: A repository without a pull request."""
    return MadeUpRepository(tmp_path / "repository")


@pytest.fixture
def results(repository: MadeUpRepository, tmp_path: Path) -> Path:
    """
    :return: The results of a history in which the function that stands last and is the
        most complex is repaired, always.
    """
    for number in range(WRITERS):
        simple = "".join(simple_function(f"simple_{number}_{it}") for it in range(4))
        name = f"complex_{number}"
        for title, answer in (("Add a part", "None"), ("Fix a part", "value")):
            text = simple + complex_function(name, answer=answer)
            repository.merge(title=title, files={f"source/part_{number}.py": text})
    folder = tmp_path / "results"
    folder.mkdir()
    found = repository.pull_requests()
    collection = CaseCollection(repository.history, found)
    collection.collect()
    StoredRecord.write_all(found, path=folder / "pull_requests.jsonl")
    StoredRecord.write_all(collection.cases, path=folder / "cases.jsonl")
    for reader in READERS:
        verdicts = [
            Verdict(case=it.number, verdict="wrong", reason="made up")
            for it in collection.cases
        ]
        StoredRecord.write_all(verdicts, path=folder / f"reader_{reader}.jsonl")
    StoredRecord.write_all(repaired_functions(folder), path=folder / "repaired.jsonl")
    return folder


# %% the whole way


def test_repaired_function_last_and_most_complex(results: Path) -> None:
    """
    The most complex order finds every repaired function, the diff none.
    """
    halves, cut = measured(results)
    assert (len(halves["older"]), len(halves["newer"]), cut) == (
        *(WRITERS / 2, WRITERS / 2),
        1,
    )
    numbers = Measurement(halves["newer"]).numbers()
    assert numbers["e complex"] == 100
    assert numbers["a diff"] == 0


def test_only_what_both_readers_call_wrong_counts(results: Path) -> None:
    """
    A function one reader calls a changed wish is not repaired.
    """
    path = results / "reader_2.jsonl"
    first, *others = Verdict.read_all(path)
    wish = Verdict(case=first.case, verdict="wish", reason="made up")
    StoredRecord.write_all([wish, *others], path=path)
    assert (
        repaired_functions(results)
        == RepairedFunction.read_all(results / "repaired.jsonl")[1:]
    )


def test_line_moved_to_another_file_keeps_its_writer(
    repository: MadeUpRepository,
) -> None:
    """
    The pull request that only moved a line did not write it.
    """
    simple = "".join(simple_function(f"simple_{it}") for it in range(4))
    wrong, right = (complex_function("moving", answer=it) for it in ("None", "value"))
    repository.merge(title="Add", files={"source/old.py": simple + wrong})
    repository.merge(
        title="Move", files={"source/old.py": simple, "source/new.py": wrong}
    )
    repository.merge(title="Fix", files={"source/new.py": right})
    found = repository.pull_requests()
    collection = CaseCollection(repository.history, found)
    collection.collect()
    assert found[1].functions == ()
    assert [(it.writer, it.position) for it in collection.cases] == [(0, 4)]


# %% the facts


def test_function_named_only_through_another_is_reached(
    repository: MadeUpRepository,
) -> None:
    """
    A test reaches what the function it names calls.
    """
    source = "def inner():\n    pass\n\ndef outer():\n    inner()\n\ndef lonely():\n    pass\n"
    test = "from source.part import outer\n\ndef test_outer():\n    outer()\n"
    repository.merge(
        title="Add", files={"source/part.py": source, "tests/test_part.py": test}
    )
    [pull_request] = repository.pull_requests()
    assert {it.qualified_name: it.is_reached for it in pull_request.functions} == {
        "inner": True,
        "outer": True,
        "lonely": False,
    }


def test_complexity_counts_every_way() -> None:
    """
    A branch, a part of a condition and a filter count one each.
    """
    text = "def f(a):\n    if a and a[0]:\n        return [b for b in a if b]\n"
    [function] = PythonText(text).functions
    assert function.complexity == 4


# %% the measure


def changed_function(*, lines: int, complexity: int = 1) -> ChangedFunction:
    """:return: A new function."""
    return ChangedFunction(
        path="part.py",
        qualified_name="function",
        line_count=lines,
        changed_lines=lines,
        complexity=complexity,
        is_new=True,
        is_reached=True,
        file_repairs=0,
    )


def test_function_read_in_part_counts_in_part() -> None:
    """
    The reader stops inside a function when the time ends.
    """
    functions = (changed_function(lines=20), changed_function(lines=80))
    read = ReadPullRequest(functions, (0, 1))
    assert read.shares_read([0, 1]) == [1, 0.125]


def test_knowing_every_mistake_is_bounded_by_the_time() -> None:
    """
    Two wrong functions of half the lines each cannot both be read.
    """
    functions = (changed_function(lines=50), changed_function(lines=50))
    assert ReadPullRequest(functions, (0, 1)).most_reachable == 0.6


def test_labels_swapped_by_line_give_chance() -> None:
    """
    No order knows a mistake that was put anywhere.
    """
    functions = tuple(changed_function(lines=it, complexity=it) for it in range(1, 40))
    swapped = Measurement([ReadPullRequest(functions, (3,))] * 20).swapped(by_line=True)
    assert set(swapped) == {*RANKINGS, "b chance"}
    assert list(swapped.values()) == pytest.approx([30] * len(swapped), abs=1.5)
