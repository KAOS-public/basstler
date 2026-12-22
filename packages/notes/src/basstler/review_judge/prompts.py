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

    CONCERN_INSTRUCTIONS = "judge_concerns.md.jinja"
    """
    How the concern behind each comment is read.
    """

    CONCERNS = "judge_concern_list.md.jinja"
    """
    The concerns, numbered.
    """

    SORTING_INSTRUCTIONS = "judge_sort.md.jinja"
    """
    How each concern finds its criteria.
    """

    LEARNING_INSTRUCTIONS = "judge_learn.md.jinja"
    """
    How concerns become a catalogue.
    """

    COMMENTS = "judge_comments.md.jinja"
    """
    The owner's comments, numbered.
    """

    PREDICTION_INSTRUCTIONS = "judge_predict.md.jinja"
    """
    How a change is judged, with the criteria to judge it by.
    """

    DESIGN_INSTRUCTIONS = "judge_design.md.jinja"
    """
    How the design of a whole change is judged.
    """

    OUTLINE = "judge_outline.md.jinja"
    """
    The files a change touches and what it defines in them.
    """

    CHANGE = "judge_change.md.jinja"
    """
    A pull request's change.
    """

    CHECKING_INSTRUCTIONS = "judge_check.md.jinja"
    """
    How the few points worth raising are checked and picked.
    """

    CANDIDATES = "judge_candidates.md.jinja"
    """
    The comments and decisions to pick from.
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
