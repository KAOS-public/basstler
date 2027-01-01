"""
Which settings a checkout runs on, and which of its remotes are the fork and the
upstream.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.git.revision import UnresolvedRevision
from basstler.github.repository import HasRepository, Repository
from basstler.github.stack_configuration import (
    CommittedStackConfiguration,
    StackSetting,
)
from basstler.git.commands import GitCommandRunner
from basstler.locations import PackageLocation, PluginLocation, ProjectLocation
from basstler.git.personal_notes import PersonalNotesBranch
from basstler.shell_configuration import PersonalNotesSetting
from basstler.stack.checkout import CurrentCheckout
from basstler.stack.exceptions import (
    AmbiguousForkRemoteError,
    ForkRemoteNotFoundError,
    OwnRemoteNotFoundError,
)
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% configuration


class GitRemoteName(StrEnum):
    """
    A remote name git itself gives.
    """

    ORIGIN = "origin"
    """
    The remote a checkout was cloned from.
    """


@dataclass(frozen=True, kw_only=True)
class Remote(HasRepository):
    """
    A git remote, identified by the repository its URL names rather than by its name.
    """

    name: str
    """
    What this checkout calls the remote.
    """


@dataclass(frozen=True, kw_only=True)
class LayeredStackSettings:
    """
    The stack settings this checkout runs on: the shipped defaults and the project's
    settings, with any personal-notes overrides layered on top.
    """

    defaults: Path = PackageLocation.STACK_CONFIGURATION.value
    """
    The shipped defaults file.
    """

    has_fetched_notes: bool = False
    """
    Whether the personal notes were fetched just before, so no remote is asked for them.
    """

    def values(self) -> dict[str, str]:
        """:return: The layered values."""
        values = CommittedStackConfiguration(shipped=self.defaults).values()
        values.update(self._personal_overrides())
        return values

    def _personal_overrides(self) -> dict[str, object]:
        """
        :return: The parsed contents of
            :attr:`ProjectLocation.PERSONAL_STACK_CONFIGURATION` on the personal-notes
            branch, empty where there is no such file. Notes that cannot be read are
            warned about.
        """
        branch = PersonalNotesBranch.from_clone(
            git=GitCommandRunner(working_directory=Path.cwd()), environment=os.environ
        )
        if not self.has_fetched_notes:
            fetch = branch.fetch_from_candidates()
            if fetch.failure is not None:
                logger.warning(
                    "The personal notes could not be read, so the stack settings kept "
                    "there are not applied. Run "
                    f"{PluginLocation.SESSION_START_SCRIPT.path_under_exported_root}, which "
                    "reads the notes or says how to reach them, then run this command "
                    f"again. Git's answer: {fetch.failure.error_output}"
                )
            if fetch.remote is None:
                return {}
        return tomllib.loads(
            branch.text_of(path=ProjectLocation.PERSONAL_STACK_CONFIGURATION) or ""
        )


@dataclass(frozen=True, kw_only=True)
class RemoteResolution:
    """
    Which remote is the fork and which is the upstream, decided without trusting names.
    """

    fork: Remote
    """
    The remote holding the stack.
    """

    upstream: Remote | None
    """
    The remote for the upstream review repository, absent if the checkout has none.
    """

    upstream_repository: Repository
    """
    The upstream, whether or not a remote points at it yet.
    """

    preferred_upstream_name: str
    """
    What the upstream's tracking references are kept under when no remote points at it.
    """

    @property
    def upstream_name(self) -> str:
        """
        :return: The upstream remote's name, or :attr:`preferred_upstream_name` when the
            checkout has no remote for it.
        """
        return self.upstream.name if self.upstream else self.preferred_upstream_name

    @property
    def upstream_location(self) -> str:
        """
        :return: What the upstream is fetched from: its remote's name, or its URL when
            the checkout has no remote for it.
        """
        return (
            self.upstream.name if self.upstream else self.upstream_repository.clone_url
        )

    @classmethod
    def resolve(
        cls,
        *,
        remote_urls: Mapping[str, str],
        upstream_repository: Repository,
        preferred_upstream_name: str,
        fork_repository: Repository | None = None,
        notes_repository: Repository | None = None,
    ) -> RemoteResolution:
        """
        Decide which remote is the fork and which is the upstream.

        Remotes are matched by the repository their URL names, so a checkout whose
        remotes are called anything at all resolves the same way.

        :param remote_urls: Remote name to URL, as git reports them.
        :param upstream_repository: The repository every fork is forked from.
        :param preferred_upstream_name: What to call the upstream remote if one must be
            added.
        :param fork_repository: The fork, when configuration names it outright.
        :param notes_repository: A separate repository holding only notes branches,
            which is never the fork.
        :return: The resolved remotes.
        :raises ForkRemoteNotFoundError: If no remote points at a fork.
        :raises AmbiguousForkRemoteError: If several do and configuration does not
            disambiguate.
        """
        remotes = [
            Remote(repository=Repository.from_remote_url(url=url), name=name)
            for name, url in remote_urls.items()
            if Repository.names_a_repository(url=url)
        ]
        upstream = next(
            (remote for remote in remotes if remote.repository == upstream_repository),
            None,
        )
        candidates = tuple(
            remote
            for remote in remotes
            if remote.repository not in (upstream_repository, notes_repository)
        )
        return cls(
            fork=cls._select_fork(
                candidates=candidates,
                fork_repository=fork_repository,
                upstream_repository=upstream_repository,
            ),
            upstream=upstream,
            upstream_repository=upstream_repository,
            preferred_upstream_name=preferred_upstream_name,
        )

    @classmethod
    def from_checkout(
        cls,
        *,
        values: Mapping[str, str],
        upstream_repository: Repository,
        fork_repository: Repository | None = None,
    ) -> RemoteResolution:
        """
        Resolve this checkout's fork and upstream remotes.

        :param values: The layered stack settings.
        :param upstream_repository: The repository the fork is forked from.
        :param fork_repository: The fork, when the caller already knows it.
        :return: The resolved remotes.
        :raises ForkRemoteNotFoundError: If no remote points at a fork.
        :raises AmbiguousForkRemoteError: If several do and nothing names which one it
            is.
        """
        configured_fork = values.get(StackSetting.FORK_REPOSITORY)
        remote_urls = CurrentCheckout.remote_urls()
        return cls.resolve(
            remote_urls=remote_urls,
            upstream_repository=upstream_repository,
            preferred_upstream_name=values[StackSetting.UPSTREAM_REMOTE],
            fork_repository=fork_repository
            or (Repository.parse(text=configured_fork) if configured_fork else None),
            notes_repository=cls._separate_notes_repository(remote_urls=remote_urls),
        )

    @staticmethod
    def _separate_notes_repository(
        *, remote_urls: Mapping[str, str]
    ) -> Repository | None:
        """
        :param remote_urls: Remote name to URL, as git reports them.
        :return: The repository the personal notes live in when it is not the one the
            checkout was cloned from, ``None`` when they share it or it names none.
        """
        notes_remote = PersonalNotesSetting.REMOTE.resolve(
            project_root=Path.cwd(), environment=os.environ
        )
        notes_url = remote_urls.get(notes_remote, notes_remote)
        if not Repository.names_a_repository(url=notes_url):
            return None
        notes_repository = Repository.from_remote_url(url=notes_url)
        cloned_from = remote_urls.get(GitRemoteName.ORIGIN)
        if (
            cloned_from
            and Repository.from_remote_url(url=cloned_from) == notes_repository
        ):
            return None
        return notes_repository

    @staticmethod
    def _select_fork(
        *,
        candidates: tuple[Remote, ...],
        fork_repository: Repository | None,
        upstream_repository: Repository,
    ) -> Remote:
        """
        Pick the fork from the remotes that are not the upstream.

        :param candidates: The non-upstream remotes.
        :param fork_repository: The fork, when configuration names it outright.
        :param upstream_repository: The upstream, for reporting when nothing qualifies.
        :return: The fork's remote.
        :raises ForkRemoteNotFoundError: If no candidate qualifies.
        :raises AmbiguousForkRemoteError: If several do and configuration does not
            disambiguate.
        """
        if fork_repository:
            named = [
                remote for remote in candidates if remote.repository == fork_repository
            ]
            if not named:
                raise ForkRemoteNotFoundError(upstream_repository=upstream_repository)
            return named[0]
        if not candidates:
            raise ForkRemoteNotFoundError(upstream_repository=upstream_repository)
        if len(candidates) > 1:
            raise AmbiguousForkRemoteError(candidates=candidates)
        return candidates[0]


@dataclass(kw_only=True)
class Configuration:
    """
    Everything this checkout runs on: the layered settings and the remotes they resolve
    to.
    """

    in_review_label: str
    """
    Fork pull request label marking a branch as promoted to the upstream and under
    review.
    """

    rebase_label: str
    """
    Fork pull request label opting a branch into the rebase strategy instead of the
    default merge.
    """

    needs_resolution_label: str
    """
    Fork pull request label marking a branch withheld from promotion pending conflict
    resolution.
    """

    fork_repository: Repository
    """
    The fork that holds the full stack, as GitHub names it.
    """

    fork_remote: str
    """
    Git remote for the fork that holds the full stack.
    """

    upstream_repository: Repository | None
    """
    The repository every fork is forked from, and the only one constant across
    contributors; ``None`` for a project that is not a fork, whose own remote is its
    base.
    """

    upstream_remote: str
    """
    The name the upstream's tracking references are kept under, ``refs/remotes/<it>/``,
    whether or not a remote of that name exists.
    """

    upstream_base: str
    """
    The upstream base branch every stack ultimately targets.
    """

    upstream_location: str
    """
    What the upstream is fetched from: its remote's name, or its URL when the checkout
    has no remote for it.
    """

    @classmethod
    def load(
        cls,
        *,
        path: Path = PackageLocation.STACK_CONFIGURATION.value,
        has_fetched_notes: bool = False,
        fork_repository: Repository | None = None,
        upstream_repository: Repository | None = None,
    ) -> Configuration:
        """
        Parse the layered configuration: the shipped *path*, then the project's committed
        ``.claude/basstler/stack.toml``, then the personal-notes ``.claude/personal/stack.toml``,
        then the repositories passed here. A project naming no upstream follows its own remote,
        see :meth:`following_own_remote`.

        :param path: The shipped defaults file.
        :param has_fetched_notes: Whether the personal notes were fetched just before.
        :param fork_repository: The fork, when the caller already knows it.
        :param upstream_repository: The upstream, when the caller already knows it.
        :return: The layered configuration.
        """
        return cls.from_settings(
            values=LayeredStackSettings(
                defaults=path, has_fetched_notes=has_fetched_notes
            ).values(),
            fork_repository=fork_repository,
            upstream_repository=upstream_repository,
        )

    @classmethod
    def from_settings(
        cls,
        *,
        values: dict[str, str],
        fork_repository: Repository | None = None,
        upstream_repository: Repository | None = None,
    ) -> Configuration:
        """
        :param values: The layered stack settings.
        :param fork_repository: The fork, when the caller already knows it.
        :param upstream_repository: The upstream, when the caller already knows it.
        :return: The configuration those settings make in this checkout.
        """
        upstream_repository = (
            upstream_repository
            or CommittedStackConfiguration.named_upstream_repository(values=values)
        )
        if upstream_repository is None:
            return cls.following_own_remote(values=values)
        resolution = RemoteResolution.from_checkout(
            values=values,
            upstream_repository=upstream_repository,
            fork_repository=fork_repository,
        )
        return cls(
            in_review_label=values[StackSetting.IN_REVIEW_LABEL],
            rebase_label=values[StackSetting.REBASE_LABEL],
            needs_resolution_label=values[StackSetting.NEEDS_RESOLUTION_LABEL],
            fork_repository=resolution.fork.repository,
            fork_remote=resolution.fork.name,
            upstream_repository=upstream_repository,
            upstream_remote=resolution.upstream_name,
            upstream_base=values[StackSetting.UPSTREAM_BASE],
            upstream_location=resolution.upstream_location,
        )

    @classmethod
    def following_own_remote(cls, *, values: dict[str, str]) -> Configuration:
        """
        :param values: Layered stack settings naming no upstream.
        :return: The configuration of a project that is not a fork: the remote
            :attr:`StackSetting.FORK_REMOTE` names stands where the upstream would.
        :raises OwnRemoteNotFoundError: If the clone has no remote of that name.
        """
        own_remote = values[StackSetting.FORK_REMOTE]
        remote_urls = CurrentCheckout.remote_urls()
        if own_remote not in remote_urls:
            raise OwnRemoteNotFoundError(remote_name=own_remote)
        return cls(
            in_review_label=values[StackSetting.IN_REVIEW_LABEL],
            rebase_label=values[StackSetting.REBASE_LABEL],
            needs_resolution_label=values[StackSetting.NEEDS_RESOLUTION_LABEL],
            fork_repository=Repository.from_remote_url(url=remote_urls[own_remote]),
            fork_remote=own_remote,
            upstream_repository=None,
            upstream_remote=own_remote,
            upstream_base=values[StackSetting.UPSTREAM_BASE],
            upstream_location=own_remote,
        )

    @property
    def has_upstream(self) -> bool:
        """
        Whether the project is a fork whose branches are promoted to an upstream.
        """
        return self.upstream_repository is not None

    @classmethod
    def location_of(
        cls,
        *,
        branch: str,
        fork_location: str,
        path: Path = PackageLocation.STACK_CONFIGURATION.value,
    ) -> str:
        """
        Where *branch* is current: the upstream for the upstream base of a project that
        names an upstream, since the fork's copy of that base can lag behind it.

        :param branch: The branch to read.
        :param fork_location: The remote name or URL any other branch is read from.
        :param path: The shipped defaults file.
        :return: The remote name or URL to fetch *branch* from.
        """
        values = LayeredStackSettings(defaults=path).values()
        if StackSetting.UPSTREAM_REPOSITORY not in values:
            return fork_location
        configuration = cls.from_settings(values=values)
        if branch != configuration.upstream_base:
            return fork_location
        return configuration.upstream_location

    @property
    def upstream_base_reference(self) -> UnresolvedRevision:
        """
        The upstream's base branch, as the checkout's tracking reference names it.
        """
        return UnresolvedRevision(
            expression=f"{self.upstream_remote}/{self.upstream_base}"
        )

    def reference_on_fork(self, *, name: str) -> UnresolvedRevision:
        """:param name: A branch or parent name.
        :return: Its reference on the fork remote."""
        return UnresolvedRevision(expression=f"{self.fork_remote}/{name}")

    def print_settings(self) -> None:
        """
        Print the resolved configuration as one ``field<TAB>value`` line per setting.

        Keys are this class's own field names, so a caller reading one by name cannot be
        reading a name this module never prints. A setting with no value is omitted
        rather than printed empty.
        """
        for name, value in vars(self).items():
            if value is None:
                continue
            logger.info(f"{name}{PrintedConfiguration.FIELD_SEPARATOR}{value}")


class PrintedConfiguration(StrEnum):
    """
    How :meth:`Configuration.print_settings` lays a setting out on its line.
    """

    FIELD_SEPARATOR = "\t"
    """
    What separates a setting's name from its value.
    """

    @classmethod
    def read(cls, *, output: str) -> dict[str, str]:
        """
        Read printed configuration back into its settings.

        :param output: What :meth:`Configuration.print_settings` printed.
        :return: Each printed setting's value, by name.
        """
        return dict(line.split(cls.FIELD_SEPARATOR) for line in output.splitlines())
