"""
The texts the judge's model reads.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from basstler.render_common import TemplatePage


class JudgeTemplate(StrEnum):
    """
    The templates of the judge's questions and reports, by file name.
    """

    LEARNING_INSTRUCTIONS = "judge_learn.md.jinja"
    """
    How comments become a catalogue.
    """

    COMMENTS = "judge_comments.md.jinja"
    """
    The owner's comments, numbered.
    """

    PREDICTION_INSTRUCTIONS = "judge_predict.md.jinja"
    """
    How a change is judged, with the criteria to judge it by.
    """

    CHANGE = "judge_change.md.jinja"
    """
    A pull request's change.
    """

    SELECTION_INSTRUCTIONS = "judge_select.md.jinja"
    """
    How the predictions the owner is most likely to make are picked.
    """

    CANDIDATES = "judge_candidates.md.jinja"
    """
    The predictions to pick from, numbered.
    """

    COMPARISON_INSTRUCTIONS = "judge_compare.md.jinja"
    """
    How predictions are matched with the owner's comments.
    """

    COMPARED = "judge_comparison.md.jinja"
    """
    The predictions and the owner's comments, numbered.
    """

    GATE_INSTRUCTIONS = "judge_gates.md.jinja"
    """
    How a criterion becomes something a script checks.
    """

    GATE_MATERIAL = "judge_gate_material.md.jinja"
    """
    The criteria with their evidence, and the rules already checked.
    """

    JUDGEMENT_REPORT = "judge_judgement.md.jinja"
    """
    One judgement, for the owner to read.
    """

    COMPARISON_REPORT = "judge_report.md.jinja"
    """
    What the judge caught, missed and raised without need, for the owner to read.
    """

    def render(self, **context: Any) -> str:
        """
        :param context: The values the template substitutes, by name.
        :return: The text.
        """
        return TemplatePage.render_named_template(self.value, **context)
