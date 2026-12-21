"""
A language model giving the answers a test wrote for it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from basstler.json_model import ValidatedJSONModel
from basstler.review_judge.language_model import LanguageModel, ModelQuestion


@dataclass
class ScriptedModel(LanguageModel):
    """
    Answers each question with the scripted answer of the class it asks for, and records
    the questions and the files it could read.
    """

    answers: list[ValidatedJSONModel]
    """
    One answer for each class of answer asked for.
    """

    questions: list[ModelQuestion] = field(default_factory=list)
    """
    Every question asked, in order.
    """

    files_read: list[set[str]] = field(default_factory=list)
    """
    The names of the files each question that names a directory could read.
    """

    def answer[AnswerType: ValidatedJSONModel](
        self, question: ModelQuestion[AnswerType]
    ) -> AnswerType:
        self.questions.append(question)
        if question.readable_directory is not None:
            self.files_read.append(
                {path.name for path in question.readable_directory.iterdir()}
            )
        return next(
            answer for answer in self.answers if type(answer) is question.answer_type
        )
