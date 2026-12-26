"""
The create-session call that starts a plan item's session under an orchestrator session.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from basstler.class_property import classproperty
from basstler.json_model import JSONSerializable
from basstler.orchestration.delegation import Delegation
from basstler.plan.contribution import PlanItemKickoffSkill
from basstler.playbook.skill import SkillInvocation

# %% the first message


@dataclass(frozen=True)
class PlanItemKickoffInvocation(SkillInvocation):
    """
    A run of ``/plan-item-kickoff`` on one plan item.
    """

    plan_id: str
    """
    The plan the item belongs to.
    """

    item_identifier: str
    """
    The item started.
    """

    @classproperty
    def skill(cls) -> type[PlanItemKickoffSkill]:
        return PlanItemKickoffSkill

    @property
    def arguments(self) -> tuple[str, ...]:
        return (self.plan_id, self.item_identifier)


# %% the call


@dataclass(frozen=True)
class ChildSessionStart(JSONSerializable):
    """
    The arguments of the ``create_session`` call that starts a child session of an
    orchestrator session.
    """

    first_message: SkillInvocation
    """
    The skill the child runs first.
    """

    delegation: Delegation
    """
    The user's delegation the child's system prompt carries.
    """

    def to_json(self) -> dict[str, Any]:
        return {
            "prompt": self.first_message.command_line,
            "append_system_prompt": self.delegation.system_prompt_text,
        }
