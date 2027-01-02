"""
Tests for plan/manifest_tools.py: reading a plan.yaml's id and items, validating it and
rendering the branch->plan-id reverse index.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

import basstler.plan.manifest_tools
from basstler.plan.dependencies import ItemReference, PlanDirectory
from basstler.locations import ProjectLocation
from basstler.plan.exceptions import (
    BranchNotText,
    MalformedBranchIndexError,
    MissingDifficulty,
    PlanValidationError,
    RemovedItemStillNamed,
    ValidationProblem,
)
from basstler.github.repository import Repository
from basstler.plan.manifest_tools import (
    BranchIndex,
    ManifestToolsCommand,
    ManifestToolsExitCode,
    ManifestToolsOption,
    PlanManifest,
    main,
)
from basstler.plan.exceptions import YamlBooleanCoercionError
from basstler.plan.model import (
    ItemNotTrackedError,
    ItemStatus,
    ItemSummaryKey,
    ManifestKey,
    PlanDocument,
)
from basstler.plan.validation import PlanValidator
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import (
    FixturePlanId,
    ForeignItemId,
    dataset_plan_repository,
    foreign_reference,
)
from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.plan_dataset import LandedItemsPlan

SCRIPT_NAME = Path(basstler.plan.manifest_tools.__file__).name
"""
This script's own filename, read from the module rather than spelled again here.
"""


def write_manifest(
    directory: Path, plan_id: str, name: str = PlanDocument.MANIFEST
) -> Path:
    """
    Write a minimal plan.yaml with just an ``id`` field.

    :param directory: Where to write the manifest.
    :param plan_id: The manifest's ``id`` field, written verbatim (unquoted) - callers
        wanting a quoted value should write the file themselves instead.
    :param name: The manifest's filename.
    :return: The written file's path.
    """
    manifest_path = directory / name
    manifest_path.write_text(f"id: {plan_id}\n", encoding="utf-8")
    return manifest_path


# %% PlanManifest.identifier


def test_reads_the_id_field(tmp_path):
    """
    Reads the id field.
    """
    manifest_path = write_manifest(tmp_path, "rdr-refactor")
    assert PlanManifest(path=manifest_path).identifier == "rdr-refactor"


def test_defaults_to_empty_string_when_id_is_missing(tmp_path):
    """
    Defaults to empty string when id is missing.
    """
    manifest_path = tmp_path / PlanDocument.MANIFEST
    manifest_path.write_text("title: No id here\n", encoding="utf-8")
    assert PlanManifest(path=manifest_path).identifier == ""


def test_raises_when_id_is_coerced_to_a_boolean(tmp_path):
    """
    Raises when id is coerced to a boolean.
    """
    manifest_path = write_manifest(tmp_path, "no")
    with pytest.raises(YamlBooleanCoercionError, match="'id'"):
        PlanManifest(path=manifest_path).identifier


# %% BranchIndex.render


def _write_plan(plans_directory: Path, plan_id: str, items_yaml: str) -> None:
    """
    Write the plan.yaml of *plan_id*, holding *items_yaml*, under *plans_directory*.
    """
    plan_directory = plans_directory / plan_id
    plan_directory.mkdir(parents=True)
    (plan_directory / PlanDocument.MANIFEST).write_text(
        f"id: {plan_id}\nitems:\n{items_yaml}", encoding="utf-8"
    )


def test_indexes_every_item_branch(tmp_path):
    """
    Indexes every item branch.
    """
    plans_directory = tmp_path / "plans"
    _write_plan(
        plans_directory,
        "plan-a",
        "  - branch: branch-1\n  - branch: branch-2\n",
    )
    content = BranchIndex(
        scratch_directory=tmp_path,
        plans_directory=Path("plans"),
        manifest_filename=PlanDocument.MANIFEST,
    ).render()
    assert content == "branch-1\tplan-a\nbranch-2\tplan-a\n"


def test_skips_items_with_no_branch(tmp_path):
    """
    Skips items with no branch.
    """
    plans_directory = tmp_path / "plans"
    _write_plan(plans_directory, "plan-a", "  - title: no branch here\n")
    assert (
        BranchIndex(
            scratch_directory=tmp_path,
            plans_directory=Path("plans"),
            manifest_filename=PlanDocument.MANIFEST,
        ).render()
        == ""
    )


def test_the_index_names_the_plan_of_each_of_its_branches(tmp_path):
    """
    The index names the plan of each of its branches.
    """
    _write_plan(tmp_path / "plans", "plan-a", "  - branch: branch-1\n")
    _write_plan(tmp_path / "plans", "plan-b", "  - branch: branch-10\n")
    index = BranchIndex(
        scratch_directory=tmp_path,
        plans_directory=Path("plans"),
        manifest_filename=PlanDocument.MANIFEST,
    ).render()

    assert BranchIndex.plan_identifiers_by_branch(text=index) == {
        "branch-1": "plan-a",
        "branch-10": "plan-b",
    }


def test_a_blank_line_of_the_index_names_no_branch():
    """
    The hooks' own lookup skips it too.
    """
    assert BranchIndex.plan_identifiers_by_branch(
        text="branch-1\tplan-a\n\nbranch-2\tplan-b\n"
    ) == {"branch-1": "plan-a", "branch-2": "plan-b"}


def test_a_branch_listed_twice_is_its_first_plan_s():
    """
    As in the hooks' own lookup.
    """
    assert BranchIndex.plan_identifiers_by_branch(
        text="branch-1\tplan-a\nbranch-1\tplan-b\n"
    ) == {"branch-1": "plan-a"}


@pytest.mark.parametrize("line", ["branch-2 plan-b", "branch-2\tplan-b\textra"])
def test_a_malformed_line_of_the_index_is_named(line: str):
    """
    The reader is told which file to correct, and which line of it.
    """
    with pytest.raises(MalformedBranchIndexError) as raised:
        BranchIndex.plan_identifiers_by_branch(text=f"branch-1\tplan-a\n{line}\n")

    assert raised.value == MalformedBranchIndexError(
        index_path=ProjectLocation.PLAN_BRANCH_INDEX, line=line
    )
    assert ProjectLocation.PLAN_BRANCH_INDEX.as_posix() in str(raised.value)


def test_empty_when_no_plans_exist(tmp_path):
    """
    Empty when no plans exist.
    """
    (tmp_path / "plans").mkdir()
    assert (
        BranchIndex(
            scratch_directory=tmp_path,
            plans_directory=Path("plans"),
            manifest_filename=PlanDocument.MANIFEST,
        ).render()
        == ""
    )


def test_first_plan_wins_on_a_duplicate_branch(tmp_path):
    """
    First plan wins on a duplicate branch.
    """
    plans_directory = tmp_path / "plans"
    _write_plan(plans_directory, "plan-a", "  - branch: shared\n")
    _write_plan(plans_directory, "plan-b", "  - branch: shared\n")
    content = BranchIndex(
        scratch_directory=tmp_path,
        plans_directory=Path("plans"),
        manifest_filename=PlanDocument.MANIFEST,
    ).render()
    # plans are scanned in sorted glob order, so plan-a wins over plan-b.
    assert content == "shared\tplan-a\n"


def test_warns_on_stderr_when_a_duplicate_branch_is_dropped(tmp_path, capsys):
    """
    Warns on stderr when a duplicate branch is dropped.
    """
    plans_directory = tmp_path / "plans"
    _write_plan(plans_directory, "plan-a", "  - branch: shared\n")
    _write_plan(plans_directory, "plan-b", "  - branch: shared\n")
    BranchIndex(
        scratch_directory=tmp_path,
        plans_directory=Path("plans"),
        manifest_filename=PlanDocument.MANIFEST,
    ).render()
    duplicate_manifest_path = plans_directory / "plan-b" / PlanDocument.MANIFEST
    assert capsys.readouterr().err == (
        f"plan/manifest_tools.py: duplicate branch 'shared' in "
        f"{duplicate_manifest_path} - keeping the first plan it was seen "
        "under, dropping this one.\n"
    )


def test_raises_when_plan_id_is_coerced_to_a_boolean(tmp_path):
    """
    Raises when plan id is coerced to a boolean.
    """
    plans_directory = tmp_path / "plans"
    _write_plan(plans_directory, "no", "  - branch: branch-1\n")
    with pytest.raises(YamlBooleanCoercionError, match="'id'"):
        BranchIndex(
            scratch_directory=tmp_path,
            plans_directory=Path("plans"),
            manifest_filename=PlanDocument.MANIFEST,
        ).render()


def test_raises_when_a_branch_is_coerced_to_a_boolean(tmp_path):
    """
    Raises when a branch is coerced to a boolean.
    """
    plans_directory = tmp_path / "plans"
    _write_plan(plans_directory, "plan-a", "  - branch: no\n")
    with pytest.raises(YamlBooleanCoercionError, match="'branch'"):
        BranchIndex(
            scratch_directory=tmp_path,
            plans_directory=Path("plans"),
            manifest_filename=PlanDocument.MANIFEST,
        ).render()


# %% main - subcommand dispatch


def test_main_dispatches_read_id(tmp_path, monkeypatch, capsys):
    """
    Main dispatches read id.
    """
    manifest_path = write_manifest(tmp_path, "rdr-refactor")
    monkeypatch.setattr(
        sys,
        "argv",
        [SCRIPT_NAME, ManifestToolsCommand.READ_ID, str(manifest_path)],
    )
    exit_code = main()
    assert exit_code == ManifestToolsExitCode.SUCCESS
    assert capsys.readouterr().out.strip() == "rdr-refactor"


# %% PlanManifest.validate - checking a manifest before it is saved


def test_validation_accepts_a_manifest_the_plan_site_builds():
    """
    A manifest the plan site builds passes the save's validation.
    """
    PlanManifest(path=DatasetLocation.PLAN.value).validate()


def test_validation_refuses_a_manifest_the_plan_site_rejects():
    """
    A manifest saved past the plan site's own validation is one no plan page can be
    built from, so the save refuses it.
    """
    with pytest.raises(PlanValidationError):
        PlanManifest(path=DatasetLocation.PLAN_WITH_UNKNOWN_STATUS.value).validate()


# %% PlanManifest.validate - a manifest that names another plan


def validate_against_plans(tmp_path: Path, dependency_text: str) -> None:
    """
    Validate a one-item manifest depending on *dependency_text* against the fixture
    plans directory.

    :param tmp_path: Where the manifest is written.
    :param dependency_text: The one entry of that item's ``depends_on``.
    :raises PlanValidationError: If the reference does not resolve.
    """
    manifest_path = tmp_path / PlanDocument.MANIFEST
    manifest_path.write_text(
        yaml.safe_dump(
            minimal_plan(items=[manifest_item("a", depends_on=[dependency_text])])
        ),
        encoding="utf-8",
    )
    PlanManifest(path=manifest_path).validate(
        plan_directory=PlanDirectory(directory=DatasetLocation.PLANS.value)
    )


def test_validation_accepts_a_reference_the_plans_directory_resolves(tmp_path):
    """
    A reference into a plan the plans directory holds resolves.
    """
    validate_against_plans(tmp_path, foreign_reference(ForeignItemId.READY))


def test_validation_refuses_a_reference_to_a_plan_the_directory_lacks(tmp_path):
    """
    A reference into a plan the plans directory lacks is refused.
    """
    with pytest.raises(PlanValidationError):
        validate_against_plans(
            tmp_path, foreign_reference(ForeignItemId.READY, FixturePlanId.ABSENT)
        )


# %% PlanManifest.checkout_repository - the repository whose checkout saves a plan


def test_a_plan_for_another_repository_is_refused():
    """
    A plan for another repository than the saving checkout's is refused.
    """
    another_repository = Repository(owner="another-owner", name="another-repository")
    with pytest.raises(PlanValidationError):
        PlanManifest(path=DatasetLocation.PLAN.value).validate(
            checkout_repository=PlanManifest.checkout_repository(
                origin_url=another_repository.url
            )
        )


def test_a_plan_saved_from_its_own_repository_is_accepted():
    """
    A clone URL names the same repository as the plan's ``owner/name``.
    """
    PlanManifest(path=DatasetLocation.PLAN.value).validate(
        checkout_repository=PlanManifest.checkout_repository(
            origin_url=dataset_plan_repository().clone_url
        )
    )


def test_an_origin_naming_no_repository_is_refused(tmp_path):
    """
    An ``origin`` with no ``owner/name``, such as a local path, leaves nothing to
    compare the plan's repository against, so the plan is not saved.
    """
    with pytest.raises(PlanValidationError):
        PlanManifest.checkout_repository(origin_url=str(tmp_path))


def test_no_origin_names_no_repository():
    """
    A manifest validated with no save in mind has no ``origin`` to compare against.
    """
    assert PlanManifest.checkout_repository(origin_url=None) is None


# %% item - one item's slice of a plan


def test_item_summary_holds_the_one_item_and_the_plan_header():
    """
    Item summary holds the one item and the plan header.
    """
    plan = LandedItemsPlan.read()
    item = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    summary = yaml.safe_load(plan.manifest.item_summary(item=item))
    assert summary == {
        ManifestKey.IDENTIFIER.key: plan.manifest.identifier,
        ManifestKey.TITLE.key: plan.manifest.content[ManifestKey.TITLE.key],
        ManifestKey.TRACKING_ISSUE.key: plan.manifest.content[
            ManifestKey.TRACKING_ISSUE.key
        ],
        ItemSummaryKey.ITEM.value: item.content,
    }


def test_an_item_the_plan_does_not_track_is_refused():
    """
    An item the plan does not track is refused.
    """
    with pytest.raises(ItemNotTrackedError):
        LandedItemsPlan.read().manifest.item_named(identifier="missing")


def test_a_branch_no_item_is_worked_on_is_refused():
    """
    A branch no item is worked on is refused.
    """
    with pytest.raises(ItemNotTrackedError):
        LandedItemsPlan.read().manifest.item_on_branch(branch="missing")


def test_main_dispatches_item_by_id(monkeypatch, capsys):
    """
    Main dispatches item by id.
    """
    plan = LandedItemsPlan.read()
    item = plan.item_with_status(status=ItemStatus.NOT_STARTED)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            SCRIPT_NAME,
            ManifestToolsCommand.ITEM,
            DatasetLocation.PLAN_WITH_LANDED_ITEMS.as_posix(),
            ManifestToolsOption.ITEM_IDENTIFIER,
            item.identifier,
        ],
    )
    assert main() == ManifestToolsExitCode.SUCCESS
    assert capsys.readouterr().out == plan.manifest.item_summary(item=item)


def test_main_dispatches_item_by_branch(monkeypatch, capsys):
    """
    Main dispatches item by branch.
    """
    plan = LandedItemsPlan.read()
    item = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            SCRIPT_NAME,
            ManifestToolsCommand.ITEM,
            DatasetLocation.PLAN_WITH_LANDED_ITEMS.as_posix(),
            ManifestToolsOption.BRANCH,
            item.content[ManifestKey.BRANCH.key],
        ],
    )
    assert main() == ManifestToolsExitCode.SUCCESS
    assert capsys.readouterr().out == plan.manifest.item_summary(item=item)


# %% usage errors


def run_item(monkeypatch, selection: list[str]) -> None:
    """
    Run the item subcommand on the landed-items fixture plan.

    :param monkeypatch: pytest's monkeypatch fixture.
    :param selection: The options naming the item.
    """
    monkeypatch.setattr(
        sys,
        "argv",
        [
            SCRIPT_NAME,
            ManifestToolsCommand.ITEM,
            DatasetLocation.PLAN_WITH_LANDED_ITEMS.as_posix(),
            *selection,
        ],
    )
    main()


def test_item_with_no_selection_is_a_usage_error(monkeypatch):
    """
    An item named neither by id nor by branch cannot be looked up.
    """
    with pytest.raises(SystemExit) as exited:
        run_item(monkeypatch, [])
    assert exited.value.code == ManifestToolsExitCode.USAGE


def test_item_selected_both_by_id_and_by_branch_is_a_usage_error(monkeypatch):
    """
    An item named both ways could be named as two different items.
    """
    item = LandedItemsPlan.read().item_with_status(status=ItemStatus.IN_PROGRESS)
    with pytest.raises(SystemExit) as exited:
        run_item(
            monkeypatch,
            [
                ManifestToolsOption.ITEM_IDENTIFIER,
                item.identifier,
                ManifestToolsOption.BRANCH,
                item.content[ManifestKey.BRANCH.key],
            ],
        )
    assert exited.value.code == ManifestToolsExitCode.USAGE


def test_an_unknown_subcommand_is_a_usage_error(monkeypatch):
    """
    A subcommand the tool does not answer ends it as a usage error.
    """
    monkeypatch.setattr(sys, "argv", [SCRIPT_NAME, "no-such-subcommand"])
    with pytest.raises(SystemExit) as exited:
        main()
    assert exited.value.code == ManifestToolsExitCode.USAGE


# %% PlanManifest.saved_item_identifiers - a save requires a difficulty on a new item


def validate_as_save(manifest_path: Path, plans_directory: Path) -> None:
    """
    :param manifest_path: The manifest about to be saved.
    :param plans_directory: The plans, holding the manifest's saved copy if it has one.
    :raises PlanValidationError: If the save would add an item without a difficulty.
    """
    manifest = PlanManifest(path=manifest_path)
    manifest.validate(
        plan_directory=PlanDirectory(directory=plans_directory),
        saved_item_identifiers=manifest.saved_item_identifiers(
            plans_directory=plans_directory
        ),
    )


def write_plan(path: Path, item_identifiers: list[str]) -> Path:
    """
    :param path: The manifest to write.
    :param item_identifiers: The items it holds, none with a difficulty.
    :return: *path*.
    """
    items = [manifest_item(item, difficulty=None) for item in item_identifiers]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(minimal_plan(items=items)), encoding="utf-8")
    return path


def test_a_save_refuses_a_new_item_without_a_difficulty(tmp_path):
    """
    An item the saved copy lacks needs a difficulty to be saved.
    """
    plan_identifier = minimal_plan()[ManifestKey.IDENTIFIER.key]
    plans = tmp_path / "plans"
    write_plan(plans / plan_identifier / PlanDocument.MANIFEST, ["old"])
    saving = write_plan(tmp_path / PlanDocument.MANIFEST, ["old", "new"])

    with pytest.raises(PlanValidationError):
        validate_as_save(saving, plans)


def test_a_save_accepts_items_the_saved_plan_already_holds(tmp_path):
    """
    An item the saved copy already holds is saved without a difficulty.
    """
    plan_identifier = minimal_plan()[ManifestKey.IDENTIFIER.key]
    plans = tmp_path / "plans"
    write_plan(plans / plan_identifier / PlanDocument.MANIFEST, ["old"])
    saving = write_plan(tmp_path / PlanDocument.MANIFEST, ["old"])

    validate_as_save(saving, plans)


def test_a_save_of_a_new_plan_refuses_items_without_a_difficulty(tmp_path):
    """
    Every item of a plan not saved before needs a difficulty.
    """
    saving = write_plan(tmp_path / PlanDocument.MANIFEST, ["new"])
    (tmp_path / "plans").mkdir()

    with pytest.raises(PlanValidationError):
        validate_as_save(saving, tmp_path / "plans")


# %% a save that puts a saved branch in quotes


def item_identified_by_branch(branch: Any, **overrides: Any) -> dict[str, Any]:
    """
    :param branch: The item's branch, as YAML reads it.
    :param overrides: Further keys, as :func:`manifest_item` takes them.
    :return: An item without an id and without a difficulty.
    """
    overrides = {"title": "Release", "difficulty": None} | overrides
    item = manifest_item("unnamed", branch=branch, **overrides)
    del item[ManifestKey.IDENTIFIER.key]
    return item


def problems_of_save(
    directory: Path,
    *,
    saved: list[dict[str, Any]],
    saving: list[dict[str, Any]],
    named_elsewhere: str | None = None,
) -> list[ValidationProblem]:
    """
    :param directory: An empty directory to write the plans in.
    :param saved: The items of the plan's saved copy.
    :param saving: The items of the plan being saved.
    :param named_elsewhere: The item of this plan another plan depends on, if any.
    :return: The problems the save is refused with.
    """
    plan = minimal_plan(items=saved)
    plans = {plan[ManifestKey.IDENTIFIER.key]: plan}
    if named_elsewhere is not None:
        reference = ItemReference(
            item_identifier=named_elsewhere,
            plan_id=plan[ManifestKey.IDENTIFIER.key],
        ).text
        dependent = manifest_item("dependent", depends_on=[reference])
        plans["other"] = minimal_plan(id="other", items=[dependent])
    for plan_identifier, content in plans.items():
        path = directory / "plans" / plan_identifier / PlanDocument.MANIFEST
        path.parent.mkdir(parents=True)
        TextFile(path=path).write(text=yaml.safe_dump(content))
    edited_path = directory / PlanDocument.MANIFEST
    TextFile(path=edited_path).write(text=yaml.safe_dump(minimal_plan(items=saving)))
    edited = PlanManifest(path=edited_path)
    return PlanValidator(
        manifest=edited.content,
        plan_directory=PlanDirectory(directory=directory / "plans"),
        saved_item_identifiers=edited.saved_item_identifiers(
            plans_directory=directory / "plans"
        ),
    ).problems


@pytest.mark.parametrize(
    ("read_as", "quoted"),
    [(12, "12"), (1.1, "1.10"), (False, "no"), (date(2026, 1, 1), "2026-01-01")],
)
def test_a_saved_branch_can_be_put_in_quotes(tmp_path, read_as: Any, quoted: str):
    """
    The corrected item is the saved one, so it needs no difficulty it never had.
    """
    saved = [item_identified_by_branch(read_as)]

    uncorrected = problems_of_save(tmp_path / "before", saved=saved, saving=saved)
    corrected = problems_of_save(
        tmp_path / "after", saved=saved, saving=[item_identified_by_branch(quoted)]
    )

    assert BranchNotText(item_identifier=read_as, branch=read_as) in uncorrected
    assert corrected == []


def test_a_saved_branch_another_plan_names_can_be_put_in_quotes(tmp_path):
    """
    The name the other plan holds still stands once the branch is text.
    """
    problems = problems_of_save(
        tmp_path,
        saved=[item_identified_by_branch(12)],
        saving=[item_identified_by_branch("12")],
        named_elsewhere="12",
    )

    assert problems == []


def test_a_saved_verdict_without_its_landed_experiment_can_be_put_in_quotes(tmp_path):
    """
    The corrected verdict is the saved one, which already named no experiment.
    """
    saved = [item_identified_by_branch(12, verdict=True)]

    problems = problems_of_save(
        tmp_path, saved=saved, saving=[item_identified_by_branch("12", verdict=True)]
    )

    assert problems == []


def test_removing_an_item_whose_branch_was_no_text_is_still_refused(tmp_path):
    """
    Another item in its place does not stand for the one another plan names.
    """
    [problem] = problems_of_save(
        tmp_path,
        saved=[item_identified_by_branch(12)],
        saving=[manifest_item("a")],
        named_elsewhere="12",
    )

    assert isinstance(problem, RemovedItemStillNamed)


def test_an_item_added_beside_a_corrected_branch_is_still_new(tmp_path):
    """
    Correcting one item's branch lets no other item in without a difficulty.
    """
    problems = problems_of_save(
        tmp_path,
        saved=[item_identified_by_branch(12)],
        saving=[
            item_identified_by_branch("12"),
            item_identified_by_branch("13", title="Another release"),
        ],
    )

    assert problems == [MissingDifficulty(item_identifier="13")]


@pytest.mark.parametrize(
    ("read_as", "quoted", "refused"),
    [(12, ["12", "13"], ["13"]), (1.1, ["1.10", "2"], ["1.10", "2"])],
)
def test_an_item_with_the_title_of_a_corrected_one_is_not_taken_for_it(
    tmp_path, read_as: Any, quoted: list[str], refused: list[str]
):
    """
    Of two items with one title, only the one whose branch is the saved text is known to
    be the saved one.
    """
    problems = problems_of_save(
        tmp_path,
        saved=[item_identified_by_branch(read_as)],
        saving=[item_identified_by_branch(branch) for branch in quoted],
    )

    assert problems == [MissingDifficulty(item_identifier=branch) for branch in refused]


def test_an_item_with_the_title_of_two_saved_ones_is_not_taken_for_either(tmp_path):
    """
    Nothing tells which of the two saved items it would be.
    """
    problems = problems_of_save(
        tmp_path,
        saved=[item_identified_by_branch(1.1), item_identified_by_branch("old")],
        saving=[item_identified_by_branch("new")],
    )

    assert problems == [MissingDifficulty(item_identifier="new")]


def test_two_saved_branches_with_one_title_can_be_put_in_quotes(tmp_path):
    """
    Each corrected item is the saved one its branch is the text of.
    """
    problems = problems_of_save(
        tmp_path,
        saved=[item_identified_by_branch(12), item_identified_by_branch(13)],
        saving=[item_identified_by_branch("12"), item_identified_by_branch("13")],
    )

    assert problems == []


@pytest.mark.parametrize(("read_as", "quoted"), [(5, "5"), (1.1, "1.10")])
def test_a_saved_id_can_be_put_in_quotes(tmp_path, read_as: Any, quoted: str):
    """
    The corrected item is the saved one, so it needs no difficulty it never had.
    """
    saved = manifest_item("a", id=read_as, difficulty=None)
    corrected = manifest_item("a", id=quoted, difficulty=None)

    problems = problems_of_save(tmp_path, saved=[saved], saving=[corrected])

    assert problems == []
