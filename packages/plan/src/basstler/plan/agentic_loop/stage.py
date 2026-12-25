"""
The stages of an agentic loop, and which session a finished stage starts next.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from enum import StrEnum

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.github.repository import PullRequestReference, Repository
from basstler.json_model import ValidatedJSONModel
from basstler.plan.agentic_loop.exceptions import NoBranchCheckedOutError
from basstler.plan.agentic_loop.settings import LoopSettings
from basstler.plan.branch_state import BranchStateFiles
from basstler.plan.locations import PlanStateLocation
from basstler.plan.skills import PlanItemResolveSkill, PlanItemReviewSkill
from basstler.playbook.skill import Skill, SkillInvocation
from basstler.text_file import TextFile

# %% the stages a loop starts sessions for


class LoopStage(StrEnum):
    """
    A stage of the loop that runs in a session of its own.
    """

    REVIEW = "review"
    """
    The pull request is reviewed, and every finding posted on it.
    """

    RESOLVE = "resolve"
    """
    The findings of the last review are addressed.
    """

    @property
    def skill(self) -> type[Skill]:
        """
        The skill a session of this stage runs.
        """
        match self:
            case LoopStage.REVIEW:
                return PlanItemReviewSkill
            case LoopStage.RESOLVE:
                return PlanItemResolveSkill


class LoopEnd(StrEnum):
    """
    Why a finished stage starts no further session.
    """

    TURNED_OFF = "turned_off"
    """
    The loop is not on for this run.
    """

    NOTHING_FOUND = "nothing_found"
    """
    The last review left no finding unresolved.
    """

    ROUNDS_USED_UP = "rounds_used_up"
    """
    The pull request had :attr:`LoopSettings.maximum_review_rounds` reviews.
    """


# %% the next session


@dataclass(frozen=True, kw_only=True)
class LoopPullRequest(PullRequestReference):
    """
    A pull request a loop works on, with the branch its sessions check out.
    """

    branch: str
    """
    The name of the pull request's head branch.
    """

    @classmethod
    def checked_out(cls, *, git: GitCommandRunner, number: int) -> LoopPullRequest:
        """
        :param git: A checkout of the pull request's head branch.
        :param number: The pull request's number.
        :return: The pull request, on the repository ``origin`` points at.
        :raises NoBranchCheckedOutError: If the checkout is of no branch.
        """
        branch = git.checked_out_branch()
        if not branch:
            raise NoBranchCheckedOutError(directory=git.working_directory)
        return cls(
            repository=Repository.from_configured_remote(git=git),
            number=number,
            branch=branch,
        )


class NextSession(ValidatedJSONModel):
    """
    A session the loop starts on one pull request.
    """

    stage: LoopStage
    """
    The stage the session runs.
    """

    repository: Repository
    """
    The repository the pull request is opened on.
    """

    branch: str
    """
    The name of the pull request's head branch, which the session checks out.
    """

    pull_request_number: int
    """
    The pull request's number.
    """

    review_round: int
    """
    The review the session runs, or resolves, counting from 1.
    """

    loop_requested: bool = False
    """
    Whether the finished run asked for the loop itself, so the session asks for it too
    instead of reading the user's setting.
    """

    @property
    def title(self) -> str:
        """
        The session's title in the user's session list.
        """
        return f"{self.stage.skill.skill_name} #{self.pull_request_number}"

    @property
    def prompt(self) -> str:
        """
        The session's first message, which invokes its stage's skill.
        """
        return StageInvocation(session=self).command_line


class StageArgument(StrEnum):
    """
    The arguments a stage's skill reads as ``name=value``.
    """

    ROUND = "round"
    """
    The review the stage runs or resolves.
    """

    LOOP = "loop"
    """
    Whether the run asks for the loop, whatever the user's setting.
    """


@dataclass(frozen=True, kw_only=True)
class StageInvocation(SkillInvocation):
    """
    The run of a stage's skill that a session of the loop starts with.
    """

    session: NextSession
    """
    The session.
    """

    @property
    def skill(self) -> type[Skill]:
        """
        :attr:`SkillInvocation.skill`: the skill of the session's stage.
        """
        return self.session.stage.skill

    @property
    def arguments(self) -> tuple[str, ...]:
        loop = (f"{StageArgument.LOOP}=on",) if self.session.loop_requested else ()
        return (
            str(self.session.pull_request_number),
            f"{StageArgument.ROUND}={self.session.review_round}",
            *loop,
        )


# %% finished stages


@dataclass(frozen=True, kw_only=True)
class StageCompletion(ABC):
    """
    A stage that finished on one pull request.
    """

    pull_request: LoopPullRequest
    """
    The pull request the stage worked on.
    """

    review_round: int
    """
    The review the stage belongs to: ``0`` before the first one.
    """

    @abstractmethod
    def successor(self, *, maximum_review_rounds: int) -> NextSession | LoopEnd:
        """
        :param maximum_review_rounds: The most reviews the pull request gets.
        :return: The session the loop starts next, or why it starts none.
        """

    def next_session(self, *, stage: LoopStage, review_round: int) -> NextSession:
        """
        :param stage: The stage the next session runs.
        :param review_round: The review it runs or resolves.
        :return: That session, on this stage's pull request.
        """
        return NextSession(
            stage=stage,
            repository=self.pull_request.repository,
            branch=self.pull_request.branch,
            pull_request_number=self.pull_request.number,
            review_round=review_round,
        )


@dataclass(frozen=True, kw_only=True)
class ChangesCompletion(StageCompletion):
    """
    A kickoff or a resolve that pushed changes to the pull request, which the next
    review reads.
    """

    def successor(self, *, maximum_review_rounds: int) -> NextSession | LoopEnd:
        if self.review_round >= maximum_review_rounds:
            return LoopEnd.ROUNDS_USED_UP
        return self.next_session(
            stage=LoopStage.REVIEW, review_round=self.review_round + 1
        )


@dataclass(frozen=True, kw_only=True)
class ReviewCompletion(StageCompletion):
    """
    A review whose findings are posted on the pull request.
    """

    findings: int
    """
    How many findings are unresolved on the pull request, those of earlier reviews included.
    """

    def successor(self, *, maximum_review_rounds: int) -> NextSession | LoopEnd:
        if self.findings == 0:
            return LoopEnd.NOTHING_FOUND
        return self.next_session(
            stage=LoopStage.RESOLVE, review_round=self.review_round
        )


# %% the loop


class LoopStep(ValidatedJSONModel):
    """
    What the loop does after a finished stage, as the stage's command prints it.
    """

    next_session: NextSession | None = None
    """
    The session that starts when the turn ends, ``None`` when none does.
    """

    loop_end: LoopEnd | None = None
    """
    Why no session starts, ``None`` when one does.
    """

    @classmethod
    def from_successor(cls, *, successor: NextSession | LoopEnd) -> LoopStep:
        """
        :param successor: What the loop starts next, or why it starts nothing.
        :return: The step it stands for.
        """
        if isinstance(successor, LoopEnd):
            return cls(loop_end=successor)
        return cls(next_session=successor)


@dataclass(frozen=True, kw_only=True)
class AgenticLoop:
    """
    The loop as one run sees it: the user's setting, and what the run asked for.
    """

    settings: LoopSettings
    """
    The user's setting.
    """

    requested: bool | None = None
    """
    Whether this run asked for the loop on or off, overriding the setting; ``None``
    when it asked for neither.
    """

    @property
    def enabled(self) -> bool:
        """
        Whether a finished stage starts the next stage's session in this run.
        """
        return self.settings.enabled if self.requested is None else self.requested

    def successor(self, *, completion: StageCompletion) -> NextSession | LoopEnd:
        """
        :param completion: The stage that finished.
        :return: The session the loop starts next, or why it starts none.
        """
        if not self.enabled:
            return LoopEnd.TURNED_OFF
        successor = completion.successor(
            maximum_review_rounds=self.settings.maximum_review_rounds
        )
        if isinstance(successor, LoopEnd):
            return successor
        return replace(successor, loop_requested=bool(self.requested))


# %% the session waiting for the turn's end


@dataclass(frozen=True, kw_only=True)
class PendingSessions(BranchStateFiles):
    """
    The sessions finished stages ask the end of their turn to start, each kept for the
    branch it works on.
    """

    @classproperty
    def directory_location(cls) -> PlanStateLocation:
        return PlanStateLocation.AGENTIC_LOOP_NEXT_SESSIONS

    def record(self, *, session: NextSession) -> None:
        """
        :param session: The session to start when the turn ends.
        """
        path = self.path_for(branch=session.branch)
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(text=json.dumps(session.to_json()))

    def take(self) -> NextSession | None:
        """
        :return: The session recorded for the checked-out branch, which is no longer
            recorded afterwards; ``None`` when none is or no branch is checked out.
        """
        branch = self.git.checked_out_branch()
        path = self.path_for(branch=branch)
        if not branch or not path.is_file():
            return None
        session = NextSession.from_json(data=json.loads(TextFile(path=path).read()))
        path.unlink()
        return session
