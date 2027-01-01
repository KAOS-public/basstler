#!/usr/bin/env python3
"""
The plan hub: every repository whose personal-notes branch holds plans, served as one
site, the hub file naming the site, the registry repository and the repositories.

Usage:
    python3 -m basstler.plan_site.hub register --hub <hub.yaml> --repository <owner/repo> \\
        [--registry <owner/repo>] [--site-url <url>] --output <out>
    python3 -m basstler.plan_site.hub page-url --hub <hub.yaml> --repository <owner/repo> \\
        [--plan <plan-id> [--item <item-id>]]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.git.remote_branch import RemoteBranch
from basstler.github.login_lending import GitHubLoginLendingRunner
from basstler.github.repository import GitHubAddress, HasRepository, Repository
from basstler.locations import ProjectLocation
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan.structure import Item
from basstler.plan_site.build_progress import ProgressTeller
from basstler.plan_site.exceptions import (
    MalformedHubEntryError,
    MalformedHubListError,
    MissingHubFileKeyError,
    PlansCheckoutFailedError,
    RegistryUnreadableError,
)
from basstler.plan_site.workflows import PlanSiteSecret
from basstler.shell_configuration import PersonalNotesSetting
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import NamedTextStream, TextFile
from basstler.git.command_options import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""


class HubCommand(StrEnum):
    """
    The subcommands the hub command runs.
    """

    REGISTER = "register"
    """
    List a repository in the hub file.
    """

    PAGE_URL = "page-url"
    """
    Print the address of a page on the site.
    """


class HubFileKey(StrEnum):
    """
    The keys a hub file is written with, each spelled once.
    """

    SITE_URL = "site_url"
    """
    The address the site is served from.
    """

    REGISTRY = "registry"
    """
    The repository whose copy of the file holds the complete list.
    """

    NOTES_BRANCH = "notes_branch"
    """
    The branch every listed repository keeps its notes on.
    """

    REPOSITORIES = "repositories"
    """
    Every repository the site publishes.
    """


@dataclass(frozen=True, kw_only=True)
class SiteAddress:
    """
    The address a plan site is served from, and the address of every page on it.
    """

    site_url: str
    """
    The address the whole site is served from, with or without a trailing slash.
    """

    api_root: str = GitHubAddress.API
    """
    Where the site's pages read pull requests' live states from GitHub's REST API.
    """

    listed_repositories: tuple[Repository, ...] = ()
    """
    The repositories the hub file lists, each spelled as its pages' addresses spell it.
    """

    @property
    def hub_url(self) -> str:
        """
        The hub's address, which every page links back up to.
        """
        return f"{self.site_url.rstrip('/')}/"

    def repository_url(self, *, repository: Repository | str) -> str:
        """
        :param repository: The repository, as ``owner/repo`` in any letter case.
        :return: The address of that repository's index of plans, spelled as the site
            spells it, since a site's addresses do tell letter case apart.
        """
        named = Repository.parse(text=str(repository))
        spelled = next(
            (listed for listed in self.listed_repositories if listed == named), named
        )
        return f"{self.hub_url}{spelled}/"

    def plan_url(self, *, repository: Repository | str, plan_identifier: str) -> str:
        """
        :param repository: The repository whose notes hold the plan.
        :param plan_identifier: The plan's directory name.
        :return: The address the plan's page is served from.
        """
        return f"{self.repository_url(repository=repository)}{plan_identifier}/"

    def plan_file_url(
        self, *, repository: Repository | str, plan_identifier: str, file: Path
    ) -> str:
        """
        :param repository: The repository whose notes hold the plan.
        :param plan_identifier: The plan's directory name.
        :param file: A file the build writes beside the plan's page.
        :return: The address that file is served from.
        """
        return f"{self.plan_url(repository=repository, plan_identifier=plan_identifier)}{file.as_posix()}"

    def item_url(
        self,
        *,
        repository: Repository | str,
        plan_identifier: str,
        item_identifier: str,
    ) -> str:
        """
        :param repository: The repository whose notes hold the plan.
        :param plan_identifier: The plan's directory name.
        :param item_identifier: The item's identifier.
        :return: The address of the item's card on its plan's page.
        """
        return (
            f"{self.plan_url(repository=repository, plan_identifier=plan_identifier)}"
            f"#{Item.anchor_of(identifier=item_identifier)}"
        )

    def page_url(
        self,
        *,
        repository: Repository | str,
        plan_identifier: str | None = None,
        item_identifier: str | None = None,
    ) -> str:
        """
        :param repository: The repository whose notes hold the plan.
        :param plan_identifier: The plan's directory name, ``None`` for no plan.
        :param item_identifier: The plan's item, ``None`` for no item; it names no page
            without its plan, so it is left out then.
        :return: The address of the narrowest page those name.
        """
        if plan_identifier is None:
            return self.repository_url(repository=repository)
        if item_identifier is None:
            return self.plan_url(repository=repository, plan_identifier=plan_identifier)
        return self.item_url(
            repository=repository,
            plan_identifier=plan_identifier,
            item_identifier=item_identifier,
        )


@dataclass(kw_only=True)
class PlanHub:
    """
    The hub file's content.
    """

    registry: str | None
    """
    The ``owner/repo`` whose notes hold the complete list, ``None`` for a hub no
    repository records.
    """

    repositories: list[Any] = field(default_factory=list)
    """
    Every ``owner/repo`` whose plans the site shows, in the order they are shown, and
    whatever else the file lists by mistake.
    """

    site_url: str | None = None
    """
    The address the site is served from, or ``None`` before one was chosen.
    """

    notes_branch: str = PersonalNotesSetting.BRANCH.default
    """
    The branch each listed repository keeps its notes on.
    """

    @classproperty
    def file_header(cls) -> str:
        """
        The comment every written hub file opens with.
        """
        return (
            "# The plan hub. Generated by basstler.plan_site.hub: every listed repository's "
            "notes\n"
            "# carry a copy, and the registry's copy is the one whose list is complete. "
            "The\n"
            "# site is built from every listed repository's plans by basstler.plan_site.\n"
        )

    @classmethod
    def from_mapping(cls, *, data: dict[str, Any]) -> PlanHub:
        """
        :param data: The parsed hub file.
        :return: The hub it describes.
        :raises MissingHubFileKeyError: If the file names no registry.
        :raises MalformedHubListError: If its repositories are no list.
        """
        if HubFileKey.REGISTRY not in data:
            raise MissingHubFileKeyError(
                hub_path=SiteProjectLocation.PLAN_HUB, key=HubFileKey.REGISTRY
            )
        listed = data.get(HubFileKey.REPOSITORIES) or []
        if not isinstance(listed, list):
            raise MalformedHubListError(
                hub_path=SiteProjectLocation.PLAN_HUB, listed=listed
            )
        return cls(
            registry=data[HubFileKey.REGISTRY],
            repositories=cls.distinct_entries(entries=listed),
            site_url=data.get(HubFileKey.SITE_URL),
            notes_branch=data.get(HubFileKey.NOTES_BRANCH)
            or PersonalNotesSetting.BRANCH.default,
        )

    @staticmethod
    def names_a_repository(*, entry: Any) -> bool:
        """
        :param entry: One entry of a hub file's list, as its YAML reads.
        :return: Whether it is an ``owner/repo``.
        """
        return isinstance(entry, str) and Repository.is_full_name(text=entry)

    @classmethod
    def distinct_entries(cls, *, entries: list[Any]) -> list[Any]:
        """
        :param entries: What a hub file lists, each as ``owner/repo`` unless it is
            malformed.
        :return: Each repository once, as it is spelled first, and each malformed entry
            as it is; a further spelling of a repository is warned about.
        """
        distinct = []
        listed_names: dict[Repository, str] = {}
        for entry in entries:
            if not cls.names_a_repository(entry=entry):
                distinct.append(entry)
                continue
            repository = Repository.parse(text=entry)
            if repository not in listed_names:
                listed_names[repository] = entry
                distinct.append(entry)
                continue
            listed_name = listed_names[repository]
            if listed_name != entry:
                logger.warning(
                    f"{SiteProjectLocation.PLAN_HUB.as_posix()} lists {listed_name} and {entry}, "
                    f"which are one repository; it is shown once, as {listed_name}."
                )
        return distinct

    @classmethod
    def from_yaml(cls, *, text: str | None) -> PlanHub | None:
        """
        :param text: The hub file's content, which may be absent.
        :return: The hub, or ``None`` when there is no file or it is empty.
        """
        data = yaml.safe_load(
            NamedTextStream(text=text or "", path=SiteProjectLocation.PLAN_HUB)
        )
        return cls.from_mapping(data=data) if data else None

    @classmethod
    def load(cls, *, path: Path) -> PlanHub | None:
        """
        :param path: The hub file, which may not exist.
        :return: The hub, or ``None`` when the file is absent or empty.
        """
        return (
            cls.from_yaml(text=TextFile(path=path).read()) if path.is_file() else None
        )

    @classmethod
    def from_registry(
        cls, *, registry: Repository, remote_root: str = GitHubAddress.WEB
    ) -> PlanHub | None:
        """
        Read the hub file off the registry's notes branch.

        :param registry: The repository whose notes hold the hub file.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :return: The hub file, or ``None`` when the registry has none.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        """
        return cls.from_yaml(
            text=NotesBranch.read_registry_file(
                registry=registry,
                path=SiteProjectLocation.PLAN_HUB,
                remote_root=remote_root,
            )
        )

    def to_text(self) -> str:
        """
        :return: The hub file's content, header comment first.
        """
        data = {
            HubFileKey.SITE_URL.value: self.site_url,
            HubFileKey.REGISTRY.value: self.registry,
            HubFileKey.NOTES_BRANCH.value: self.notes_branch,
            HubFileKey.REPOSITORIES.value: self.repositories,
        }
        return self.file_header + yaml.safe_dump(data, sort_keys=False)

    @classmethod
    def published_repositories(
        cls,
        *,
        notes_branch: RemoteBranch,
        notes_repository: Repository,
        remote_root: str = GitHubAddress.WEB,
    ) -> list[Repository]:
        """
        :param notes_branch: The notes branch of *notes_repository*.
        :param notes_repository: The repository whose notes name the registry.
        :param remote_root: Where the registry is fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :return: *notes_repository*, then every other repository the registry's hub
            file lists.
        :raises GitCommandFailed: If the notes branch cannot be read.
        """
        own_copy = cls.from_yaml(
            text=notes_branch.read_file(path=SiteProjectLocation.PLAN_HUB)
        )
        if own_copy is None:
            return [notes_repository]
        return [
            notes_repository,
            *own_copy.other_published_repositories(
                notes_repository=notes_repository,
                notes_branch_name=notes_branch.name,
                remote_root=remote_root,
            ),
        ]

    def other_published_repositories(
        self,
        *,
        notes_repository: Repository,
        notes_branch_name: str,
        remote_root: str = GitHubAddress.WEB,
    ) -> list[Repository]:
        """
        :param notes_repository: The repository whose notes hold this copy.
        :param notes_branch_name: The branch they are on.
        :param remote_root: Where the registry is fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :return: Every repository but *notes_repository* the registry's hub file lists.
        :raises RegistryUnreadableError: If the registry is another repository whose
            notes branch cannot be fetched.
        :raises MalformedHubEntryError: If an entry of that file names no repository.
        """
        registry = Repository.parse(text=self.registry)
        is_the_registry_s_copy = (
            registry == notes_repository
            and notes_branch_name == PersonalNotesSetting.BRANCH.default
        )
        hub = (
            self
            if is_the_registry_s_copy
            else self.from_registry(registry=registry, remote_root=remote_root) or self
        )
        listed = dict.fromkeys(hub.listed_repositories)
        return [repository for repository in listed if repository != notes_repository]

    @property
    def listed_repositories(self) -> tuple[Repository, ...]:
        """
        :attr:`repositories`, parsed.

        :raises MalformedHubEntryError: If an entry names no repository.
        """
        for entry in self.repositories:
            if not self.names_a_repository(entry=entry):
                raise MalformedHubEntryError(
                    hub_path=SiteProjectLocation.PLAN_HUB, entry=entry
                )
        return self.well_formed_repositories

    @property
    def well_formed_repositories(self) -> tuple[Repository, ...]:
        """
        :attr:`repositories`, parsed, without the entries that name no repository.
        """
        return tuple(
            Repository.parse(text=entry)
            for entry in self.repositories
            if self.names_a_repository(entry=entry)
        )

    @property
    def site_address(self) -> SiteAddress | None:
        """
        The address the site is served from, ``None`` before one was chosen.
        """
        if not self.site_url:
            return None
        return SiteAddress(
            site_url=self.site_url, listed_repositories=self.well_formed_repositories
        )

    def register(self, *, repository: str) -> bool:
        """
        :param repository: The ``owner/repo`` to list.
        :return: Whether it was not listed before.
        """
        if Repository.parse(text=repository) in self.well_formed_repositories:
            return False
        self.repositories.append(repository)
        return True

    def differs_from(self, *, path: Path) -> bool:
        """
        :param path: A hub file, which may not exist.
        :return: Whether writing this one there changes it.
        """
        return not path.is_file() or TextFile(path=path).read() != self.to_text()


@dataclass(frozen=True, kw_only=True)
class PlanHistory:
    """
    When a plan was created and last changed on its notes branch.
    """

    created_at: datetime
    """
    The commit time of the first commit that wrote the plan.
    """

    modified_at: datetime
    """
    The commit time of the latest commit that changed it.
    """


@dataclass(frozen=True, kw_only=True)
class RegistryFileReading:
    """
    What came of looking for a file in the registry's notes.
    """

    text: str | None = None
    """
    The file, ``None`` when there is none or :attr:`problem` says why nobody knows.
    """

    problem: RegistryUnreadableError | None = None
    """
    Why the notes could not be read, ``None`` when they were.
    """


@dataclass(frozen=True, kw_only=True)
class NotesBranch(HasRepository):
    """
    One listed repository's notes branch, fetched into a scratch repository.
    """

    git: GitCommandRunner
    """
    Runs git in the scratch repository the branch was fetched into, with the viewer's
    ``gh`` login lent for GitHub, so a private repository's notes can be read.
    """

    @classproperty
    def remote(cls) -> str:
        """
        The name a scratch repository gives the repository whose notes branch it
        fetches.
        """
        return "origin"

    @classproperty
    def tip(cls) -> str:
        """
        The ref the fetched notes branch is read from.
        """
        return "FETCH_HEAD"

    @classproperty
    def prefetch_batch_size(cls) -> int:
        """
        How many file contents one request downloads, few enough for any command line.
        """
        return 200

    @classmethod
    def fetch(
        cls,
        *,
        repository: Repository,
        branch: str,
        remote_root: str,
        scratch: Path,
        progress: ProgressTeller | None = None,
    ) -> NotesBranch | None:
        """
        :param repository: The repository to fetch from.
        :param branch: Its notes branch.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :param scratch: An empty directory of its own to fetch into.
        :param progress: What is told why it cannot be fetched, ``None`` to tell nobody.
        :return: The fetched branch, or ``None`` when it cannot be fetched.
        """
        scratch.mkdir(parents=True, exist_ok=True)
        git = GitHubLoginLendingRunner(working_directory=scratch, is_attended=False)
        git.run("init", GitOption.QUIET)
        git.run(
            "remote", "add", cls.remote, repository.clone_url_under(root=remote_root)
        )
        # The whole history without old file contents dates each plan; checking a file
        # out downloads its content from the remote when it is needed.
        fetched = git.attempt(
            "fetch",
            GitOption.QUIET,
            GitOption.WITHOUT_FILE_CONTENTS,
            GitOption.END_OF_OPTIONS,
            cls.remote,
            branch,
        )
        if not fetched.succeeded:
            if progress is not None:
                progress.name_unread(
                    name=repository.full_name, reason=fetched.error_output
                )
            logger.warning(
                f"{repository}: cannot fetch {branch}: {fetched.error_output}; "
                f"{PlanSiteSecret.private_repository_correction}"
            )
            return None
        return cls(repository=repository, git=git)

    def read(self, *, path: Path) -> str | None:
        """
        :param path: A file's path relative to the branch's root.
        :return: The file's content, or ``None`` when the branch has no such file.
        :raises GitCommandFailed: If the file cannot be downloaded.
        """
        return self.git.read_file_at(commit=self.tip, path=path)

    @classmethod
    def read_registry_file(
        cls, *, registry: Repository, path: Path, remote_root: str = GitHubAddress.WEB
    ) -> str | None:
        """
        :param registry: The repository whose notes hold the file.
        :param path: A file's path relative to the notes branch's root.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :return: The file's content, or ``None`` when the registry's notes have no such
            file.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        """
        reading = cls.reading_of_registry_file(
            registry=registry, path=path, remote_root=remote_root
        )
        if reading.problem is not None:
            raise reading.problem
        return reading.text

    @classmethod
    def reading_of_registry_file(
        cls, *, registry: Repository, path: Path, remote_root: str
    ) -> RegistryFileReading:
        """
        :meth:`read_registry_file`, which says why it found nothing out instead of
        raising it.
        """
        notes_branch = PersonalNotesSetting.BRANCH.default
        fetching = ProgressTeller()
        with tempfile.TemporaryDirectory() as scratch:
            notes = cls.fetch(
                repository=registry,
                branch=notes_branch,
                remote_root=remote_root,
                scratch=Path(scratch),
                progress=fetching,
            )
            if notes is None:
                [unread] = fetching.progress.unread_sources
                return RegistryFileReading(
                    problem=RegistryUnreadableError.for_reason(
                        reason=unread.reason,
                        registry=registry,
                        notes_branch=notes_branch,
                        private_repository_correction=PlanSiteSecret.private_repository_correction,
                    )
                )
            return RegistryFileReading(text=notes.read(path=path))

    def history_of(self, *, plan_directory_name: str) -> PlanHistory | None:
        """
        :param plan_directory_name: A plan's directory under the plans directory.
        :return: When the branch first and last changed it, ``None`` when it never did.
        """
        dates = self.git.run(
            "log",
            GitOption.NO_SHOW_SIGNATURE,
            GitOption.COMMITTER_DATE_FORMAT,
            self.tip,
            GitOption.END_OF_OPTIONS,
            (ProjectLocation.PLANS / plan_directory_name).as_posix(),
        ).splitlines()
        if not dates:
            return None
        return PlanHistory(
            created_at=datetime.fromisoformat(dates[-1]),
            modified_at=datetime.fromisoformat(dates[0]),
        )

    def check_out_plans(self) -> Path:
        """
        Write the branch's plans directory out as plain files, downloading their
        contents in a few requests first rather than one request a file.

        :raises PlansCheckoutFailedError: If the plans cannot be written out.
        :return: The plans directory, empty when the branch has none.
        """
        plans = ProjectLocation.PLANS.as_posix()
        contents = self.git.run(
            "ls-tree",
            GitOption.RECURSIVE,
            GitOption.OBJECT_NAME_FORMAT,
            self.tip,
            GitOption.END_OF_OPTIONS,
            plans,
        ).split()
        if contents:
            self.prefetch(contents=contents)
            checked_out = self.git.attempt(
                "checkout", self.tip, GitOption.END_OF_OPTIONS, plans
            )
            if not checked_out.succeeded:
                raise PlansCheckoutFailedError(
                    repository=self.repository, error_output=checked_out.error_output
                )
        plans_directory = self.git.working_directory / ProjectLocation.PLANS
        plans_directory.mkdir(parents=True, exist_ok=True)
        return plans_directory

    def prefetch(self, *, contents: list[str]) -> None:
        """
        Download file contents the filtered fetch left out, a batch a request, leaving
        the fetched branch's tip where it is. A batch that fails is left for the
        checkout to download file by file.

        :param contents: The object ids of the contents.
        """
        for start in range(0, len(contents), self.prefetch_batch_size):
            self.git.attempt(
                GitOption.CONFIGURATION,
                "fetch.negotiationAlgorithm=noop",
                "fetch",
                GitOption.QUIET,
                GitOption.NO_TAGS,
                GitOption.NO_WRITE_FETCH_HEAD,
                GitOption.NO_SUBMODULES,
                GitOption.WITHOUT_FILE_CONTENTS,
                GitOption.END_OF_OPTIONS,
                self.remote,
                *contents[start : start + self.prefetch_batch_size],
            )


def main() -> int:
    """
    Parse arguments and run the subcommand. See the module docstring.
    """
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    register_parser = subcommands.add_parser(HubCommand.REGISTER)
    register_parser.add_argument("--hub", required=True, type=Path)
    register_parser.add_argument("--repository", required=True)
    register_parser.add_argument("--registry", default=None)
    register_parser.add_argument("--site-url", default=None)
    register_parser.add_argument("--output", required=True, type=Path)
    page_url_parser = subcommands.add_parser(HubCommand.PAGE_URL)
    page_url_parser.add_argument("--hub", required=True, type=Path)
    page_url_parser.add_argument("--repository", required=True)
    page_url_parser.add_argument("--plan", default=None)
    page_url_parser.add_argument("--item", default=None)
    arguments = parser.parse_args()

    if arguments.command == HubCommand.PAGE_URL:
        return print_page_url(arguments)
    return register_repository(arguments)


def print_page_url(arguments: argparse.Namespace) -> int:
    """
    Print the address of the page ``page-url`` names.

    :param arguments: The parsed ``page-url`` arguments.
    :return: The exit status: 1 when the hub file names no site.
    """
    hub = PlanHub.load(path=arguments.hub)
    if hub is None or hub.site_address is None:
        logger.error(f"{arguments.hub} names no plan site.")
        return 1
    logger.info(
        hub.site_address.page_url(
            repository=arguments.repository,
            plan_identifier=arguments.plan,
            item_identifier=arguments.item,
        )
    )
    return 0


def register_repository(arguments: argparse.Namespace) -> int:
    """
    List ``register``'s repository in the hub file and write the result.

    :param arguments: The parsed ``register`` arguments.
    :return: The exit status.
    """
    hub = PlanHub.load(path=arguments.hub) or PlanHub(
        registry=arguments.registry or arguments.repository
    )
    hub.register(repository=arguments.repository)
    if arguments.site_url:
        hub.site_url = arguments.site_url
    changed = hub.differs_from(path=arguments.hub)
    TextFile(path=arguments.output).write(text=hub.to_text())
    logger.info(json.dumps({"changed": changed}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
