"""
What basstler-review-triage adds to the default playbook.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.playbook.command_group import CommandGroup
from basstler.playbook.component import PlaybookComponent
from basstler.playbook.contribution import PackageContribution
from basstler.playbook.skill import Skill
from basstler.review_triage.command_line import review_triage_app
from basstler.session_tool import BuiltInTool, GitHubTool, SessionTool

# %% skills


@dataclass(frozen=True, kw_only=True)
class SetupReviewTriageSkill(Skill):
    """
    The ``/setup-review-triage`` skill.
    """

    @classproperty
    def title(cls) -> str:
        """
        :attr:`Skill.title`, worded as the imperative it is.
        """
        return "Set up the review triage's marking of files viewed"

    @classproperty
    def description(cls) -> str:
        return (
            "Set up marking a pull request's mechanical files viewed, from the "
            "user's own computer or from a repository's Actions, and walk the "
            "user through the steps only they can take. Invoke as "
            '"/setup-review-triage". Use when the user wants `basstler '
            "review-triage mark-viewed` to work, or when it failed."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.ASK_USER,
        )


@dataclass(frozen=True, kw_only=True)
class PullRequestReviewSkill(Skill):
    """
    The ``/pull-request-review`` skill.
    """

    @classproperty
    def description(cls) -> str:
        return (
            "Review a pull request by reading only what needs reading: triage out the "
            "files whose change is proven mechanical, check each rename once, review "
            "the rest and report the findings in the chat. Invoke as "
            '"/pull-request-review {pull-request-number}". Use when asked to review a '
            "pull request, above all one with many renames, moves or import changes."
        )

    @classproperty
    def added_tools(cls) -> tuple[SessionTool, ...]:
        return (
            BuiltInTool.RUN_SHELL_COMMAND,
            BuiltInTool.READ_FILE,
            BuiltInTool.SEARCH_FILE_CONTENTS,
            BuiltInTool.FIND_FILES,
            GitHubTool.READ_PULL_REQUEST,
        )


# %% contribution


@dataclass(frozen=True, kw_only=True)
class ReviewTriageContribution(PackageContribution):
    """
    The ``basstler review-triage`` commands, their setup skill and the skill reviewing
    with them.
    """

    @classproperty
    def playbook_components(cls) -> tuple[PlaybookComponent, ...]:
        return (
            CommandGroup(app=review_triage_app),
            SetupReviewTriageSkill(),
            PullRequestReviewSkill(),
        )
