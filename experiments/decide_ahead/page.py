"""
Write ``questions.html``, the page that shows the past questions by kind, from ``data/``::

    python -m experiments.decide_ahead.page
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta

import jinja2

from basstler.orchestration.question_sorting import Handling
from basstler.text_file import TextFile
from experiments.decide_ahead.measure import (
    FirstRules,
    PlainRival,
    ReservedList,
    SettledRules,
    Share,
    Sorter,
)
from experiments.decide_ahead.past_questions import (
    End,
    ExperimentFile,
    Part,
    PastQuestion,
    WrittenDecision,
)


@dataclass(frozen=True, kw_only=True)
class KindOfQuestion:
    """
    The past questions the rules handle one way.
    """

    handling: Handling
    """
    What the rules do with them.
    """

    questions: tuple[PastQuestion, ...]
    """
    The questions, oldest first.
    """

    @property
    def count_of_end(self) -> Counter[End]:
        """
        How many of the questions ended each way.
        """
        return Counter(question.end for question in self.questions)


@dataclass(frozen=True, kw_only=True)
class SorterResult:
    """
    How one way to sort did on the questions whose answer is seen.
    """

    title: str
    """
    The way to sort, in words.
    """

    sorter: Sorter
    """
    The way to sort.
    """

    questions: tuple[PastQuestion, ...]
    """
    The questions with the owner's answer seen.
    """

    @property
    def changed(self) -> Share:
        """
        The share of what went ahead that the owner wanted otherwise.
        """
        return Share.of_changed(choices=self.sorter.ahead(choices=self.questions))

    @property
    def saved_hours(self) -> float:
        """
        The waiting it would have saved, in hours.
        """
        saved = (q.saved_waiting for q in self.sorter.ahead(choices=self.questions))
        return sum(filter(None, saved), start=timedelta()).total_seconds() / 3600


@dataclass(frozen=True, kw_only=True)
class QuestionsPage:
    """
    The page of the past questions.
    """

    questions: tuple[PastQuestion, ...]
    """
    The questions sessions put to the owner.
    """

    decisions: tuple[WrittenDecision, ...]
    """
    The decisions sessions took themselves.
    """

    @property
    def kinds(self) -> list[KindOfQuestion]:
        """
        The questions by what the rules do with them.
        """
        sorter = SettledRules()
        return [
            KindOfQuestion(
                handling=handling,
                questions=tuple(
                    q for q in self.questions if sorter.handling(choice=q) is handling
                ),
            )
            for handling in Handling
        ]

    def results(self, *, parts: tuple[Part, ...]) -> list[SorterResult]:
        """
        :param parts: The halves of the data to judge on.
        :return: How each way to sort did, the plain one first.
        """
        questions = tuple(
            q
            for q in self.questions
            if q.part in parts and q.owner_answered and q.was_changed is not None
        )
        return [
            SorterResult(title=title, sorter=sorter, questions=questions)
            for title, sorter in (
                ("Plain rule: start with the recommended option", PlainRival()),
                ("The command's rules", SettledRules()),
                ("The first rules, before they were settled", FirstRules()),
                ("basstler's list of choices kept for the user", ReservedList()),
            )
        ]

    def write(self) -> None:
        """
        Write the page beside its template.
        """
        environment = jinja2.Environment(
            autoescape=True,
            trim_blocks=True,
            lstrip_blocks=True,
            undefined=jinja2.StrictUndefined,
        )
        template = environment.from_string(
            TextFile(path=ExperimentFile.PAGE_TEMPLATE).read()
        )
        TextFile(path=ExperimentFile.PAGE).write(
            text=template.render(
                page=self,
                End=End,
                all_results=self.results(parts=tuple(Part)),
                newer_results=self.results(parts=(Part.NEWER,)),
                decisions_changed=Share.of_changed(choices=self.decisions),
            )
        )


if __name__ == "__main__":
    QuestionsPage(
        questions=PastQuestion.read_all(), decisions=WrittenDecision.read_all()
    ).write()
