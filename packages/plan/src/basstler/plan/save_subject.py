"""
The commits by which basstler saves a plan on the notes branch.
"""

from __future__ import annotations

from enum import StrEnum

# %% the subjects


class PlanSaveSubject(StrEnum):
    """
    The subject of each kind of commit that saves a plan, the plan's id left open.
    """

    UPDATED = "Update plan manifest for {plan_identifier}"
    """
    Someone saved the plan, with the plugin's ``save-plan.sh``.
    """

    MERGED_ITEMS_RECORDED = "Record merged plan items"
    """
    The items whose pull requests merged left every plan.
    """

    CORRECTED = "Correct plan {plan_identifier}"
    """
    A correction that needs no one's word was made.
    """

    @classmethod
    def is_of_save(cls, *, subject: str, plan_identifier: str) -> bool:
        """
        :param subject: The first line of a commit's message.
        :param plan_identifier: A plan the commit changed.
        :return: Whether the commit saved that plan.
        """
        return subject in {
            member.format(plan_identifier=plan_identifier) for member in cls
        }
