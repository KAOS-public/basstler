"""
Print the brief a session reads before working one plan item: the plan's header, the
item's entry and live state, its dependencies' readiness and the rules it follows.

Run from the project, whose personal-notes branch it fetches. Prints YAML.
"""

from __future__ import annotations

import sys
import tempfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any

from cyclopts import App, Parameter
from pydantic import Field

from basstler.command_line import plan_item_selection
from basstler.json_model import ValidatedJSONModel
from basstler.plan.check_dependency_readiness import DependencyReadiness
from basstler.plan.dependencies import DependencyResolver
from basstler.plan.item_bootstrap.documents import PlanDocuments, ProjectCheckout
from basstler.plan.item_live_state import ItemLiveState, LiveStateSources
from basstler.plan.other_repository_plans import NotesBranchPlansReader
from basstler.plan.model import (
    ExternalDependency,
    PlanItem,
    PlanManifest,
    ReferenceSource,
)
from basstler.plan.repository_rules import RepositoryRule, RepositoryRules
from basstler.plan.repository_rules_store import RepositoryRulesStore
from basstler.plan.size_limits import Roadmap
from basstler.plan.structure import Plan
from basstler.plan.validation import PlanValidator
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% choosing the item


class ItemSelection(ABC):
    """
    Which of a plan's items to brief.
    """

    @abstractmethod
    def select(self, *, manifest: PlanManifest) -> PlanItem:
        """
        :param manifest: The plan to choose from.
        :raises ItemNotTrackedError: If the plan has no such item.
        :return: The chosen item.
        """


@dataclass(frozen=True, kw_only=True)
class ItemByIdentifier(ItemSelection):
    """
    The item with a given id.
    """

    identifier: str
    """
    The item's id.
    """

    def select(self, *, manifest: PlanManifest) -> PlanItem:
        return manifest.item_named(identifier=self.identifier)


@dataclass(frozen=True, kw_only=True)
class ItemByBranch(ItemSelection):
    """
    The item worked on a given branch.
    """

    branch: str
    """
    The item's branch.
    """

    def select(self, *, manifest: PlanManifest) -> PlanItem:
        return manifest.item_on_branch(branch=self.branch)


# %% the brief


class BriefSections(ValidatedJSONModel):
    """
    What a brief adds to the item's summary and live state.
    """

    dependencies: list[DependencyReadiness]
    """
    Each dependency's live state and whether it is ready to build on.
    """

    external_dependencies_guidance: str | None = None
    """
    What to do with the work an item stacked on that was not handed over, ``None`` for
    an item with none.
    """

    sources_guidance: str | None = None
    """
    What to do with the pages an item's plan names to read while implementing it,
    ``None`` for an item with none.
    """

    repository_rules: list[RepositoryRule] = Field(kw_only=True)
    """
    The rules every plan of the repository follows, one entry each.
    """

    def to_json(self) -> dict[str, Any]:
        """
        :return: The sections, without the guidance the item needs none of.
        """
        return {
            key: value for key, value in super().to_json().items() if value is not None
        }


@dataclass(frozen=True, kw_only=True)
class ItemBrief:
    """
    Everything already known and decided about one plan item.
    """

    manifest: PlanManifest
    """
    The plan the item belongs to.
    """

    item: PlanItem
    """
    The briefed item.
    """

    live_state: ItemLiveState
    """
    What the item's pull request and plan currently say about it.
    """

    dependencies: list[DependencyReadiness]
    """
    One readiness per entry of the item's ``depends_on``, in that order.
    """

    roadmap: Roadmap
    """
    The plan's standing rules.
    """

    repository_rules: RepositoryRules
    """
    The rules every plan of the repository follows.
    """

    @classmethod
    def read(
        cls,
        *,
        project_root: Path,
        plan_identifier: str,
        selection: ItemSelection,
        sources: LiveStateSources,
    ) -> ItemBrief:
        """
        Read the item's plan off the freshly fetched notes branch, its live state, and
        its dependencies' readiness.

        :param project_root: The repository whose notes branch holds the plan.
        :param plan_identifier: The plan's id.
        :param selection: Which item to brief.
        :param sources: Where the item's and its dependencies' live state is read from.
        :raises UnknownPlanError: If the notes branch has no such plan.
        :raises ItemNotTrackedError: If the plan has no such item.
        :raises PlanValidationError: If the manifest breaks a rule.
        :return: The brief.
        """
        documents = PlanDocuments.load(
            plan_identifier=plan_identifier, project_root=project_root
        )
        manifest = PlanManifest(content=documents.manifest)
        item = selection.select(manifest=manifest)
        with (
            tempfile.TemporaryDirectory() as scratch,
            tempfile.TemporaryDirectory() as other_notes,
        ):
            plan_directory = NotesBranchPlansReader.plan_directory(
                plans=ProjectCheckout(project_root=project_root)
                .check_out_manifests(destination=Path(scratch))
                .directory,
                project_root=project_root,
                scratch=Path(other_notes),
            )
            PlanValidator(
                manifest=manifest.content, plan_directory=plan_directory
            ).validate()
            plan = Plan.from_mapping(data=manifest.content)
            dependencies = DependencyReadiness.from_item(
                plan=plan,
                item_identifier=item.identifier,
                live_pull_requests=sources.pull_requests.live_pull_requests_of(
                    references=DependencyResolver(
                        plan=plan, plan_directory=plan_directory
                    ).pull_request_references
                ),
                plan_directory=plan_directory,
            )
        return cls(
            manifest=manifest,
            item=item,
            live_state=ItemLiveState.read(
                manifest=manifest, item=item, sources=sources
            ),
            dependencies=dependencies,
            roadmap=Roadmap.from_text(text=documents.roadmap_text),
            repository_rules=RepositoryRulesStore.from_project_root(
                project_root=project_root
            ).read_fetched(),
        )

    @property
    def sections(self) -> BriefSections:
        """
        What the brief adds to the item's summary and live state.
        """
        return BriefSections(
            dependencies=self.dependencies,
            external_dependencies_guidance=(
                ExternalDependency.guidance if self.item.external_dependencies else None
            ),
            sources_guidance=(ReferenceSource.guidance if self.item.sources else None),
            repository_rules=self.repository_rules.rules,
        )

    def render(self) -> str:
        """
        :return: The brief as YAML: the item's summary and live state, then its
            dependencies, the repository's rules and the plan's standing rules.
        """
        return PlanManifest.summary_text(
            summary={
                **self.manifest.item_header(item=self.item),
                **self.live_state.to_json(),
                **self.sections.to_json(),
                **self.roadmap.standing_rules.to_json(),
            }
        )


# %% command line


class ItemBriefOption(StrEnum):
    """
    The options the command takes.
    """

    PLAN = "--plan"
    """
    The plan's id.
    """

    ITEM = "--item"
    """
    The item's id.
    """

    BRANCH = "--branch"
    """
    The item's branch, in place of its id.
    """


@dataclass(kw_only=True)
class ItemBriefCommandLine:
    """
    The command a skill runs to brief an item.
    """

    sources: LiveStateSources
    """
    Where the item's and its dependencies' live state is read from.
    """

    project_root: Path
    """
    The repository whose notes branch holds the plan.
    """

    @cached_property
    def app(self) -> App:
        """
        :return: The command line, briefing through :meth:`brief`.
        """
        app = App(
            name="basstler.plan.item_brief",
            help="Print the brief a session reads before working one plan item.",
        )
        app.default(self.brief)
        return app

    def brief(
        self,
        *,
        plan_identifier: Annotated[str, Parameter(name=ItemBriefOption.PLAN)],
        item_identifier: Annotated[
            str | None, Parameter(name=ItemBriefOption.ITEM, group=plan_item_selection)
        ] = None,
        branch: Annotated[
            str | None,
            Parameter(name=ItemBriefOption.BRANCH, group=plan_item_selection),
        ] = None,
    ) -> None:
        """
        Print the brief for one item of a plan, as YAML.

        :param plan_identifier: The plan's id.
        :param item_identifier: The item's id.
        :param branch: The item's branch, in place of its id.
        """
        selection = (
            ItemByBranch(branch=branch)
            if branch is not None
            else ItemByIdentifier(identifier=item_identifier)
        )
        item_brief = ItemBrief.read(
            project_root=self.project_root,
            plan_identifier=plan_identifier,
            selection=selection,
            sources=self.sources,
        )
        logger.info(item_brief.render().rstrip("\n"))


def main() -> int:
    """
    Print the brief the command line asks for, reading live state from GitHub.

    :return: The process exit code.
    """
    ItemBriefCommandLine(
        sources=LiveStateSources.from_environment(project_root=Path.cwd()),
        project_root=Path.cwd(),
    ).app(sys.argv[1:], result_action="return_value")
    return 0


if __name__ == "__main__":
    sys.exit(main())
