"""
The pilot's own steps on twelve fresh questions, drawn with a new seed.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "code-questions"))

import pilot
from questions import DrawnQuestion, QuestionDraw

QUESTION_LEFT_OUT = {
    "basstler": "basstler-hypothetical-2",
    "krrood": "krrood-hypothetical-1",
}
"""
Fixed before the draw: basstler is asked about a rename and krrood about a default, so
that each class has one question per repository.
"""


class SecondDraw(QuestionDraw):
    """
    One question of each class, six per repository.
    """

    def draw(self) -> Iterator[DrawnQuestion]:
        """
        The questions kept.
        """
        self.questions_per_class = 1
        left_out = QUESTION_LEFT_OUT[self.copy.name]
        for drawn in super().draw():
            if drawn.question.identifier != left_out:
                yield drawn


pilot.SEED = "static knowledge, draw 2"
pilot.QuestionDraw = SecondDraw

if __name__ == "__main__":
    pilot.main()
