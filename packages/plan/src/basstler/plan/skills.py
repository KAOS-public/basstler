"""
The skills basstler-plan ships, which create, start and work the items of a plan.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.playbook.skill import ProcedureStep, Skill, SkillPart
from basstler.session_tool import BuiltInTool, CloudSessionTool, GitHubTool, SessionTool

# %% skills


@dataclass(frozen=True, kw_only=True)
class AddPlanItemSkill(Skill):
    """
    The ``/add-plan-item`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Decide where new work belongs - folded into an unlanded item, a new "
            "item, a new plan, or untracked - and propose it via plan mode "
            'without writing code. Invoke as "/add-plan-item {description of the '
            'work}". Use when asked where new work goes, to add a plan item, or '
            "whether it should be its own PR."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.SEARCH_FILE_CONTENTS,
            BuiltInTool.FIND_FILES,
            BuiltInTool.ASK_USER,
            BuiltInTool.RUN_SKILL,
            BuiltInTool.ENTER_PLAN_MODE,
            BuiltInTool.EXIT_PLAN_MODE,
            GitHubTool.LIST_PULL_REQUESTS,
            GitHubTool.READ_PULL_REQUEST,
            GitHubTool.READ_REPOSITORY_FILE,
            GitHubTool.READ_ISSUE,
            CloudSessionTool.SUBSCRIBE_PULL_REQUEST_ACTIVITY,
        )


@dataclass(frozen=True, kw_only=True)
class PlanCreateSkill(Skill):
    """
    The ``/plan-create`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Create a multi-PR plan on the personal-notes branch, or migrate a "
            "roadmap doc into one, which publishes its page on the plan site. "
            'Invoke as "/plan-create {plan-id}". Use when asked to start tracking'
            " work as a plan."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.WRITE_FILE,
            BuiltInTool.SEARCH_FILE_CONTENTS,
            BuiltInTool.FIND_FILES,
            BuiltInTool.ASK_USER,
            BuiltInTool.RUN_SKILL,
            GitHubTool.LIST_PULL_REQUESTS,
            GitHubTool.READ_PULL_REQUEST,
            GitHubTool.WRITE_ISSUE,
            GitHubTool.CREATE_PULL_REQUEST,
            CloudSessionTool.SUBSCRIBE_PULL_REQUEST_ACTIVITY,
        )


@dataclass(frozen=True, kw_only=True)
class PlanItemKickoffSkill(Skill):
    """
    The ``/plan-item-kickoff`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Start one tracked plan item: gather its context, open its branch and"
            " draft PR, record it, then plan or implement per the execution mode."
            ' Invoke as "/plan-item-kickoff {plan-id} {item-id}". Use from a plan'
            ' page\'s "Start now" link or when asked to start or kick off an item.'
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.SEARCH_FILE_CONTENTS,
            BuiltInTool.FIND_FILES,
            BuiltInTool.EDIT_FILE,
            BuiltInTool.WRITE_FILE,
            BuiltInTool.ASK_USER,
            BuiltInTool.RUN_SKILL,
            BuiltInTool.ENTER_PLAN_MODE,
            BuiltInTool.EXIT_PLAN_MODE,
            GitHubTool.LIST_PULL_REQUESTS,
            GitHubTool.READ_PULL_REQUEST,
            GitHubTool.READ_REPOSITORY_FILE,
            GitHubTool.CREATE_PULL_REQUEST,
            GitHubTool.UPDATE_PULL_REQUEST,
            CloudSessionTool.SUBSCRIBE_PULL_REQUEST_ACTIVITY,
            GitHubTool.READ_ISSUE,
        )


@dataclass(frozen=True, kw_only=True)
class PlanItemModeSkill(Skill):
    """
    The ``/plan-item-mode`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Pin whether kickoff and resolve implement directly (auto), present a"
            " plan first (plan), or ask each time (ask). Invoke as "
            '"/plan-item-mode {auto|plan|ask} [kickoff|resolve|both]". Use when '
            "the user states a standing preference about being asked."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
        )


@dataclass(frozen=True, kw_only=True)
class PullRequestResolveSkill(Skill):
    """
    The ``/pull-request-resolve`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Resolve what stalls a pull request - conflicts, CI, review threads, "
            "upstream reviews - on its existing branch, per the execution mode. "
            'Invoke as "/pull-request-resolve {pull-request-number}". Use when asked '
            "to resolve, unblock or resume a pull request no plan tracks."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.SEARCH_FILE_CONTENTS,
            BuiltInTool.FIND_FILES,
            BuiltInTool.EDIT_FILE,
            BuiltInTool.WRITE_FILE,
            BuiltInTool.ASK_USER,
            BuiltInTool.RUN_SKILL,
            BuiltInTool.ENTER_PLAN_MODE,
            BuiltInTool.EXIT_PLAN_MODE,
            GitHubTool.LIST_PULL_REQUESTS,
            GitHubTool.READ_PULL_REQUEST,
            GitHubTool.READ_REPOSITORY_FILE,
            GitHubTool.UPDATE_PULL_REQUEST,
            CloudSessionTool.SUBSCRIBE_PULL_REQUEST_ACTIVITY,
        )

    @classproperty
    def steps(cls) -> tuple[ProcedureStep, ...]:
        """
        :attr:`Skill.steps`: gathering, choosing the mode, planning and carrying out.
        """
        return (
            ProcedureStep.GATHERING,
            ProcedureStep.MODE,
            ProcedureStep.PLANNING,
            ProcedureStep.CARRYING_OUT,
        )


@dataclass(frozen=True, kw_only=True)
class PlanItemGatheringPart(SkillPart):
    """
    Reading a plan item's brief and its plan's tracking issue.
    """

    @classproperty
    def required_tools(cls) -> tuple[SessionTool, ...]:
        return (GitHubTool.READ_ISSUE,)

    @classproperty
    def extended_steps(cls) -> tuple[ProcedureStep, ...]:
        return (ProcedureStep.GATHERING,)


@dataclass(frozen=True, kw_only=True)
class PlanItemRecordPart(SkillPart):
    """
    Keeping a plan item's entry in its plan to what is true now.
    """

    @classproperty
    def required_tools(cls) -> tuple[SessionTool, ...]:
        return ()

    @classproperty
    def extended_steps(cls) -> tuple[ProcedureStep, ...]:
        return (ProcedureStep.PLANNING, ProcedureStep.CARRYING_OUT)


@dataclass(frozen=True, kw_only=True)
class PlanItemResolveSkill(
    PullRequestResolveSkill, PlanItemGatheringPart, PlanItemRecordPart
):
    """
    The ``/plan-item-resolve`` skill, which resolves a pull request with its plan item's
    context.
    """

    @classproperty
    def description(cls) -> str:
        """
        :attr:`PullRequestResolveSkill.description`, for an item of a plan.
        """
        return (
            "Resolve what stalls an underway plan item - conflicts, CI, review "
            "threads, tracking-issue discussion - on its existing branch, per the"
            ' execution mode. Invoke as "/plan-item-resolve {plan-id} {item-id}" '
            'or "/plan-item-resolve {pull-request-number}". Use from a plan '
            "page's Resolve/Resume/Reconsider link or when asked to resolve, "
            "unblock or resume an item."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        """
        :attr:`PullRequestResolveSkill.added_tools`: starting the review an agentic loop
        runs next.
        """
        return (CloudSessionTool.CREATE_SESSION,)


@dataclass(frozen=True, kw_only=True)
class PlanItemReviewSkill(Skill):
    """
    The ``/plan-item-review`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Review a plan item's pull request: post its bugs and the repository's "
            "code-rule violations as inline review comments, for plan-item-resolve to "
            'address. Invoke as "/plan-item-review {pull-request-number}". Use when an '
            "agentic loop starts it, or when asked to review an item's pull request."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.SEARCH_FILE_CONTENTS,
            BuiltInTool.FIND_FILES,
            BuiltInTool.RUN_SKILL,
            GitHubTool.READ_PULL_REQUEST,
            GitHubTool.WRITE_PULL_REQUEST_REVIEW,
            GitHubTool.COMMENT_IN_PULL_REQUEST_REVIEW,
            CloudSessionTool.CREATE_SESSION,
        )


@dataclass(frozen=True, kw_only=True)
class PlanItemLoopSkill(Skill):
    """
    The ``/plan-item-loop`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Turn the agentic loop on or off: a finished kickoff starts a review "
            "session, a review with findings starts a resolve session, and a resolve "
            "starts the next review, up to a number of rounds. Invoke as "
            '"/plan-item-loop {on|off} [rounds={n}]". Use when the user wants finished '
            "items reviewed and resolved by sessions of their own."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (BuiltInTool.RUN_SHELL_COMMAND,)


@dataclass(frozen=True, kw_only=True)
class PlanRecommendModelsSkill(Skill):
    """
    The ``/plan-recommend-models`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Judge and set the difficulty of plan items, which decides the model "
            'and effort each is recommended on. Invoke as "/plan-recommend-models '
            '{plan-id} [{item-id}...]". Use when session start lists items '
            "without a recommended model, and from plan-create and add-plan-item "
            "when they add items."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
        )
