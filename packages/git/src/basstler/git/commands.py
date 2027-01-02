"""
Running git for a pass, and deciding what a pass is allowed to publish.

Every command a pass runs goes through :class:`GitCommandRunner`, and every push it
proposes is built as a :class:`ProposedPush` - so whether published history may be
rewritten is decided in one place rather than at each call site.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import IntEnum, StrEnum
from functools import cached_property
from pathlib import Path, PurePath, PurePosixPath
from typing import IO, Self

from basstler.bash import LocatedProgram
from basstler.credential_redaction import CredentialRedaction
from basstler.class_property import classproperty
from basstler.environment import GitCheckoutVariable
from basstler.git.environment import GitBasstlerVariable, GitVariable
from basstler.exceptions import ExternalCallFailed, UnresolvableReferenceError
from basstler.exit_codes import CommandFailure, ExitCode, StackExitCode
from basstler.git_configuration import (
    GitCommandSetting,
    GitConfigurationKey,
    NamedConfigurationKey,
)
from basstler.git_option import GitOption
from basstler.git.command_output import CommandOutputFile
from basstler.git.commit import GitCommit
from basstler.git.exceptions import SettingKeyWithEqualsSign
from basstler.git.locations import (
    CommitScratchFile,
    CommonDirectoryFile,
    WorktreeStateFile,
)
from basstler.git.process_tree import StoppedProcessTree
from basstler.git.remote_traffic import (
    FiledRemoteTraffic,
    PipedRemoteTraffic,
    RemoteTraffic,
)
from basstler.git.revision import Revision, UnresolvedRevision
from basstler.git_reference import (
    ReferenceNamespace,
    RevisionSuffix,
    SymbolicReference,
)
from basstler.git_subcommand import (
    GitSubcommand,
    RemoteSubcommand,
    WorktreeAction,
)
from basstler.interruption import InterruptibleThreads
from basstler.locations import RepositoryStateFile
from basstler.network_timeout import NETWORK_TIMEOUT
from basstler.text_file import UTF_8, TextFile

# %% git's options and output


class ObjectHeaderField(IntEnum):
    """
    The fields ``git cat-file --batch`` prints before an object it found, by position.
    """

    NAME = 0
    """
    The object's name.
    """

    TYPE = 1
    """
    The object's type, such as ``blob``.
    """

    SIZE = 2
    """
    The object's size in bytes.
    """


class ObjectHeaderStatus(StrEnum):
    """
    What ``git cat-file --batch`` prints after a name in place of an object's type and
    size.
    """

    MISSING = "missing"
    """
    The repository has no object of that name.
    """

    SUBMODULE = "submodule"
    """
    The name is a submodule's, whose commit another repository holds.
    """


class GitOutputMarker(StrEnum):
    """
    The texts git's output separates and marks its parts with.
    """

    FIELD_SEPARATOR = "\t"
    """
    Separates the counts and the path of a ``--numstat`` entry.
    """

    HUNK_HEADER = "@@"
    """
    Opens each hunk of a unified diff.
    """

    PATH_TERMINATOR = "\0"
    """
    Ends each path git lists under
    :attr:`basstler.git_option.GitOption.NUL_TERMINATED`, and each file name
    ``git grep`` prints under :attr:`basstler.git_option.GitOption.NUL_AFTER_FILE_NAME`.
    """

    UNCOUNTED_LINES = "-"
    """
    Stands in a ``--numstat`` entry for the line counts of a binary file.
    """


class GitMergeTreeExitCode(ExitCode):
    """
    What ``git merge-tree`` exits with, and ``git merge`` where it merges or conflicts.
    """

    SUCCESS = 0
    """
    The commits merged without a conflict.
    """

    CONFLICT = 1
    """
    The merge conflicts in at least one file.
    """

    USAGE = 129
    """
    This git, older than 2.38, merges no commits without a working tree.
    """


class GitFileMode(StrEnum):
    """
    The mode a commit records a file with.
    """

    REGULAR = "100644"
    """
    A file that is only read and written.
    """

    EXECUTABLE = "100755"
    """
    A file that can be run.
    """


# %% running git


class AddressSeparator(StrEnum):
    """
    What only a remote's URL or path holds, never the plain name of one.
    """

    HOST_OR_DRIVE = ":"
    """
    Ends a URL's scheme, an SSH address's host or a Windows drive.
    """

    DIRECTORY = "/"
    """
    Separates the parts of a path.
    """

    WINDOWS_DIRECTORY = "\\"
    """
    :attr:`DIRECTORY` as Windows writes it.
    """


class TimedOutStatus(IntEnum):
    """
    The status a command that was stopped is given, since git never exited.
    """

    TIMED_OUT = -1
    """
    The command was stopped at the timeout.
    """


@dataclass(kw_only=True)
class GitCommandFailed(CommandFailure, ExternalCallFailed):
    """
    Raised when a git command this module depends on the result of fails.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.GIT_COMMAND_FAILED

    arguments: tuple[str, ...] = ()
    """
    The git subcommand and its arguments, as invoked.
    """

    @property
    def call(self) -> str:
        """:return: The git command line as invoked, without any credential in it."""
        return CredentialRedaction.from_environment().redacted(
            text=f"git {' '.join(self.arguments)}"
        )

    def suggest_correction(self) -> str:
        """
        :meth:`ExternalCallFailed.suggest_correction`, pointing a refused remote command
        at the session's credential.
        """
        command = CredentialRedaction.from_environment().redacted_command(
            command=f"git {' '.join(self.arguments)}"
        )
        if self.arguments and self.arguments[0] in set(RemoteSubcommand):
            return (
                f"check that the remote is reachable with this session's credential, "
                f"then run `{command}` to see it succeed"
            )
        return f"run `{command}` in the checkout to see why git refused it"


@dataclass(kw_only=True)
class GitCommandTimedOut(GitCommandFailed):
    """
    Raised when a git network command gets no answer within the time allowed.
    """

    def suggest_correction(self) -> str:
        """
        :meth:`GitCommandFailed.suggest_correction`, for a remote that answers too
        slowly or not at all.
        """
        command = CredentialRedaction.from_environment().redacted_command(
            command=f"git {' '.join(self.arguments)}"
        )
        return (
            f"check the connection to the remote, then run `{command}`, which has no "
            "time limit of its own"
        )


@dataclass(frozen=True, kw_only=True)
class GitCommandResult:
    """
    One finished git command, whether or not it succeeded.
    """

    arguments: tuple[str, ...]
    """
    The git subcommand and its arguments, as invoked.
    """
    exit_status: int
    """
    The status git exited with.
    """
    output: str
    """
    Git's stdout, stripped unless the command was run to keep its whitespace; a byte
    that is not UTF-8 is kept as the lone surrogate Python stands in for it.
    """
    error_output: str
    """
    Git's stripped stderr, without any credential in it.
    """

    @classmethod
    def of_exited_process(
        cls,
        *,
        arguments: tuple[str, ...],
        exit_status: int,
        output: str,
        error_output: str,
        strip_output: bool,
    ) -> Self:
        """
        :param arguments: The git subcommand and its arguments, as invoked.
        :param exit_status: The status git exited with.
        :param output: What it wrote to stdout.
        :param error_output: What it wrote to stderr.
        :param strip_output: Whether to leave out the whitespace around the stdout.
        :return: The finished command.
        """
        return cls(
            arguments=arguments,
            exit_status=exit_status,
            output=output.strip() if strip_output else output,
            error_output=CredentialRedaction.from_environment().redacted(
                text=error_output.strip()
            ),
        )

    @property
    def succeeded(self) -> bool:
        """:return: Whether git exited zero."""
        return self.exit_status == 0

    @property
    def timed_out(self) -> bool:
        """:return: Whether the command was stopped at the network timeout."""
        return self.exit_status == TimedOutStatus.TIMED_OUT

    def raise_if_failed(self) -> GitCommandResult:
        """:return: This result, when the command succeeded.
        :raises GitCommandTimedOut: When it was stopped at the network timeout.
        :raises GitCommandFailed: When it failed otherwise."""
        if self.timed_out:
            raise GitCommandTimedOut(
                status=self.exit_status,
                detail=self.error_output,
                arguments=self.arguments,
            )
        if not self.succeeded:
            raise GitCommandFailed(
                status=self.exit_status,
                detail=self.error_output,
                arguments=self.arguments,
            )
        return self


@dataclass(frozen=True, kw_only=True)
class MergeCommit(GitCommit):
    """
    A commit merging two others, made without touching any branch or the working tree.

    Git's conflict markers are left in the files it conflicts on.
    """

    first_parent: GitCommit
    """
    The first commit merged.
    """

    second_parent: GitCommit
    """
    The second commit merged.
    """

    conflicted_paths: frozenset[PurePosixPath]
    """
    The files the merge conflicts on, by their path in the merge commit.
    """


# %% what a pass is allowed to publish


@dataclass(frozen=True, kw_only=True)
class PushLease:
    """
    The right to overwrite published history, as long as the remote is where this
    checkout last saw it.
    """

    @property
    def option(self) -> str:
        """
        :return: The option of ``git push`` granting it.
        """
        return GitOption.FORCE_WITH_LEASE


@dataclass(frozen=True, kw_only=True)
class CommitLease(PushLease):
    """
    The right to overwrite or delete one reference, as long as it is at one commit.
    """

    reference: str
    """
    The full name of the reference on the remote, such as ``refs/heads/main``.
    """

    commit: GitCommit
    """
    The only commit the push may replace.
    """

    @property
    def option(self) -> str:
        """
        :attr:`PushLease.option`, limited to :attr:`reference` at :attr:`commit`.
        """
        return f"{super().option}={self.reference}:{self.commit}"


@dataclass(frozen=True, kw_only=True)
class ProposedPush:
    """
    One publication, and whether it is authorised to overwrite what is published.

    Every push the executor makes is built here, so whether history may be rewritten is
    decided once rather than at each call.
    """

    remote: str
    """
    The remote to publish to.
    """
    refspec: str
    """
    What to publish, as ``<source>:<destination>``.
    """
    lease: PushLease | None = None
    """
    What published history may be overwritten, ``None`` for a push that rewrites none.
    """

    @property
    def lease_options(self) -> tuple[str, ...]:
        """
        :return: The options naming what the push may overwrite.
        """
        return () if self.lease is None else (self.lease.option,)

    @classmethod
    def publishing(
        cls,
        *,
        remote: str,
        branch: str,
        strategy: IntegrationStrategy,
        replaces_superseded_merges: bool = False,
        published_commit: GitCommit | None = None,
    ) -> ProposedPush:
        """
        Build the push that publishes what is checked out as a restacked branch.

        :param remote: The remote to publish to: the fork's.
        :param branch: The branch to publish.
        :param strategy: How its parent was integrated, which authorises a rewrite when
            it is a rebase - and which ``Stack.build`` sets to rebase only from the label.
        :param replaces_superseded_merges: Whether the integration replaced merges that
            only brought in an earlier state of the parent, the one rewrite a merge is
            authorised to make.
        :param published_commit: The only commit a rewrite may replace, ``None`` for
            the one a plain fetch of this checkout last saw.
        :return: The push.
        """
        rewrites_history = (
            strategy is IntegrationStrategy.REBASE or replaces_superseded_merges
        )
        reference = f"{ReferenceNamespace.BRANCHES}/{branch}"
        push = cls(remote=remote, refspec=f"{SymbolicReference.HEAD}:{reference}")
        if not rewrites_history:
            return push
        if published_commit is None:
            return replace(push, lease=PushLease())
        return replace(
            push,
            lease=CommitLease(reference=reference, commit=published_commit),
        )


@dataclass(frozen=True, kw_only=True)
class ObjectStream:
    """
    One ``git cat-file --batch`` kept running in a checkout, answering object names one
    at a time with the objects' contents.
    """

    working_directory: Path
    """
    The checkout whose objects are read.
    """

    @classproperty
    def arguments(cls) -> tuple[str, ...]:
        """
        The git subcommand that reads the objects, and its arguments.
        """
        return (GitSubcommand.CAT_FILE, GitOption.BATCH)

    @cached_property
    def process(self) -> subprocess.Popen[bytes]:
        """
        The running command, which ends once its input closes, at the latest when this
        process exits.
        """
        return subprocess.Popen(
            [LocatedProgram.GIT, *self.arguments],
            cwd=self.working_directory,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

    def __getstate__(self) -> dict[str, Path]:
        """
        :return: The state another process is sent, which starts a command of its own.
        """
        return {"working_directory": self.working_directory}

    def content(self, *, name: str) -> bytes | None:
        """
        :param name: An object git names, such as ``<commit>:<path>`` for a file.
        :return: The object's content, ``None`` when the repository has no object of
            that name.
        :raises GitCommandFailed: If git has ended or answers the name ambiguously.
        """
        self.process.stdin.write(f"{name}\n".encode(UTF_8, errors="surrogateescape"))
        self.process.stdin.flush()
        header_line = self.process.stdout.readline()
        header = header_line.split()
        if header and header[-1].decode(UTF_8) in set(ObjectHeaderStatus):
            return None
        if len(header) != len(ObjectHeaderField):
            detail = header_line or self.process.stderr.read()
            raise GitCommandFailed(
                status=self.process.poll() or 0,
                detail=detail.decode(UTF_8, errors="surrogateescape").strip(),
                arguments=self.arguments,
            )
        return self.process.stdout.read(int(header[ObjectHeaderField.SIZE]) + 1)[:-1]


@dataclass(frozen=True, kw_only=True)
class GitCommandRunner:
    """
    Runs git in one checkout, raising when a command fails.
    """

    working_directory: Path
    """
    The checkout every command runs in.
    """

    silence_limit: timedelta | None = None
    """
    How long a remote may stay silent before the command talking to it is stopped,
    ``None`` for no limit.
    """

    silence_check_interval: timedelta = timedelta(seconds=0.2)
    """
    How often a command under a limit is checked for having reached it.
    """

    network_time_limit: timedelta | None = None
    """
    How long a command talking to a remote may take in all, however much it is sent,
    before it is stopped, ``None`` for no limit.
    """

    settings: tuple[TransientGitSetting, ...] = ()
    """
    The settings in force for every command, taking precedence over the configuration.
    """

    @classmethod
    def build_with_network_timeout(cls, *, working_directory: Path) -> Self:
        """
        :param working_directory: The checkout every command runs in.
        :return: A runner that stops a network command whose remote stays silent for
            :data:`basstler.network_timeout.NETWORK_TIMEOUT`, or that takes that long in
            all while a session waits for it.
        """
        session_waits = GitBasstlerVariable.SESSION_WAITS.is_true()
        return cls(
            working_directory=working_directory,
            silence_limit=NETWORK_TIMEOUT,
            network_time_limit=NETWORK_TIMEOUT if session_waits else None,
        )

    def _reason_to_stop(self, *, traffic: RemoteTraffic) -> str | None:
        """
        :param traffic: What a running command exchanged with its remote.
        :return: Which limit the command reached, or that this process was interrupted,
            ``None`` while it may go on.
        """
        if InterruptibleThreads.interrupted.is_set():
            return "interrupted"
        silence, duration = self.silence_limit, self.network_time_limit
        if silence is not None and traffic.has_been_silent_for(limit=silence):
            return f"no answer within {silence.total_seconds():g} s"
        if duration is not None and traffic.has_lasted(limit=duration):
            return f"not finished within {duration.total_seconds():g} s"
        return None

    @staticmethod
    def _subcommand(*, arguments: tuple[str, ...]) -> str | None:
        """
        :param arguments: The git subcommand and its arguments, after any global
            options.
        :return: The subcommand, ``None`` when there is none.
        """
        words = iter(arguments)
        for word in words:
            if word == GitOption.CONFIGURATION:
                next(words, None)
            elif not word.startswith("-"):
                return word
        return None

    def attempt(
        self,
        *arguments: str,
        environment: Mapping[str, str] | None = None,
        strip_output: bool = True,
        standard_input: str | None = None,
    ) -> GitCommandResult:
        """
        Run a command whose failure is an expected outcome.

        :param arguments: The git subcommand and its arguments.
        :param environment: Variables to set for this command on top of the process's
            own.
        :param strip_output: Whether to leave out the whitespace around git's stdout.
        :param standard_input: What the command reads from its stdin, this process's own
            when ``None``.
        :return: The finished command.
        """
        variables = environment or {}
        talks_to_remote = self._subcommand(arguments=arguments) in set(RemoteSubcommand)
        has_no_limit = self.silence_limit is None and self.network_time_limit is None
        if not talks_to_remote or has_no_limit:
            process = self._start(
                *arguments, environment=variables, standard_input=standard_input
            )
            output, error_output = process.communicate()
            return GitCommandResult.of_exited_process(
                arguments=arguments,
                exit_status=process.returncode,
                output=output,
                error_output=error_output,
                strip_output=strip_output,
            )
        channel = FiledRemoteTraffic if os.name == "nt" else PipedRemoteTraffic
        # In files: a pipe ends only with the last process git started, long after git.
        with (
            channel.watched() as traffic,
            CommandOutputFile.opened() as output,
            CommandOutputFile.opened() as error_output,
        ):
            process = self._start(
                *arguments,
                environment={**variables, **traffic.environment},
                standard_input=standard_input,
                output=output.file,
                error_output=error_output.file,
                inherited_descriptors=traffic.inherited_descriptors,
                has_own_session=True,
            )
            with process, StoppedProcessTree(process=process):
                while (reason := self._reason_to_stop(traffic=traffic)) is None:
                    try:
                        exit_status = process.wait(
                            timeout=self.silence_check_interval.total_seconds()
                        )
                    except subprocess.TimeoutExpired:
                        continue
                    return GitCommandResult.of_exited_process(
                        arguments=arguments,
                        exit_status=exit_status,
                        output=output.text(),
                        error_output=error_output.text(),
                        strip_output=strip_output,
                    )
        return GitCommandResult(
            arguments=arguments,
            exit_status=TimedOutStatus.TIMED_OUT,
            output="",
            error_output=reason,
        )

    def _inherited_environment(self, *, arguments: tuple[str, ...]) -> dict[str, str]:
        """
        :param arguments: The git subcommand and its arguments.
        :return: What :meth:`GitCheckoutVariable.environment_in` gives the command; one
            on worktrees works with the index each of them has of its own.
        """
        variables = GitCheckoutVariable.environment_in(
            working_directory=self.working_directory
        )
        if self._subcommand(arguments=arguments) == GitSubcommand.WORKTREE:
            variables.pop(GitCheckoutVariable.INDEX_FILE, None)
        return variables

    def _start(
        self,
        *arguments: str,
        environment: Mapping[str, str],
        standard_input: str | None = None,
        output: IO[bytes] | int = subprocess.PIPE,
        error_output: IO[bytes] | int = subprocess.PIPE,
        inherited_descriptors: tuple[int, ...] = (),
        has_own_session: bool = False,
    ) -> subprocess.Popen[str]:
        """
        :param arguments: The git subcommand and its arguments.
        :param environment: Variables to set on top of the process's own.
        :param standard_input: What it reads from its stdin, this process's own when
            ``None``.
        :param output: Where its stdout goes.
        :param error_output: Where its stderr goes.
        :param inherited_descriptors: This process's file descriptors it can use, the
            standard ones aside.
        :param has_own_session: Whether it can be stopped with every process it starts.
        :return: The running command.
        """
        variables = {**self._inherited_environment(arguments=arguments), **environment}
        for setting in self.settings:
            variables |= setting.variables(environment=variables)
        with tempfile.TemporaryFile() as input_file:
            input_file.write((standard_input or "").encode(UTF_8))
            input_file.seek(0)
            return subprocess.Popen(
                [LocatedProgram.GIT, *arguments],
                cwd=self.working_directory,
                stdin=None if standard_input is None else input_file,
                stdout=output,
                stderr=error_output,
                encoding=UTF_8,
                errors="surrogateescape",
                env=variables,
                pass_fds=inherited_descriptors,
                start_new_session=has_own_session,
            )

    def run(self, *arguments: str, environment: Mapping[str, str] | None = None) -> str:
        """
        Run a command this module depends on the result of.

        :param arguments: The git subcommand and its arguments.
        :param environment: Variables to set for this command on top of the process's
            own.
        :return: Git's stripped stdout.
        :raises GitCommandFailed: If git exits non-zero.
        """
        return (
            self.attempt(*arguments, environment=environment).raise_if_failed().output
        )

    def run_for_bytes(self, *arguments: str) -> bytes:
        """
        :meth:`run`, for a command whose output is not text throughout.

        :param arguments: The git subcommand and its arguments.
        :return: Git's stdout as it wrote it.
        :raises GitCommandFailed: If git exits non-zero.
        """
        with (
            CommandOutputFile.opened() as error_output,
            self._start(
                *arguments, environment={}, error_output=error_output.file
            ) as process,
        ):
            output = process.stdout.buffer.read()
            exit_status = process.wait()
            GitCommandResult.of_exited_process(
                arguments=arguments,
                exit_status=exit_status,
                output="",
                error_output=error_output.text(),
                strip_output=False,
            ).raise_if_failed()
        return output

    def repository_state_path(self, *, location: RepositoryStateFile) -> Path:
        """
        :param location: Scratch state kept per repository.
        :return: Where it lives for this checkout's repository, the same from every
            worktree of it.
        """
        return self.common_directory() / location

    def common_directory(self) -> Path:
        """
        :return: The absolute path of the git directory every worktree of this
            checkout's repository shares.
        """
        # Git before 2.31 cannot be asked for an absolute path.
        named = self.run(GitSubcommand.REVISION_PARSE, GitOption.COMMON_GIT_DIRECTORY)
        return Path(self.working_directory, named).resolve()

    def fetch(
        self, *references: str, remote: str, options: tuple[GitOption, ...] = ()
    ) -> None:
        """
        Refresh what this checkout knows about a remote.

        :param remote: The remote to fetch from.
        :param references: The branches to fetch, all of them when none is named.
        :param options: What else git is told about the fetch.
        """
        self.run(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            *options,
            GitOption.END_OF_OPTIONS,
            remote,
            *references,
        )

    def fetch_branch(
        self,
        *,
        location: str,
        branch: str,
        tracking_remote: str,
        options: tuple[GitOption, ...] = (),
    ) -> GitCommandResult:
        """
        Fetch one branch into its tracking ref, leaving ``FETCH_HEAD`` alone.

        :param location: The remote name or URL to fetch from.
        :param branch: The branch to fetch.
        :param tracking_remote: The remote whose tracking refs the branch is kept under.
        :param options: What else git is told about the fetch.
        :return: The finished fetch, whose failure is an expected outcome.
        """
        return self.attempt(
            RemoteSubcommand.FETCH,
            GitOption.QUIET,
            GitOption.NO_WRITE_FETCH_HEAD,
            *options,
            GitOption.END_OF_OPTIONS,
            location,
            self.tracking_refspec(branch=branch, remote=tracking_remote),
        )

    def fetch_tracked_branches(
        self, *branches: str, remote: str, options: tuple[GitOption, ...] = ()
    ) -> None:
        """
        Refresh the tracking refs of a remote's branches, also of those a plain fetch
        leaves out in a clone made to follow only some.

        :param branches: The branches to fetch.
        :param remote: The remote's name.
        :param options: What else git is told about the fetch.
        """
        self.fetch(
            *(
                self.tracking_refspec(branch=branch, remote=remote)
                for branch in branches
            ),
            remote=remote,
            options=options,
        )

    @staticmethod
    def tracking_refspec(*, branch: str, remote: str) -> str:
        """
        :param branch: A branch of a remote.
        :param remote: The remote's name.
        :return: The refspec that fetches the branch into its tracking ref, wherever the
            branch moved to.
        """
        return f"+{ReferenceNamespace.BRANCHES}/{branch}:{ReferenceNamespace.REMOTE_BRANCHES}/{remote}/{branch}"

    def remote_address(self, *, remote: str) -> str:
        """
        :param remote: A remote's name or address.
        :return: Its address, *remote* itself where this clone configures none.
        """
        return self.configured_remote_url(remote=remote) or remote

    def configured_remote_url(self, *, remote: str) -> str | None:
        """
        :param remote: A remote's name.
        :return: The URL the clone configures for it, not git's rewrite of it, ``None``
            for no such remote.
        """
        read = self.attempt(
            GitSubcommand.CONFIGURATION,
            GitOption.GET,
            NamedConfigurationKey.REMOTE_URL.key(name=remote),
        )
        return read.output if read.succeeded else None

    def is_unknown_remote_name(self, *, remote: str) -> bool:
        """
        :param remote: A remote's name, URL or path.
        :return: Whether it is a name, and of no remote the clone configures.
        """
        return (
            not any(separator in remote for separator in AddressSeparator)
            and self.configured_remote_url(remote=remote) is None
        )

    def commit_or_none(self, *, revision: Revision) -> GitCommit | None:
        """:param revision: A revision that may name no commit this checkout has.
        :return: The commit it names, or ``None`` if this checkout has none."""
        resolved = self.attempt(
            GitSubcommand.REVISION_PARSE,
            GitOption.VERIFY,
            GitOption.QUIET,
            f"{revision}{RevisionSuffix.COMMIT}",
        )
        return GitCommit(object_hash=resolved.output) if resolved.succeeded else None

    def commit_at(self, *, revision: Revision) -> GitCommit:
        """:param revision: The revision to resolve.
        :return: The commit it names.
        :raises GitCommandFailed: If this checkout has no such commit."""
        return GitCommit(
            object_hash=self.run(
                GitSubcommand.REVISION_PARSE,
                GitOption.VERIFY,
                f"{revision}{RevisionSuffix.COMMIT}",
            )
        )

    def local_commit(self, *, branch: str) -> GitCommit | None:
        """:param branch: A branch name.
        :return: The commit this checkout's own copy of the branch is at, ``None`` when
            it has none."""
        return self.commit_or_none(
            revision=UnresolvedRevision(
                expression=f"{ReferenceNamespace.BRANCHES}/{branch}"
            )
        )

    def move_branch(self, *, branch: str, commit: GitCommit) -> GitCommandResult:
        """
        Point a branch at a commit where git allows it.

        :param branch: The branch to move, created when there is none.
        :param commit: The commit to point it at.
        :return: What git answered: from version 2.38 on it refuses while a worktree, this
            checkout included, uses the branch, as :meth:`worktrees_using` says.
        """
        return self.attempt(
            GitSubcommand.BRANCH,
            GitOption.QUIET,
            GitOption.FORCE,
            GitOption.NO_TRACK,
            branch,
            str(commit),
        )

    def file_at(self, *, revision: Revision, path: str | PurePath) -> str | None:
        """
        :param revision: The commit to read from.
        :param path: The file's path from the commit's root.
        :return: Its text without the final newline, or ``None`` when the commit has
            no such file.
        """
        shown = self.show_file(revision=revision, path=path)
        return shown.output.removesuffix("\n") if shown.succeeded else None

    def read_file_at(self, *, revision: Revision, path: str | PurePath) -> str | None:
        """
        :meth:`file_at`, except that a commit or a file git cannot read is an error.

        :raises GitCommandFailed: If git cannot read the commit or the file it holds.
        """
        if not self.paths_at(path, revision=revision):
            return None
        shown = self.show_file(revision=revision, path=path).raise_if_failed()
        return shown.output.removesuffix("\n")

    def show_file(
        self, *, revision: Revision, path: str | PurePath
    ) -> GitCommandResult:
        """
        :param revision: The commit to read from.
        :param path: The file's path from the commit's root.
        :return: The command printing the file's text as it is, failed when git cannot
            read it.
        """
        return self.attempt(
            GitSubcommand.SHOW, f"{revision}:{PurePosixPath(path)}", strip_output=False
        )

    def paths_at(
        self, *paths: str | PurePath, revision: Revision
    ) -> tuple[PurePosixPath, ...]:
        """
        :param revision: The commit to list.
        :param paths: The files and directories to list, from the commit's root; every
            file of the commit when none is given.
        :return: The path of every file the commit holds among them, in path order.
        :raises GitCommandFailed: If the commit does not resolve.
        """
        listed = self.run(
            GitSubcommand.LIST_TREE,
            GitOption.FULL_TREE,
            GitOption.RECURSIVE,
            GitOption.NAME_ONLY,
            GitOption.NUL_TERMINATED,
            str(revision),
            GitOption.END_OF_OPTIONS,
            *(PurePath(path).as_posix() for path in paths),
        )
        return tuple(
            PurePosixPath(path)
            for path in listed.split(GitOutputMarker.PATH_TERMINATOR)
            if path
        )

    def executable_paths(self, *, revision: Revision) -> frozenset[PurePosixPath]:
        """
        :param revision: The commit to list.
        :return: The path of every executable file the commit holds.
        :raises GitCommandFailed: If the commit does not resolve.
        """
        listed = self.run(
            GitSubcommand.LIST_TREE,
            GitOption.FULL_TREE,
            GitOption.RECURSIVE,
            GitOption.NUL_TERMINATED,
            str(revision),
        )
        return frozenset(
            PurePosixPath(entry.partition(GitOutputMarker.FIELD_SEPARATOR)[2])
            for entry in listed.split(GitOutputMarker.PATH_TERMINATOR)
            if entry.startswith(GitFileMode.EXECUTABLE)
        )

    def object_texts(self, *, names: tuple[str, ...]) -> dict[str, str]:
        """
        :param names: Objects git names, such as ``<commit>:<path>`` for a file.
        :return: The text of each, as :meth:`run` of ``git show`` prints it.
        :raises GitCommandFailed: If git fails or has no object of one of the names.
        """
        texts = self.existing_object_texts(names=names)
        missing = [name for name in names if name not in texts]
        if missing:
            raise GitCommandFailed(
                status=0,
                detail=f"{missing[0]} {ObjectHeaderStatus.MISSING}",
                arguments=ObjectStream.arguments,
            )
        return texts

    def existing_object_texts(self, *, names: tuple[str, ...]) -> dict[str, str]:
        """
        :param names: Objects git names, such as ``<commit>:<path>`` for a file.
        :return: The text of each that exists, as :meth:`run` of ``git show`` prints
            it; a name git has no object of is left out.
        :raises GitCommandFailed: If git fails or answers a name ambiguously.
        """
        texts: dict[str, str] = {}
        for name in names:
            # The stream is asked line by line, so it cannot read a name of two lines.
            asked_name = self.object_hash(name=name) if "\n" in name else name
            content = self.object_stream.content(name=asked_name)
            if content is not None:
                text = content.decode(UTF_8, errors="surrogateescape")
                texts[name] = text.replace("\r\n", "\n").replace("\r", "\n").strip()
        return texts

    def object_hash(self, *, name: str) -> str:
        """
        :param name: An object git names, such as ``<commit>:<path>`` for a file.
        :return: The object's hash, empty when git has no such object.
        """
        return self.attempt(
            GitSubcommand.REVISION_PARSE, GitOption.VERIFY, GitOption.QUIET, name
        ).output

    @cached_property
    def object_stream(self) -> ObjectStream:
        """
        The objects of this checkout, read through one ``git cat-file`` kept running.
        """
        return ObjectStream(working_directory=self.working_directory)

    def commit_files(
        self,
        *,
        parent: GitCommit | None,
        files: Mapping[str, str],
        message: str,
        merged_parents: tuple[GitCommit, ...] = (),
        removed_paths: Collection[str] = (),
        copied_files: Mapping[PurePosixPath, GitCommit] | None = None,
    ) -> GitCommit:
        """
        Commit files on top of a commit without touching the working tree or the index,
        keeping every file of the parent not given or removed, and an executable file
        executable.

        :param parent: The commit to build on, ``None`` for a commit with no parent.
        :param files: What to write, by path, each without its final newline.
        :param message: The commit message.
        :param merged_parents: Further parents after *parent*, whose files the commit
            does not keep.
        :param removed_paths: The parent's files the commit leaves out, by path.
        :param copied_files: The commit each further file is taken from, by the file's
            path in both, with its bytes and mode as they are there.
        :return: The new commit.
        """
        executable = self.executable_paths(revision=parent) if parent else frozenset()
        with tempfile.TemporaryDirectory() as scratch:
            index = {
                GitVariable.INDEX_FILE: (
                    Path(scratch) / CommitScratchFile.INDEX
                ).as_posix()
            }
            self.run(
                GitSubcommand.READ_TREE,
                str(parent) if parent else GitOption.EMPTY_INDEX,
                environment=index,
            )
            blob_file = Path(scratch) / CommitScratchFile.BLOB
            for path, text in files.items():
                TextFile(path=blob_file).write(text=text + "\n")
                blob = self.run(
                    GitSubcommand.HASH_OBJECT, GitOption.WRITE_OBJECT, str(blob_file)
                )
                mode = (
                    GitFileMode.EXECUTABLE
                    if PurePosixPath(path) in executable
                    else GitFileMode.REGULAR
                )
                self.run(
                    GitSubcommand.UPDATE_INDEX,
                    GitOption.ADD_TO_INDEX,
                    GitOption.CACHE_INFO,
                    f"{mode},{blob},{path}",
                    environment=index,
                )
            for path, source in (copied_files or {}).items():
                entry = self.run(
                    GitSubcommand.LIST_TREE,
                    GitOption.FULL_TREE,
                    str(source),
                    GitOption.END_OF_OPTIONS,
                    path.as_posix(),
                )
                mode, _, blob = entry.partition(GitOutputMarker.FIELD_SEPARATOR)[
                    0
                ].split()
                self.run(
                    GitSubcommand.UPDATE_INDEX,
                    GitOption.ADD_TO_INDEX,
                    GitOption.CACHE_INFO,
                    f"{mode},{blob},{path.as_posix()}",
                    environment=index,
                )
            for path in removed_paths:
                self.run(
                    GitSubcommand.UPDATE_INDEX,
                    GitOption.FORCE_REMOVE,
                    path,
                    environment=index,
                )
            tree = self.run(GitSubcommand.WRITE_TREE, environment=index)
        return self.commit_tree(
            tree_hash=tree,
            parents=tuple(
                commit for commit in (parent, *merged_parents) if commit is not None
            ),
            message=message,
        )

    def commit_tree(
        self,
        *,
        tree_hash: str,
        parents: tuple[GitCommit, ...],
        message: str,
        date: datetime | None = None,
    ) -> GitCommit:
        """
        Record a tree as a commit without touching any branch.

        :param tree_hash: The tree the commit records.
        :param parents: Its parents, its first parent first.
        :param message: The commit message.
        :param date: When it is authored and committed, now when ``None``.
        :return: The new commit.
        """
        dates = (
            {}
            if date is None
            else dict.fromkeys(
                (GitVariable.AUTHOR_DATE, GitVariable.COMMITTER_DATE), date.isoformat()
            )
        )
        parent_arguments = [
            argument
            for commit in parents
            for argument in (GitOption.PARENT, str(commit))
        ]
        return GitCommit(
            object_hash=self.run(
                GitSubcommand.COMMIT_TREE,
                tree_hash,
                *parent_arguments,
                GitOption.MESSAGE,
                message,
                environment=dates,
            )
        )

    def parents_of(self, *, revision: Revision) -> tuple[GitCommit, ...]:
        """:param revision: The commit.
        :return: The commit's parents, its first parent first."""
        listed = self.run(
            GitSubcommand.REVISION_LIST,
            GitOption.PARENTS,
            GitOption.ONE_COMMIT,
            str(revision),
        )
        return tuple(
            GitCommit(object_hash=object_hash) for object_hash in listed.split()[1:]
        )

    def tree_of(self, *, revision: Revision) -> str:
        """:param revision: The commit.
        :return: The tree the commit records."""
        return self.run(
            GitSubcommand.REVISION_PARSE, f"{revision}{RevisionSuffix.TREE}"
        )

    def automatic_merge_tree(self, *, first: Revision, second: Revision) -> str | None:
        """
        Merge two commits without touching any branch or the working tree.

        :param first: One side of the merge.
        :param second: The other side.
        :return: The tree merging them produces, or ``None`` when it conflicts or this
            git cannot try it, as one before 2.38.
        """
        merge = self.attempt(
            GitSubcommand.MERGE_TREE, GitOption.WRITE_TREE, str(first), str(second)
        )
        return merge.output.splitlines()[0] if merge.succeeded else None

    def merge_commit(
        self, *, first: GitCommit, second: GitCommit, message: str
    ) -> MergeCommit:
        """
        Merge two commits into a new commit, keeping the merge's conflicts in its files.

        .. warning:: Never publish it: its author is whom :attr:`TransientGitSetting.unpublished_commit_identity`
            names, not the user, unless the environment names one.

        :param first: The merge's first parent.
        :param second: Its second parent.
        :param message: The commit message.
        :return: The merge commit and the files it conflicts on.
        :raises GitCommandFailed: If git fails for any reason other than a conflict.
        """
        merge = self.attempt(
            GitSubcommand.MERGE_TREE,
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            GitOption.NUL_TERMINATED,
            str(first),
            str(second),
        )
        if merge.exit_status != GitMergeTreeExitCode.CONFLICT:
            merge.raise_if_failed()
        tree, *conflicted_paths = merge.output.split(GitOutputMarker.PATH_TERMINATOR)
        runner = replace(
            self,
            settings=(*self.settings, *TransientGitSetting.unpublished_commit_identity),
        )
        merge_commit = runner.run(
            GitSubcommand.COMMIT_TREE,
            tree,
            GitOption.PARENT,
            str(first),
            GitOption.PARENT,
            str(second),
            GitOption.MESSAGE,
            message,
        )
        return MergeCommit(
            object_hash=merge_commit,
            first_parent=first,
            second_parent=second,
            conflicted_paths=frozenset(
                PurePosixPath(path) for path in conflicted_paths if path
            ),
        )

    def adds_only_merges(self, *revisions: Revision, candidate: Revision) -> bool:
        """:param candidate: The revision whose history is examined.
        :param revisions: The revisions it is compared against.
        :return: Whether every commit *candidate* holds beyond all of *revisions* is a
            merge.
        :raises UnresolvableReferenceError: If any revision names no commit here.
        """
        for compared in (*revisions, candidate):
            if self.commit_or_none(revision=compared) is None:
                raise UnresolvableReferenceError(reference=str(compared))
        beyond = self.run(
            GitSubcommand.REVISION_LIST,
            GitOption.NO_MERGES,
            GitOption.ONE_COMMIT,
            str(candidate),
            *(f"^{revision}" for revision in revisions),
        )
        return not beyond

    def check_out_detached(self, *, revision: Revision) -> None:
        """
        Check a commit out with no branch, so that nothing done there moves one.

        :param revision: The commit.
        """
        self.run(
            GitSubcommand.CHECKOUT, GitOption.QUIET, GitOption.DETACH, str(revision)
        )

    def checked_out_branch(self) -> str:
        """:return: The branch whose content a push would move."""
        return self.run(GitSubcommand.BRANCH, GitOption.SHOW_CURRENT)

    def _listed_worktrees(self) -> dict[Path, list[str]]:
        """
        :return: What git lists of every worktree by its directory, the repository's own
            first, whether or not it is still there.
        """
        listed = self.run(
            GitSubcommand.WORKTREE, WorktreeAction.LIST, GitOption.PORCELAIN
        ).split("\n\n")
        return {
            Path(location.removeprefix("worktree ")): attributes
            for location, *attributes in (worktree.split("\n") for worktree in listed)
        }

    def worktree_holding(self, *, branch: str) -> Path | None:
        """
        :param branch: A branch name.
        :return: The first worktree that is still there and has the branch checked out,
            this checkout included, ``None`` when there is none.
        """
        for directory, attributes in self._listed_worktrees().items():
            if (
                f"branch {ReferenceNamespace.BRANCHES}/{branch}" in attributes
                and self.is_worktree(directory=directory)
            ):
                return directory
        return None

    def worktrees_using(self, *, branch: str) -> tuple[Path, ...]:
        """
        :param branch: A branch name.
        :return: The directory of every worktree, this checkout included, that has the
            branch checked out, or is rebasing or bisecting it; also of one out of
            reach, as on a disk that is not mounted.
        """
        listed = self._listed_worktrees()
        git_directories = {next(iter(listed)): self.common_directory()}
        for link in self.common_directory().glob("worktrees/*/gitdir"):
            linked = Path(link.parent, os.fsdecode(link.read_bytes()).rstrip("\n"))
            git_directories[linked.parent] = link.parent
        using = {
            directory.resolve()
            for directory, attributes in listed.items()
            if f"branch {ReferenceNamespace.BRANCHES}/{branch}" in attributes
        } | {
            directory.resolve()
            for directory, git_directory in git_directories.items()
            if self._is_changing(git_directory=git_directory, branch=branch)
        }
        return tuple(sorted(using))

    @staticmethod
    def _is_changing(*, git_directory: Path, branch: str) -> bool:
        """
        :param git_directory: A worktree's own git directory.
        :param branch: A branch name.
        :return: Whether the worktree is rebasing or bisecting the branch.
        """
        # A branch's name may hold bytes that are not UTF-8.
        names = {
            name.encode(UTF_8, errors="surrogateescape")
            for name in (branch, f"{ReferenceNamespace.BRANCHES}/{branch}")
        }
        state_files = (git_directory / state for state in WorktreeStateFile)
        return any(
            not names.isdisjoint(state_file.read_bytes().splitlines())
            for state_file in state_files
            if state_file.is_file()
        )

    def is_worktree(self, *, directory: Path) -> bool:
        """
        :param directory: A directory git lists as a worktree.
        :return: Whether git commands run in it work on it, rather than on a checkout
            around it or another repository, as they do once its link to this one is
            gone.
        """
        if not directory.is_dir():
            return False
        found = replace(self, working_directory=directory).attempt(
            GitSubcommand.REVISION_PARSE,
            GitOption.TOP_LEVEL,
            GitOption.COMMON_GIT_DIRECTORY,
        )
        return found.succeeded and [
            Path(directory, line).resolve() for line in found.output.split("\n")
        ] == [directory.resolve(), self.common_directory()]

    def tracks(self, *, file: Path) -> bool:
        """
        :param file: A file.
        :return: Whether the repository of the working directory holds it, committed or
            added; not where another repository, or none, does.
        """
        return self.attempt(
            GitOption.LITERAL_PATHS,
            GitSubcommand.LIST_FILES,
            GitOption.FAIL_IF_UNTRACKED,
            GitOption.END_OF_OPTIONS,
            file.absolute().as_posix(),
        ).succeeded

    def files_holding(
        self, *, texts: tuple[str, ...], file_pattern: str
    ) -> tuple[Path, ...]:
        """
        :param texts: Texts, at least one.
        :param file_pattern: The pattern the files' names match, such as ``*.py``.
        :return: The files anywhere in the repository of the working directory that hold
            every one of the texts, without the ignored ones; none in no repository.
        """
        patterns = [
            argument for text in texts for argument in (GitOption.PATTERN, text)
        ]
        found = self.attempt(
            GitOption.CONFIGURATION,
            GitCommandSetting.UNQUOTED_PATHS,
            GitSubcommand.GREP,
            GitOption.FILE_NAMES_ONLY,
            GitOption.INCLUDE_UNTRACKED,
            GitOption.FIXED_TEXT,
            GitOption.EVERY_PATTERN_IN_FILE,
            *patterns,
            GitOption.END_OF_OPTIONS,
            f":(top){file_pattern}",
        )
        if not found.succeeded:
            return ()
        return tuple(
            (self.working_directory / name).resolve()
            for name in found.output.splitlines()
        )

    def merge(self, *, revision: Revision, message: str) -> GitCommandResult:
        """:param revision: What to merge in.
        :param message: The merge commit's message.
        :return: The finished merge, whose failure is a conflict only when it left
            unmerged paths behind."""
        return self.attempt(
            GitSubcommand.MERGE,
            GitOption.FAST_FORWARD,
            GitOption.NO_LOG,
            GitOption.NO_EDIT,
            GitOption.MESSAGE,
            message,
            str(revision),
        )

    def trailer_value(self, *, revision: Revision, trailer: CommitTrailer) -> str:
        """:param revision: The commit.
        :param trailer: The trailer key read.
        :return: The value the commit's message gives that trailer, empty when it has
            none."""
        return self.run(
            GitSubcommand.LOG,
            GitOption.NO_SHOW_SIGNATURE,
            GitOption.ONE_COMMIT,
            GitOption.FORMAT.join_value(value=f"%(trailers:key={trailer},valueonly)"),
            str(revision),
        )

    def rebase(self, *, revision: Revision) -> GitCommandResult:
        """
        Rebase what is checked out, moving no other branch along whatever the
        configuration says.

        :param revision: What to rebase onto.
        :return: The finished rebase, whose failure is a conflict only when it left
            unmerged paths behind.
        """
        return self.attempt(
            GitOption.CONFIGURATION,
            GitCommandSetting.REBASE_MOVES_NO_OTHER_BRANCH,
            GitSubcommand.REBASE,
            str(revision),
        )

    def abandon(self, *, strategy: IntegrationStrategy) -> None:
        """
        Undo whichever integration just failed.

        :param strategy: The integration that was attempted.
        """
        self.attempt(
            GitSubcommand.REBASE
            if strategy is IntegrationStrategy.REBASE
            else GitSubcommand.MERGE,
            GitOption.ABORT,
        )

    def unmerged_paths(self) -> tuple[str, ...]:
        """:return: The paths the integration that just failed left conflicted."""
        unmerged = self.attempt(
            GitSubcommand.DIFF,
            GitOption.NAME_ONLY,
            GitOption.UNMERGED_ONLY,
            GitOption.NUL_TERMINATED,
            strip_output=False,
        )
        return tuple(
            path
            for path in unmerged.output.split(GitOutputMarker.PATH_TERMINATOR)
            if path
        )

    def push(self, *, proposed: ProposedPush) -> GitCommandResult:
        """
        Publish a refspec, forcing only where the push itself says it is authorised.

        :param proposed: What to publish, and whether a rewrite is authorised.
        :return: The finished push, whose failure the caller reports rather than forces.
        """
        return self.attempt(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            *proposed.lease_options,
            GitOption.END_OF_OPTIONS,
            proposed.remote,
            proposed.refspec,
        )

    def has_been_at(self, *, reference: UnresolvedRevision, commit: GitCommit) -> bool:
        """
        :param reference: A reference whose moves this repository records.
        :param commit: The commit it may have been at.
        :return: Whether the reference is at that commit or was at it before.
        """
        found = self.attempt(
            GitSubcommand.MERGE_BASE, GitOption.FORK_POINT, str(reference), str(commit)
        )
        return found.succeeded and found.output == commit.object_hash

    def contains(self, *, candidate: Revision, descendant: Revision) -> bool:
        """:param candidate: The revision that may be contained.
        :param descendant: The revision that may contain it.
        :return: Whether *candidate* is an ancestor of *descendant*."""
        return self.attempt(
            GitSubcommand.MERGE_BASE,
            GitOption.IS_ANCESTOR,
            str(candidate),
            str(descendant),
        ).succeeded

    def share_history(self, *, first: Revision, second: Revision) -> bool:
        """
        :param first: A commit.
        :param second: Another one.
        :return: Whether the two commits have a common ancestor.
        """
        return self.attempt(GitSubcommand.MERGE_BASE, str(first), str(second)).succeeded

    def cut_off_commits(
        self, *revisions: Revision, excluding: Collection[GitCommit] = ()
    ) -> frozenset[GitCommit]:
        """
        :param revisions: The commits whose history is examined.
        :param excluding: Commits to leave out with everything they lead to.
        :return: The commits the revisions lead to whose parents this shallow clone
            lacks; none in a clone that is not shallow.
        """
        recorded = TextFile(path=self.common_directory() / CommonDirectoryFile.SHALLOW)
        if not recorded.path.exists():
            return frozenset()
        without_parents = self.run(
            GitSubcommand.REVISION_LIST,
            GitOption.WITHOUT_PARENTS_ONLY,
            *map(str, revisions),
            *(f"^{commit}" for commit in excluding),
        )
        cut_off = frozenset(without_parents.split()) & frozenset(
            recorded.read().split()
        )
        return frozenset(GitCommit(object_hash=object_hash) for object_hash in cut_off)

    def may_miss_a_common_commit(self, *, first: Revision, second: Revision) -> bool:
        """
        :param first: A commit.
        :param second: Another one.
        :return: Whether the clone's history is cut off where a merge of the two needs
            it: after their last common commit, or anywhere where they have several,
            which git merges first from what those share.
        """
        listed = self.attempt(
            GitSubcommand.MERGE_BASE,
            GitOption.EVERY_BEST_COMMON_COMMIT,
            str(first),
            str(second),
        )
        last_common = tuple(
            GitCommit(object_hash=object_hash) for object_hash in listed.output.split()
        )
        return bool(
            self.cut_off_commits(
                first, second, excluding=last_common if len(last_common) == 1 else ()
            )
        )

    def follow_remote_branch(self, *, branch: str, remote: str) -> None:
        """
        Have this checkout's own copy of a branch pull from a remote's branch of the same
        name and compare itself with it.

        :param branch: The branch.
        :param remote: The remote's name.
        """
        # `branch --set-upstream-to` refuses a branch a plain fetch leaves out.
        self.run(
            GitSubcommand.CONFIGURATION,
            NamedConfigurationKey.BRANCH_REMOTE.key(name=branch),
            remote,
        )
        self.run(
            GitSubcommand.CONFIGURATION,
            NamedConfigurationKey.BRANCH_MERGED_REFERENCE.key(name=branch),
            f"{ReferenceNamespace.BRANCHES}/{branch}",
        )

    def merge_base(self, *, first: Revision, second: Revision) -> GitCommit:
        """
        :param first: A commit.
        :param second: Another one.
        :return: The best common ancestor of the two commits.
        """
        return GitCommit(
            object_hash=self.run(GitSubcommand.MERGE_BASE, str(first), str(second))
        )


@dataclass(frozen=True, kw_only=True)
class HasGitCommandRunner:
    """
    Something that runs git in one checkout.
    """

    git: GitCommandRunner
    """
    The checkout it runs git in.
    """


@dataclass(frozen=True, kw_only=True)
class TransientGitSetting:
    """
    A git config setting in force for the processes given it, written to no config file
    and taking precedence over every one.
    """

    key: str
    """
    The setting's key, such as ``user.name``, which holds no equals sign.
    """
    value: str
    """
    The value it takes.
    """

    def __post_init__(self) -> None:
        """
        :raises SettingKeyWithEqualsSign: If git would end the key before its end.
        """
        if "=" in self.key:
            raise SettingKeyWithEqualsSign(key=self.key)

    def variables(self, *, environment: Mapping[str, str]) -> dict[str, str]:
        """
        :param environment: The environment the setting is added to, whose own
            transient settings stay in force.
        :return: The variables that add it, to be merged over *environment*.
        """
        # Git before 2.31 does not read GIT_CONFIG_COUNT; every git reads this variable,
        # in which it hands the settings of ``git -c`` to the processes it starts.
        quoted = f"{self.key}={self.value}".replace("'", r"'\''")
        before = environment.get(GitVariable.CONFIGURATION_PARAMETERS, "")
        return {GitVariable.CONFIGURATION_PARAMETERS: f"{before} '{quoted}'".lstrip()}

    @classproperty
    def unpublished_commit_identity(cls) -> tuple[TransientGitSetting, ...]:
        """
        Who commits what never leaves the clone, so that making it needs no identity of
        the user's.
        """
        return (
            cls(key=GitConfigurationKey.USER_NAME, value="basstler"),
            cls(key=GitConfigurationKey.USER_EMAIL, value="basstler"),
        )


# %% commit trailers


class CommitTrailer(StrEnum):
    """
    The trailer keys basstler recognises commits by, most of which it writes into the
    commits it makes itself.
    """

    RESTACKED_PARENT = "Restacked-parent"
    """
    Names the parent a restack merged in, marking the merge as the restack's own rather
    than one a person made.
    """
    RESTACKED_PARENT_COMMIT = "Restacked-parent-commit"
    """
    The commit of the parent a restack merged in, which a restack's own merge records as
    its second parent.
    """
    ACTION_REQUEST = "Basstler-request"
    """
    The identifier of the upstream-reviews request whose branch the commit is on,
    marking the branch as basstler's own rather than one a person made.
    """

    CODE_MODIFICATION_PLAN = "Code-Modification-Plan"
    """
    Names a code modification plan the commit applied, so review triage can replay it.
    """


# %% integrating a moved parent


class IntegrationStrategy(StrEnum):
    """
    How a branch integrates its parent's moved tip during a restack.
    """

    MERGE = "merge"
    """
    Merge the parent's tip in, replacing the merges earlier restacks left that only
    brought in an older state of the parent, so the branch carries one such merge.
    """

    REBASE = "rebase"
    """
    Replay the branch onto the parent's tip, which rewrites published history and is
    authorised only by the branch's own rebase label.
    """
