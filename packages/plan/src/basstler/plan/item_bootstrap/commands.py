"""
The item-bootstrap commands, one per operation.
"""

from __future__ import annotations

import argparse
import os
from abc import abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basstler.class_property import classproperty
from basstler.command_line import Command
from basstler.git.commands import GitCommandRunner
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.plan.dependencies import DependencyReference
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.item_bootstrap.blockers import BranchReport, OwnedBlocker
from basstler.plan.item_bootstrap.check import ItemCheckRequest, StalenessReport
from basstler.plan.item_bootstrap.move import ItemMove
from basstler.plan.item_bootstrap.opening import WorkOpener, WorkOpenRequest
from basstler.plan.item_bootstrap.record import ItemRecordRequest
from basstler.plan.item_bootstrap.report import BootstrapReport, OperationReport
from basstler.plan.item_bootstrap.update import ItemUpdateRequest
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    ReferenceSource,
)
from basstler.plan.model_alias import ModelAlias
from basstler.plan.work_classification import WorkKind
from basstler.text_file import TextFile

# %% commands


@dataclass(frozen=True, kw_only=True)
class BootstrapCommand(Command):
    """
    One operation this module's command line offers.
    """

    @abstractmethod
    def run(
        self, *, arguments: argparse.Namespace, project_root: Path
    ) -> OperationReport:
        """
        Do the work the parsed command line asks for.

        :param arguments: The parsed command line.
        :param project_root: The repository to run within.
        :return: What the operation found or wrote.
        """

    @staticmethod
    def parser() -> argparse.ArgumentParser:
        """
        :return: The argument parser, built from every command.
        """
        parser = argparse.ArgumentParser(
            description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
        )
        subcommands = parser.add_subparsers(dest="subcommand", required=True)
        for command in BootstrapCommand.every_command():
            command.declare_arguments(
                parser=subcommands.add_parser(
                    command.invoked_as, help=command.description
                )
            )
        return parser

    @staticmethod
    def declare_difficulty_argument(*, parser: argparse.ArgumentParser) -> None:
        """
        Let the command set how hard the item is, as a difficulty or as the model an
        item recorded before items recorded one.

        :param parser: The command's own parser.
        """
        difficulty = parser.add_mutually_exclusive_group()
        difficulty.add_argument("--difficulty", type=ItemDifficulty)
        difficulty.add_argument(
            "--recommended-model",
            dest="difficulty",
            type=lambda alias: ItemDifficulty.from_recommended_model(
                recommended_model=ModelAlias(alias)
            ),
            help="The model an item recorded before; set as the difficulty it stood for",
        )

    @staticmethod
    def declare_sources_argument(*, parser: argparse.ArgumentParser) -> None:
        """
        Let the command set the pages to read while implementing the item.

        :param parser: The command's own parser.
        """
        parser.add_argument(
            "--sources",
            type=lambda path: ReferenceSource.read_list(path=Path(path)),
            default=[],
            help=(
                "A YAML file listing pages to read while implementing the item, as CSL "
                "items with an id, type, title, URL and optionally a note; each is added "
                "to the item's sources, replacing the one at its address"
            ),
        )


@dataclass(frozen=True, kw_only=True)
class RecordCommand(BootstrapCommand):
    """
    Writes an item's manifest entry, and a standing rule it settled.
    """

    @classproperty
    def description(cls) -> str:
        return "Write an item's manifest entry and its roadmap entry, if any"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        Declares the item, its status and what a new entry is written from; see
        :meth:`Command.declare_arguments`.
        """
        parser.add_argument("--plan", required=True)
        parser.add_argument("--item", required=True)
        parser.add_argument("--status", required=True, type=ItemStatus)
        parser.add_argument("--roadmap-entry")
        parser.add_argument("--title")
        parser.add_argument("--track")
        parser.add_argument(
            "--depends-on",
            type=lambda text: DependencyReference.from_text(text=text),
            action="append",
            help=(
                "What the item depends on, as depends_on writes it; repeat for each. An "
                "existing item's dependencies are replaced"
            ),
        )
        self.declare_difficulty_argument(parser=parser)
        parser.add_argument("--kind", type=WorkKind)
        self.declare_sources_argument(parser=parser)

    def run(
        self, *, arguments: argparse.Namespace, project_root: Path
    ) -> BootstrapReport:
        return ItemRecordRequest(
            plan_identifier=arguments.plan,
            item_identifier=arguments.item,
            status=arguments.status,
            roadmap_entry=arguments.roadmap_entry,
            title=arguments.title,
            track=arguments.track,
            depends_on=arguments.depends_on,
            difficulty=arguments.difficulty,
            kind=arguments.kind,
            sources_to_add=arguments.sources,
        ).record(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class OpenCommand(BootstrapCommand):
    """
    Creates the item's branch and draft pull request, and records them.
    """

    @classproperty
    def description(cls) -> str:
        return "Create the item's branch and draft pull request"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        :meth:`Command.declare_arguments`: the item to open, its branch, base and
        session, and its pull request.
        """
        parser.add_argument("--plan", required=True)
        parser.add_argument("--item", required=True)
        parser.add_argument("--branch", required=True)
        parser.add_argument("--base", required=True)
        parser.add_argument("--session", required=True)
        parser.add_argument(
            "--pull-request-title",
            help="Required unless --pull-request-number is given",
        )
        parser.add_argument(
            "--pull-request-body",
            type=Path,
            help="Required unless --pull-request-number is given",
        )
        parser.add_argument(
            "--pull-request-number",
            type=int,
            help="Record a pull request the caller already created, instead of creating one",
        )
        parser.add_argument("--remote", default="origin")

    def run(
        self, *, arguments: argparse.Namespace, project_root: Path
    ) -> BootstrapReport:
        return WorkOpener(project_root=project_root, remote=arguments.remote).open(
            request=WorkOpenRequest(
                plan_identifier=arguments.plan,
                item_identifier=arguments.item,
                branch=arguments.branch,
                base_branch=arguments.base,
                session_url=arguments.session,
                pull_request_title=arguments.pull_request_title,
                pull_request_body=(
                    TextFile(path=arguments.pull_request_body).read()
                    if arguments.pull_request_body
                    else None
                ),
                pull_request_number=arguments.pull_request_number,
            ),
        )


@dataclass(frozen=True, kw_only=True)
class UpdateCommand(BootstrapCommand):
    """
    Sets an item's recorded fields, reading prose from files.
    """

    @classproperty
    def description(cls) -> str:
        return "Set an item's recorded fields"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        Declares the item and each recorded field the command can set; see
        :meth:`Command.declare_arguments`.
        """
        parser.add_argument("--plan", required=True)
        parser.add_argument("--item", required=True)
        parser.add_argument("--status", type=ItemStatus)
        parser.add_argument("--branch")
        parser.add_argument("--pull-request-number", type=int)
        parser.add_argument("--session")
        self.declare_difficulty_argument(parser=parser)
        parser.add_argument("--kind", type=WorkKind)
        notes = parser.add_mutually_exclusive_group()
        notes.add_argument(
            "--notes", type=Path, help="A file whose text becomes the item's notes"
        )
        notes.add_argument(
            "--append-notes",
            type=Path,
            help="A file whose text is added to the item's notes as a new paragraph",
        )
        parser.add_argument(
            "--blockers",
            type=Path,
            action="append",
            help=(
                "A file whose text becomes one blocker; repeat for each. An empty file "
                "adds none, so one alone leaves the item without blockers"
            ),
        )
        self.declare_sources_argument(parser=parser)

    def run(
        self, *, arguments: argparse.Namespace, project_root: Path
    ) -> BootstrapReport:
        values_by_key: dict[ManifestKey, Any] = {
            manifest_key: value
            for manifest_key, value in (
                (ManifestKey.STATUS, arguments.status),
                (ManifestKey.BRANCH, arguments.branch),
                (ManifestKey.PULL_REQUEST_NUMBER, arguments.pull_request_number),
                (ManifestKey.SESSION, arguments.session),
                (ManifestKey.DIFFICULTY, arguments.difficulty),
                (ManifestKey.KIND, arguments.kind),
            )
            if value is not None
        }
        if arguments.notes:
            values_by_key[ManifestKey.NOTES] = TextFile(path=arguments.notes).read()
        if arguments.blockers:
            blocker_texts = [
                TextFile(path=blocker).read().strip() for blocker in arguments.blockers
            ]
            values_by_key[ManifestKey.BLOCKERS] = [
                text for text in blocker_texts if text
            ]
        return ItemUpdateRequest(
            plan_identifier=arguments.plan,
            item_identifier=arguments.item,
            values_by_key=values_by_key,
            notes_to_append=(
                TextFile(path=arguments.append_notes).read()
                if arguments.append_notes
                else None
            ),
            sources_to_add=arguments.sources,
        ).update(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class MoveCommand(BootstrapCommand):
    """
    Moves an item into another plan, with every reference to it.
    """

    @classproperty
    def description(cls) -> str:
        return "Move an item into another plan, with every reference to it"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        :meth:`Command.declare_arguments`: the item, the plan it leaves, and the plan
        and track it joins.
        """
        parser.add_argument("--plan", required=True)
        parser.add_argument("--item", required=True)
        parser.add_argument("--to-plan", required=True)
        parser.add_argument(
            "--track", required=True, help="A track of the plan the item joins"
        )

    def run(
        self, *, arguments: argparse.Namespace, project_root: Path
    ) -> BootstrapReport:
        access = NotesRepositoryAccess.from_clone(
            project_root=project_root, environment=os.environ
        )
        return ItemMove(
            plan_identifier=arguments.plan,
            item_identifier=arguments.item,
            destination_plan_identifier=arguments.to_plan,
            track=arguments.track,
            origin_url=GitCommandRunner(
                working_directory=project_root
            ).configured_remote_url(remote="origin")
            or "",
            notes_repository=None if access is None else access.notes_repository,
            pull_request_source=GitHubPullRequestSource.from_environment(
                reads_check_states=False
            ),
        ).push(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class CheckCommand(BootstrapCommand):
    """
    Reports which of an item's recorded fields local git contradicts.
    """

    @classproperty
    def description(cls) -> str:
        return "Report which recorded fields local git contradicts"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        :meth:`Command.declare_arguments`: the item to check and the remote to check it
        on.
        """
        parser.add_argument("--plan", required=True)
        parser.add_argument("--item", required=True)
        parser.add_argument("--remote", default="origin")

    def run(
        self, *, arguments: argparse.Namespace, project_root: Path
    ) -> StalenessReport:
        return ItemCheckRequest(
            plan_identifier=arguments.plan,
            item_identifier=arguments.item,
            remote=arguments.remote,
        ).check(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class ResolveCommand(BootstrapCommand):
    """
    Names the plan and the item a branch belongs to.
    """

    @classproperty
    def description(cls) -> str:
        return "Name the plan and item a branch belongs to"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        :meth:`Command.declare_arguments`: the branch to resolve.
        """
        parser.add_argument("--branch", required=True)

    def run(self, *, arguments: argparse.Namespace, project_root: Path) -> BranchReport:
        return BranchReport.from_branch(
            branch=arguments.branch, project_root=project_root
        )


@dataclass(frozen=True, kw_only=True)
class BlockCommand(BootstrapCommand):
    """
    Records an owner's blocker on the item a branch carries.
    """

    @classproperty
    def description(cls) -> str:
        return "Record your own blocker on the item a branch carries"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        :meth:`Command.declare_arguments`: the branch, the blocker's owner and its
        reason.
        """
        parser.add_argument("--branch", required=True)
        parser.add_argument("--owner", required=True)
        parser.add_argument(
            "--reason",
            required=True,
            type=Path,
            help="A file whose text is the blocker",
        )

    def run(self, *, arguments: argparse.Namespace, project_root: Path) -> BranchReport:
        return OwnedBlocker(
            branch=arguments.branch,
            owner=arguments.owner,
            reason=TextFile(path=arguments.reason).read().strip(),
        ).write(project_root=project_root)


@dataclass(frozen=True, kw_only=True)
class UnblockCommand(BootstrapCommand):
    """
    Withdraws an owner's blocker from the item a branch carries.
    """

    @classproperty
    def description(cls) -> str:
        return "Clear your own blocker from the item a branch carries"

    def declare_arguments(self, *, parser: argparse.ArgumentParser) -> None:
        """
        :meth:`Command.declare_arguments`: the branch and the owner of its blocker.
        """
        parser.add_argument("--branch", required=True)
        parser.add_argument("--owner", required=True)

    def run(self, *, arguments: argparse.Namespace, project_root: Path) -> BranchReport:
        return OwnedBlocker(branch=arguments.branch, owner=arguments.owner).write(
            project_root=project_root
        )
