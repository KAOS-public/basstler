"""
A made-up history and a made-up answer, in which it is known what must come out.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from ask import Question
from follow import Following, words_of
from records import PullRequest
from score import AnsweredPullRequest, place_correlation
from test_read_first import MadeUpRepository, changed_function, complex_function
from truth import CaseCollection

from basstler.text_file import TextFile


def test_rewritten_mistake_is_followed_to_its_writer(tmp_path: Path) -> None:
    """
    A pull request that only names an argument did not write the mistake.
    """
    repository = MadeUpRepository(tmp_path / "repository")
    for title, answer in (
        ("Add", "price(value, None)"),
        ("Name the arguments", "price(value=value, tax=None)"),
        ("Fix", "0"),
    ):
        text = complex_function("total", answer=answer)
        repository.merge(title=title, files={"source/part.py": text})
    found: list[PullRequest] = repository.pull_requests()
    collection = CaseCollection(repository.history, found)
    collection.collect()
    [case] = collection.cases
    origin = Following(repository.history, found).origin(case)
    assert (case.writer, origin.passed, origin.writer) == (1, (1,), 0)


def test_words_leave_out_argument_names_and_part_constants() -> None:
    """
    An option spelled as a constant has the words of the option.
    """
    assert words_of("run(option=GitOption.NAME_ONLY)") >= words_of("--name-only")
    assert "option" not in words_of("run(option=x)")


def test_functions_left_out_of_an_answer_come_last(tmp_path: Path) -> None:
    """
    The first place of a function counts, and an unknown number does not.
    """
    lines = "".join(f'{{"function": {it}, "mistake": "{it}"}}\n' for it in (3, 9, 1, 3))
    (tmp_path / "answers").mkdir()
    TextFile(path=tmp_path / "answers" / "one.jsonl").write(text=f"Here:\n{lines}")
    question = Question(name="one", run=1, order=0, positions=(5, 6, 7))
    assert [(it.function, it.mistake) for it in question.ranked(tmp_path)] == [
        (7, "3"),
        (5, "1"),
        (6, ""),
    ]


def test_model_number_is_the_average_of_its_runs() -> None:
    """
    One run reads the repaired function first, the other last.
    """
    functions = tuple(changed_function(lines=10) for _ in range(10))
    answered = (tuple(range(10)), tuple(reversed(range(10))))
    read = AnsweredPullRequest(functions, (0,), answered)
    assert read.reached()["model"] == pytest.approx(0.5)


def test_place_correlation_of_an_order_and_its_reverse() -> None:
    """
    The same order gives 1, the reverse -1.
    """
    assert place_correlation([1, 2, 3], [1, 2, 3]) == 1
    assert place_correlation([1, 2, 3], [3, 2, 1]) == -1
