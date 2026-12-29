"""
Fast-forward the base branch sessions start from, and the fork's copy of it, to the
upstream this fork tracks.
"""

from __future__ import annotations

import shlex
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import groupby
from pathlib import Path

from basstler.bash import LocatedProgram
from basstler.credential_redaction import CredentialRedaction
from basstler.exit_codes import CommandFailure
from basstler.git.commands import GitCommandResult, GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.client import GitHubAttemptReader
from basstler.github.repository import MalformedRepositoryError, Repository
from basstler.maintenance.fast_forward import (
    FastForwardOutcome,
    ForkBaseFastForward,
    RefusedPushHandling,
)
from basstler.github.repository_visibility import ReaderWithoutCredential
from basstler.maintenance.push_visibility import PushVisibilityGuard
from basstler.stack.settings import Configuration
from basstler.git_vocabulary.option import GitOption

FOLLOW_UP_ROW_INDENT = "    "
"""
What each row under the outcome is indented by, matching the setup line's rows.
"""

NO_MATCHING_REFERENCES_STATUS = 2
"""
The status ``git ls-remote --exit-code`` exits with when the remote has none of the refs
asked for.
"""

THIS_REPOSITORY = "."
"""
What git calls the repository it runs in where it expects a remote.
"""


class BaseOutcome(StrEnum):
    """
    What became of this clone's copy of the upstream's base branch.
    """

    NOT_SYNCED = "not-synced"
    """
    No upstream could be resolved, so there was nothing to catch up with.
    """

    UPSTREAM_UNREACHABLE = "upstream-unreachable"
    """
    The upstream is named but could not be fetched, so how stale the clone is stays
    unknown.
    """

    DIVERGED = "diverged"
    """
    The base carries commits the upstream does not, which a fast-forward cannot
    reconcile and a force push must never resolve.
    """

    LOCAL_UPDATE_REFUSED = "local-update-refused"
    """
    Git refused to move the base, which stays where it was.
    """

    CURRENT = "current"
    """
    The base already carried the upstream's tip.
    """

    FAST_FORWARDED = "fast-forwarded"
    """
    The base was behind and has been brought up to the upstream's tip.
    """

    @property
    def carries_upstream_tip(self) -> bool:
        """
        :return: Whether the base ends the pass at the upstream's tip.
        """
        return self in {BaseOutcome.CURRENT, BaseOutcome.FAST_FORWARDED}


@dataclass(frozen=True, kw_only=True)
class BranchMove(ABC):
    """
    The git command that moved a branch, or was refused.
    """

    worktree: Path
    """
    The directory git ran in: the worktree that has the branch checked out, if any has.
    """

    command: GitCommandResult
    """
    The finished command.
    """

    listed_file_limit: int = 5
    """
    How many files of each list git prints the refusal names before it counts the rest.
    """

    @property
    @abstractmethod
    def arguments_by_hand(self) -> tuple[str, ...]:
        """
        :return: The git subcommand and its arguments that move the branch later, and
            refuse to where that would lose something.
        """

    @property
    @abstractmethod
    def way_past_the_refusal(self) -> str:
        """
        :return: What to do about the refusal, ending in the command to run.
        """

    @property
    def command_line(self) -> str:
        """
        :return: The command that moves the branch later, as it is typed in any
            directory.
        """
        return shlex.join(
            [
                LocatedProgram.GIT,
                GitOption.DIRECTORY,
                self.worktree.as_posix(),
                *self.arguments_by_hand,
            ]
        )

    @property
    def refusal(self) -> str:
        """
        :return: What git said when it refused, in one line with the files it lists
            quoted, and what to do about it.
        """
        said = []
        for lists_files, lines in groupby(
            self.command.error_output.splitlines(),
            key=lambda line: line.startswith("\t"),
        ):
            texts = [line.strip() for line in lines]
            if not lists_files:
                said += texts
                continue
            said += [f"'{file}'" for file in texts[: self.listed_file_limit]]
            if len(texts) > self.listed_file_limit:
                said.append(f"and {len(texts) - self.listed_file_limit} more")
        return (
            f"git said in '{self.worktree.as_posix()}': {' '.join(said)} - "
            f"{self.way_past_the_refusal}"
        )


@dataclass(frozen=True, kw_only=True)
class CheckedOutBranchMove(BranchMove):
    """
    The move of a branch a worktree has checked out, together with its files.
    """

    @property
    def arguments_by_hand(self) -> tuple[str, ...]:
        return self.command.arguments

    @property
    def way_past_the_refusal(self) -> str:
        return (
            f"move any files in the way away first, then run: {self.command_line} "
            "(a plain 'git merge' would write over a file git ignores)"
        )


@dataclass(frozen=True, kw_only=True)
class ReferenceMove(BranchMove):
    """
    The move of a branch no worktree has checked out.
    """

    reference: UnresolvedRevision
    """
    The branch's full reference.
    """

    tip: GitCommit
    """
    The commit the branch is to point at.
    """

    @property
    def arguments_by_hand(self) -> tuple[str, ...]:
        """
        A push within the clone, which only moves the branch forward and refuses once a
        worktree has it checked out.
        """
        return (
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            GitOption.NO_VERIFY,
            GitOption.RECEIVE_PACK_REFUSING_A_CHECKED_OUT_BRANCH,
            THIS_REPOSITORY,
            f"{self.tip}:{self.reference}",
        )

    @property
    def way_past_the_refusal(self) -> str:
        return f"once that is solved, run: {self.command_line}"


@dataclass(frozen=True, kw_only=True)
class DefaultBranchReport:
    """
    What one catching-up pass did, and what it leaves for the session to do.
    """

    outcome: BaseOutcome
    """
    What became of this clone's copy of the base.
    """

    base_branch: str = ""
    """
    The branch caught up, as the upstream names it.
    """

    upstream: str = ""
    """
    The upstream, as ``owner/name``.
    """

    reason: str = ""
    """
    Why nothing was synced, in the words the resolution refused with.
    """

    commits_behind: int = 0
    """
    How many commits this clone's base was behind the upstream.
    """

    fork_remote: str = ""
    """
    The remote the fork's copy was published to.
    """

    fork_fast_forward: FastForwardOutcome | None = None
    """
    What became of the fork's copy, absent when it was not attempted.
    """

    checked_out_branch: str = ""
    """
    The branch the session is on, empty when it is the base or no branch at all.
    """

    checked_out_branch_fast_forwarded: int = 0
    """
    How many commits the checked-out branch was fast-forwarded onto the base.
    """

    checked_out_branch_behind: int = 0
    """
    How many commits the checked-out branch is still behind the base.
    """

    refused_move: BranchMove | None = None
    """
    The fast-forward of the base or the checked-out branch that git refused, ``None``
    when it refused none.
    """

    dropped_tracking_reference: str = ""
    """
    The tracking ref of the fast-forwarded branch that was deleted because the fork has
    no such branch, empty when none was.
    """

    @property
    def outcome_line(self) -> str:
        """
        :return: The first line of the report, saying what became of the base.
        """
        match self.outcome:
            case BaseOutcome.NOT_SYNCED:
                return f"not synced - {self.reason}"
            case BaseOutcome.UPSTREAM_UNREACHABLE:
                return f"'{self.base_branch}' left as it is - {self.upstream} is unreachable"
            case BaseOutcome.DIVERGED:
                return (
                    f"'{self.base_branch}' has commits {self.upstream} does not - "
                    f"left as it is, nothing force-pushed"
                )
            case BaseOutcome.LOCAL_UPDATE_REFUSED:
                return (
                    f"'{self.base_branch}' is behind {self.upstream} but git refused to "
                    f"move it - left as it is. {self.refused_move.refusal}"
                )
            case BaseOutcome.CURRENT:
                return f"'{self.base_branch}' already matches {self.upstream}"
            case BaseOutcome.FAST_FORWARDED:
                return (
                    f"'{self.base_branch}' fast-forwarded {self.commits_behind} "
                    f"commit(s) to {self.upstream}"
                )

    @property
    def follow_up_rows(self) -> tuple[str, ...]:
        """
        :return: What is left for the session to do, one row each.
        """
        rows = []
        match self.fork_fast_forward:
            case FastForwardOutcome.PUSHED:
                rows.append(f"pushed it to '{self.fork_remote}', which was behind")
            case FastForwardOutcome.PUSH_REFUSED:
                rows.append(
                    f"pushing it to '{self.fork_remote}' was refused - the fork is "
                    f"still behind, so the next clone starts stale"
                )
            case FastForwardOutcome.REFUSED_WIDER_VISIBILITY:
                rows.append(
                    f"'{self.fork_remote}' is not known to be as private as "
                    f"{self.upstream}, so the base was not pushed there - push it by "
                    f"hand once that is confirmed"
                )
            case FastForwardOutcome.REFUSED_NOT_FAST_FORWARD:
                rows.append(
                    f"'{self.fork_remote}' has commits {self.upstream} does not - left "
                    f"as it is, nothing force-pushed, so the next clone starts stale"
                )
            case None if self.outcome.carries_upstream_tip:
                rows.append(
                    f"no upstream is named, so this follows '{self.fork_remote}' itself"
                )
        if self.checked_out_branch_fast_forwarded:
            rows.append(
                f"fast-forwarded '{self.checked_out_branch}' "
                f"{self.checked_out_branch_fast_forwarded} commit(s) onto "
                f"'{self.base_branch}' - it had no commits of its own"
            )
        if self.dropped_tracking_reference:
            rows.append(
                f"deleted '{self.dropped_tracking_reference}', which named no branch on "
                f"'{self.fork_remote}' - it would count the fast-forward as unpushed work"
            )
        if self.checked_out_branch_behind:
            refusal = f". {self.refused_move.refusal}" if self.refused_move else ""
            rows.append(
                f"this branch is {self.checked_out_branch_behind} commit(s) behind "
                f"'{self.base_branch}' - merge or rebase it before planning on a stale "
                f"base{refusal}"
            )
        return tuple(rows)

    def render(self) -> str:
        """
        :return: The outcome, then each follow-up row indented beneath it, naming a
            remote given as a URL without its credential.
        """
        rows = (f"{FOLLOW_UP_ROW_INDENT}{row}" for row in self.follow_up_rows)
        return CredentialRedaction.from_environment().redacted(
            text="\n".join([self.outcome_line, *rows])
        )


@dataclass(frozen=True, kw_only=True)
class BaseSource:
    """
    Where the base is caught up from, and where the result is published.
    """

    base_branch: str
    """
    The branch every session starts from.
    """

    location: str
    """
    The remote name or URL the base is fetched from.
    """

    remote_name: str
    """
    The remote whose tracking refs the fetched base is kept under.
    """

    name: str
    """
    The repository caught up with, as ``owner/name`` where it can be read.
    """

    fork_remote: str
    """
    The fork's remote, or the clone's own remote when no upstream is named.
    """

    fork_repository: Repository
    """
    The repository :attr:`fork_remote` points at.
    """

    upstream_repository: Repository | None
    """
    The upstream, absent when the project names none.
    """

    @property
    def publishes_to_fork(self) -> bool:
        """
        :return: Whether the fork's copy is a separate copy that needs bringing
            level too.
        """
        return self.upstream_repository is not None

    @classmethod
    def from_configuration(cls, *, configuration: Configuration) -> BaseSource:
        """
        :param configuration: The resolved stacked-PR configuration.
        :return: The upstream it names, published to the fork after; or, for a project
            naming none, the clone's own remote.
        """
        return cls(
            base_branch=configuration.upstream_base,
            location=configuration.upstream_location,
            remote_name=configuration.upstream_remote,
            name=(
                configuration.upstream_repository or configuration.fork_repository
            ).full_name,
            fork_remote=configuration.fork_remote,
            fork_repository=configuration.fork_repository,
            upstream_repository=configuration.upstream_repository,
        )


@dataclass(frozen=True, kw_only=True)
class DefaultBranchSync:
    """
    Catches one clone's copy of the base branch up, and the fork's after it.
    """

    source: BaseSource
    """
    Where the base is caught up from, and where it is published.
    """

    git: GitCommandRunner
    """
    The runner every git command against the clone goes through.
    """

    github: GitHubAttemptReader
    """
    How the visibility of the repositories the base is published between is read.
    """

    @classmethod
    def catch_up_checkout(
        cls, *, project_root: Path, github: GitHubAttemptReader
    ) -> DefaultBranchReport:
        """
        Resolve this checkout's upstream - or, when it names none, its own remote - and
        catch its base up, reporting rather than raising whatever stops it.

        :param project_root: The clone to catch up, which must be the current directory,
            since the configuration resolves the project from it.
        :param github: How repository visibility is read.
        :return: What was done.
        """
        return cls.prepare_checkout(project_root=project_root, github=github)()

    @classmethod
    def prepare_checkout(
        cls,
        *,
        project_root: Path,
        github: GitHubAttemptReader,
        has_fetched_notes: bool = False,
    ) -> Callable[[], DefaultBranchReport]:
        """
        Do the part of :meth:`catch_up_checkout` before any branch or file changes:
        resolve the upstream and fetch its base.

        :param project_root: The clone to catch up, as in :meth:`catch_up_checkout`.
        :param github: How repository visibility is read.
        :param has_fetched_notes: Whether the personal notes were fetched just before.
        :return: The rest, which reports what was done.
        """
        prepared = cls.or_refusal(
            part=lambda: cls.fetched(
                project_root=project_root,
                github=github,
                has_fetched_notes=has_fetched_notes,
            )
        )
        if isinstance(prepared, DefaultBranchReport):
            return lambda: prepared
        return lambda: cls.or_refusal(part=prepared.move_onto_upstream)

    @staticmethod
    def or_refusal[Answer](
        *,
        part: Callable[[], Answer],
    ) -> Answer | DefaultBranchReport:
        """
        :param part: A part of catching a checkout up.
        :return: Its answer, or the report of what stopped it.
        """
        try:
            return part()
        except (CommandFailure, MalformedRepositoryError) as refusal:
            return DefaultBranchReport(
                outcome=BaseOutcome.NOT_SYNCED, reason=str(refusal)
            )

    @classmethod
    def fetched(
        cls,
        *,
        project_root: Path,
        github: GitHubAttemptReader,
        has_fetched_notes: bool,
    ) -> DefaultBranchSync | DefaultBranchReport:
        """
        :param project_root: The clone to catch up.
        :param github: How repository visibility is read.
        :param has_fetched_notes: Whether the personal notes were fetched just before.
        :return: The pass over that clone, its upstream's base fetched, or the report
            that the upstream is unreachable.
        """
        sync = cls(
            source=BaseSource.from_configuration(
                configuration=Configuration.load(has_fetched_notes=has_fetched_notes)
            ),
            git=GitCommandRunner.build_with_network_timeout(
                working_directory=project_root
            ),
            github=github,
        )
        source = sync.source
        if not sync.git.fetch_branch(
            location=source.location,
            branch=source.base_branch,
            tracking_remote=source.remote_name,
        ).succeeded:
            return sync.report(outcome=BaseOutcome.UPSTREAM_UNREACHABLE)
        return sync

    @property
    def base_branch(self) -> str:
        """
        :return: The branch every session starts from.
        """
        return self.source.base_branch

    @property
    def upstream_tracking_reference(self) -> UnresolvedRevision:
        """
        The ref the upstream's base is fetched into - the one the stacked-PR tooling reads
        it from, whether or not this clone has added the upstream as a remote.
        """
        return UnresolvedRevision(
            expression=f"{ReferenceNamespace.REMOTE_BRANCHES}/{self.source.remote_name}/{self.base_branch}"
        )

    @property
    def local_reference(self) -> UnresolvedRevision:
        """
        :return: This clone's own copy of the base.
        """
        return UnresolvedRevision(
            expression=f"{ReferenceNamespace.BRANCHES}/{self.base_branch}"
        )

    def report(self, *, outcome: BaseOutcome, **details: object) -> DefaultBranchReport:
        """
        :param outcome: What became of the base.
        :param details: The rest of the report's fields.
        :return: The report, naming this pass's base and upstream.
        """
        return DefaultBranchReport(
            outcome=outcome,
            base_branch=self.base_branch,
            upstream=self.source.name,
            fork_remote=self.source.fork_remote,
            **details,
        )

    def move_onto_upstream(self) -> DefaultBranchReport:
        """
        Move the base onto the upstream's fetched tip, then the fork's copy of it.

        :return: What was done, and what is left for the session to do.
        """
        upstream_tip = self.git.commit_at(revision=self.upstream_tracking_reference)
        local_tip = self.git.commit_or_none(revision=self.local_reference)

        commits_behind = 0
        if local_tip is not None and local_tip != upstream_tip:
            if not self.git.contains(candidate=local_tip, descendant=upstream_tip):
                return self.report(outcome=BaseOutcome.DIVERGED)
            commits_behind = int(
                self.git.run(
                    GitSubcommand.REVISION_LIST,
                    GitOption.COUNT,
                    f"{local_tip}..{upstream_tip}",
                )
            )
        if local_tip != upstream_tip:
            moved = self.move_local_base(local_tip=local_tip, upstream_tip=upstream_tip)
            if not moved.command.succeeded:
                return self.report(
                    outcome=BaseOutcome.LOCAL_UPDATE_REFUSED, refused_move=moved
                )

        return self.report(
            outcome=BaseOutcome.FAST_FORWARDED
            if commits_behind
            else BaseOutcome.CURRENT,
            commits_behind=commits_behind,
            fork_fast_forward=self.publish_to_fork(),
            **self.catch_up_checked_out_branch(base_tip=upstream_tip),
        )

    def catch_up_checked_out_branch(self, *, base_tip: GitCommit) -> dict[str, object]:
        """
        Fast-forward the checked-out branch onto the base when it has no commits of its
        own and the working tree allows it, and otherwise measure how far behind the
        base it is.

        :param base_tip: The commit the base now points at.
        :return: The report's checked-out-branch fields.
        """
        branch = self.git.attempt(GitSubcommand.BRANCH, GitOption.SHOW_CURRENT).output
        behind = int(
            self.git.run(
                GitSubcommand.REVISION_LIST,
                GitOption.COUNT,
                f"{SymbolicReference.HEAD}..{base_tip}",
            )
        )
        if not branch or branch == self.base_branch or not behind:
            return {"checked_out_branch_behind": behind}
        head = self.git.commit_at(revision=UnresolvedRevision.head)
        still_behind = {
            "checked_out_branch": branch,
            "checked_out_branch_behind": behind,
        }
        if not self.git.contains(candidate=head, descendant=base_tip):
            return still_behind
        moved = self.fast_forward_worktree(git=self.git, tip=base_tip)
        if not moved.command.succeeded:
            return {**still_behind, "refused_move": moved}
        return {
            "checked_out_branch": branch,
            "checked_out_branch_fast_forwarded": behind,
            "dropped_tracking_reference": self.drop_stale_tracking_reference(
                branch=branch, previous_tip=head, base_tip=base_tip
            ),
        }

    def drop_stale_tracking_reference(
        self, *, branch: str, previous_tip: GitCommit, base_tip: GitCommit
    ) -> str:
        """
        Delete the fork's tracking ref of a fast-forwarded branch when it still points
        at the branch's previous tip, that tip has no commit the base lacks, and the
        fork has no such branch.

        :param branch: The branch that was fast-forwarded.
        :param previous_tip: The commit the branch pointed at before.
        :param base_tip: The commit the base points at.
        :return: The deleted ref, empty when it was kept.
        """
        tracking_reference = UnresolvedRevision(
            expression=f"{ReferenceNamespace.REMOTE_BRANCHES}/{self.source.fork_remote}/{branch}"
        )
        if self.git.commit_or_none(revision=tracking_reference) != previous_tip:
            return ""
        if not self.git.contains(candidate=previous_tip, descendant=base_tip):
            return ""
        listed = self.git.attempt(
            RemoteSubcommand.LIST_REMOTE,
            GitOption.EXIT_CODE,
            GitOption.HEADS,
            GitOption.END_OF_OPTIONS,
            self.source.fork_remote,
            f"{ReferenceNamespace.BRANCHES}/{branch}",
        )
        if listed.exit_status != NO_MATCHING_REFERENCES_STATUS:
            return ""
        deleted = self.git.attempt(
            GitSubcommand.UPDATE_REFERENCE,
            GitOption.DELETE_REFERENCE,
            str(tracking_reference),
            str(previous_tip),
        )
        return str(tracking_reference) if deleted.succeeded else ""

    def move_local_base(
        self, *, local_tip: GitCommit | None, upstream_tip: GitCommit
    ) -> BranchMove:
        """
        Fast-forward this clone's base onto the upstream's tip.

        Two ways to move the same ref: a fast-forward merge in the worktree that has the
        base checked out, so its files move too, and a ref update guarded by the old tip
        when none has.

        :param local_tip: Where the base points now, ``None`` if this clone has none.
        :param upstream_tip: Where it is to point.
        :return: The move, whether or not git refused it.
        """
        worktree = self.git.worktree_holding(branch=self.base_branch)
        if worktree is None:
            return ReferenceMove(
                reference=self.local_reference,
                tip=upstream_tip,
                worktree=self.git.working_directory,
                command=self.git.attempt(
                    GitSubcommand.UPDATE_REFERENCE,
                    str(self.local_reference),
                    str(upstream_tip),
                    str(local_tip or ""),
                ),
            )
        return self.fast_forward_worktree(
            git=replace(self.git, working_directory=worktree), tip=upstream_tip
        )

    @staticmethod
    def fast_forward_worktree(
        *, git: GitCommandRunner, tip: GitCommit
    ) -> CheckedOutBranchMove:
        """
        Fast-forward the branch a worktree has checked out, with its files, unless that
        would write over an uncommitted change or a file git ignores.

        :param git: The runner working in that worktree.
        :param tip: The commit the branch is to point at.
        :return: The move, whether or not git refused it.
        """
        return CheckedOutBranchMove(
            worktree=git.working_directory,
            command=git.attempt(
                GitSubcommand.MERGE,
                GitOption.FAST_FORWARD_ONLY,
                GitOption.NO_AUTOSTASH,
                GitOption.NO_OVERWRITE_IGNORED,
                GitOption.QUIET,
                str(tip),
            ),
        )

    def publish_to_fork(self) -> FastForwardOutcome | None:
        """
        Bring the fork's copy of the base level with the upstream's tip too.

        Decided on the fork's own evidence rather than on the local base having moved: a
        clone whose base was already current still leaves every later clone stale if an
        earlier session's push was refused and nobody noticed.

        :return: What became of the fork's copy, ``None`` when there is no separate
            fork.
        """
        if not self.source.publishes_to_fork:
            return None
        return (
            ForkBaseFastForward(
                git=self.git,
                fork_remote=self.source.fork_remote,
                base_branch=self.base_branch,
                visibility=PushVisibilityGuard(
                    github=self.github,
                    source=self.source.upstream_repository
                    or self.source.fork_repository,
                    target=self.source.fork_repository,
                ),
                refused_push=RefusedPushHandling.REPORTED,
            )
            .onto(upstream_reference=self.upstream_tracking_reference)
            .outcome
        )


def main() -> int:
    """
    Catch the current checkout's base up and print what was done.

    :return: The process exit code, 0 whatever the outcome.
    """
    print(
        DefaultBranchSync.catch_up_checkout(
            project_root=Path.cwd(),
            github=ReaderWithoutCredential.client_from_environment_or_this(),
        ).render()
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
