"""
Tests for the item-bootstrap command line.
"""

from __future__ import annotations

import json
import subprocess

import pytest
import yaml

from basstler.plan.exceptions import UnknownDependency
from basstler.plan.item_bootstrap.commands import BootstrapCommand
from basstler.plan.item_bootstrap.report import LandedRemoval
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode, ReportKey
from basstler.plan.merge import PlanVersion
from basstler.plan.model_alias import ModelAlias
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.work_classification import WorkKind
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
)

from basstler_testing.manifest_builders import ITEM_SOURCE
from basstler_testing.plan.concurrent_edits import retitled
from basstler_testing.plan.concurrent_writer import (
    ConcurrentWriterVariable,
    prepare_concurrent_writer,
)
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.script_runner import PythonModuleRunner
from .bootstrap_scenario import (
    BOOTSTRAP_MODULE,
    CONFLICT_REASON,
    EXISTING_ITEM,
    NEW_BRANCH,
    NEW_ITEM,
    NO_PLANS_BRANCH,
    OWNER,
    PLAN_IDENTIFIER,
    SECOND_ITEM,
    an_entry_over_the_length_limit,
    publish_the_branch_index,
    published_items,
    published_plan,
    record_request,
    second_item_branch,
    the_length_violation_of,
    update_request,
)

# %% the command line


def run_bootstrap(
    repository: ScratchRepository, *arguments: str
) -> subprocess.CompletedProcess[str]:
    """
    Run the scratch layout's copy of this module with *arguments*.

    :param repository: A fixture-built scratch repository.
    :param arguments: CLI arguments to pass.
    :return: The finished subprocess.
    """
    return PythonModuleRunner(
        project_root=repository.project_root, module_name=BOOTSTRAP_MODULE
    ).run(*arguments)


def record_arguments(plan: str = PLAN_IDENTIFIER, *extra: str) -> list[str]:
    """
    The command line for recording the existing item.

    :param plan: The plan to record against.
    :param extra: Further arguments, appended as given.
    :return: The arguments.
    """
    return [
        "record",
        "--plan",
        plan,
        "--item",
        EXISTING_ITEM,
        "--status",
        ItemStatus.IN_PROGRESS.value,
        *extra,
    ]


def test_the_record_subcommand_reports_status_and_exit_code_first(
    bootstrap_repository: ScratchRepository,
):
    """
    The record subcommand reports status and exit code first.
    """
    result = run_bootstrap(bootstrap_repository, *record_arguments())

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert list(report)[:2] == [ReportKey.STATUS, ReportKey.EXIT_CODE]
    assert (
        report[ReportKey.STATUS] == PlanItemBootstrapExitCode.SUCCESS.name_for_a_caller
    )
    assert report[ReportKey.EXIT_CODE] == PlanItemBootstrapExitCode.SUCCESS


def test_the_record_subcommand_writes_the_difficulty_it_is_given(
    bootstrap_repository: ScratchRepository,
):
    """
    ``--difficulty`` reaches the item's manifest entry.
    """
    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(
            PLAN_IDENTIFIER, "--difficulty", ItemDifficulty.INTRICATE.value
        ),
    )

    assert result.returncode == 0, result.stderr
    assert (
        published_items(bootstrap_repository)[EXISTING_ITEM][ManifestKey.DIFFICULTY.key]
        == ItemDifficulty.INTRICATE
    )


def test_the_record_subcommand_writes_a_recommended_model_as_the_difficulty_it_stood_for(
    bootstrap_repository: ScratchRepository,
):
    """
    ``--recommended-model`` still works for a caller written before items had a
    difficulty.
    """
    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(
            PLAN_IDENTIFIER, "--recommended-model", ModelAlias.OPUS.value
        ),
    )

    assert result.returncode == 0, result.stderr
    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.DIFFICULTY.key
    ] == ItemDifficulty.from_recommended_model(recommended_model=ModelAlias.OPUS)


def test_the_record_subcommand_refuses_a_difficulty_together_with_a_recommended_model(
    bootstrap_repository: ScratchRepository,
):
    """
    The two flags set the same key, so giving both is a usage error.
    """
    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(
            PLAN_IDENTIFIER,
            "--difficulty",
            ItemDifficulty.ROUTINE.value,
            "--recommended-model",
            ModelAlias.SONNET.value,
        ),
    )

    assert result.returncode == PlanItemBootstrapExitCode.USAGE


def test_the_record_subcommand_refuses_a_difficulty_that_is_no_level(
    bootstrap_repository: ScratchRepository,
):
    """
    A difficulty outside the five levels is a usage error, not a value to write.
    """
    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(PLAN_IDENTIFIER, "--difficulty", "hard"),
    )

    assert result.returncode == PlanItemBootstrapExitCode.USAGE


def test_the_record_subcommand_writes_the_kind_it_is_given(
    bootstrap_repository: ScratchRepository,
):
    """
    The record subcommand writes the kind it is given.
    """
    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(PLAN_IDENTIFIER, "--kind", WorkKind.MAINTENANCE.value),
    )

    assert result.returncode == 0, result.stderr
    assert (
        published_items(bootstrap_repository)[EXISTING_ITEM][ManifestKey.KIND.key]
        == WorkKind.MAINTENANCE
    )


def test_the_record_subcommand_adds_an_item_depending_on_another(
    bootstrap_repository: ScratchRepository,
):
    """
    An item added to a plan with ``record`` names the item it builds on, so no second
    save is needed before the plan stops offering it as ready to start.
    """
    result = run_bootstrap(
        bootstrap_repository,
        "record",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        NEW_ITEM,
        "--title",
        "An item that builds on the second",
        "--track",
        "a-track",
        "--status",
        ItemStatus.NOT_STARTED.value,
        "--difficulty",
        ItemDifficulty.ROUTINE.value,
        "--kind",
        WorkKind.FEATURE.value,
        "--depends-on",
        SECOND_ITEM,
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    assert published_items(bootstrap_repository)[NEW_ITEM][
        ManifestKey.DEPENDS_ON.key
    ] == [SECOND_ITEM]


def test_the_record_subcommand_writes_every_dependency_it_is_given(
    bootstrap_repository: ScratchRepository,
):
    """
    Each further ``--depends-on`` adds a dependency instead of replacing the one before.
    """
    record_request(
        bootstrap_repository,
        item_identifier=NEW_ITEM,
        title="A brand new item",
        track="a-track",
        kind=WorkKind.FEATURE,
    ).record(project_root=bootstrap_repository.project_root)

    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(
            PLAN_IDENTIFIER, "--depends-on", SECOND_ITEM, "--depends-on", NEW_ITEM
        ),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    assert published_items(bootstrap_repository)[EXISTING_ITEM][
        ManifestKey.DEPENDS_ON.key
    ] == [SECOND_ITEM, NEW_ITEM]


def test_a_dependency_with_a_control_character_is_refused_as_unknown(
    bootstrap_repository: ScratchRepository,
):
    """
    An entry YAML cannot hold as written is refused by the plan save like any other id
    the plan does not track, and named in a form that shows the character.
    """
    entry = "a\x01b"

    result = run_bootstrap(
        bootstrap_repository, *record_arguments(PLAN_IDENTIFIER, "--depends-on", entry)
    )

    assert result.returncode == PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED
    assert (
        UnknownDependency(
            item_identifier=EXISTING_ITEM, dependency_identifier=entry
        ).error_message()
        in result.stderr
    )


def test_the_record_subcommand_writes_the_sources_a_file_lists(
    bootstrap_repository: ScratchRepository,
):
    """
    The record subcommand writes the sources a file lists.
    """
    sources = bootstrap_repository.write(
        relative_path="sources.yaml",
        content=yaml.safe_dump([ITEM_SOURCE.manifest_entry]),
    )

    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(PLAN_IDENTIFIER, "--sources", str(sources)),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == [ITEM_SOURCE]


def test_the_record_subcommand_refuses_a_kind_that_is_no_member(
    bootstrap_repository: ScratchRepository,
):
    """
    The record subcommand refuses a kind that is no member.
    """
    result = run_bootstrap(
        bootstrap_repository, *record_arguments(PLAN_IDENTIFIER, "--kind", "cleanup")
    )

    assert result.returncode == PlanItemBootstrapExitCode.USAGE


def test_the_record_subcommand_refuses_a_model_that_is_no_alias(
    bootstrap_repository: ScratchRepository,
):
    """
    The record subcommand refuses a model that is no alias.
    """
    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(PLAN_IDENTIFIER, "--recommended-model", "claude-opus-5"),
    )

    assert result.returncode == PlanItemBootstrapExitCode.USAGE


def test_the_command_line_names_the_status_it_failed_with(
    bootstrap_repository: ScratchRepository,
):
    """
    The command line names the status it failed with.
    """
    result = run_bootstrap(bootstrap_repository, *record_arguments(plan="no-such-plan"))

    assert result.returncode == PlanItemBootstrapExitCode.UNKNOWN_PLAN
    assert PlanItemBootstrapExitCode.UNKNOWN_PLAN.name_for_a_caller in result.stderr


def test_the_command_line_prints_why_the_plan_save_refused(
    bootstrap_repository: ScratchRepository,
):
    """
    The command line prints why the plan save refused.
    """
    entry = an_entry_over_the_length_limit()

    result = run_bootstrap(
        bootstrap_repository,
        *record_arguments(PLAN_IDENTIFIER, "--roadmap-entry", entry),
    )

    assert result.returncode == PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED
    assert str(the_length_violation_of(entry)) in result.stderr


def test_the_update_subcommand_writes_a_note_from_a_file(
    bootstrap_repository: ScratchRepository,
):
    """
    The update subcommand writes a note from a file.
    """
    note = bootstrap_repository.write(
        relative_path="note.md", content="What the run found.\n"
    )

    result = run_bootstrap(
        bootstrap_repository,
        "update",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        EXISTING_ITEM,
        "--status",
        ItemStatus.BLOCKED.value,
        "--notes",
        str(note),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    item = published_items(bootstrap_repository)[EXISTING_ITEM]
    assert item[ManifestKey.NOTES.key] == "What the run found.\n"
    assert item[ManifestKey.STATUS.key] == ItemStatus.BLOCKED


def test_the_update_subcommand_writes_the_sources_a_file_lists(
    bootstrap_repository: ScratchRepository,
):
    """
    The update subcommand writes the sources a file lists.
    """
    sources = bootstrap_repository.write(
        relative_path="sources.yaml",
        content=yaml.safe_dump([ITEM_SOURCE.manifest_entry]),
    )

    result = run_bootstrap(
        bootstrap_repository,
        "update",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        EXISTING_ITEM,
        "--sources",
        str(sources),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.sources == [ITEM_SOURCE]


@pytest.mark.parametrize("text", ["", "  \n", "\ufeff\r\n"])
def test_the_update_subcommand_leaves_no_blocker_once_nothing_blocks_the_item(
    bootstrap_repository: ScratchRepository, text: str
):
    """
    A session that settled the last blocker of an item says so with a blockers file that
    holds no text, whatever an editor left in it, and the item then carries none.
    """
    update_request(values_by_key={ManifestKey.BLOCKERS: [CONFLICT_REASON]}).update(
        project_root=bootstrap_repository.project_root
    )
    nothing_blocks = bootstrap_repository.write(
        relative_path="blockers.md", content=text
    )

    result = run_bootstrap(
        bootstrap_repository,
        "update",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        EXISTING_ITEM,
        "--status",
        ItemStatus.IN_PROGRESS.value,
        "--blockers",
        str(nothing_blocks),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert item.blockers == []


@pytest.mark.parametrize("blocker_texts", [["  \n"], [CONFLICT_REASON, "  \n"]])
def test_an_update_reports_how_many_blockers_it_wrote(
    bootstrap_repository: ScratchRepository, blocker_texts: list[str]
):
    """
    A file that holds only spaces takes blockers off, which the report shows as fewer
    blockers than files.
    """
    blocker_files = [
        bootstrap_repository.write(relative_path=f"blocker-{number}.md", content=text)
        for number, text in enumerate(blocker_texts)
    ]

    result = run_bootstrap(
        bootstrap_repository,
        "update",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        EXISTING_ITEM,
        *(
            argument
            for blocker_file in blocker_files
            for argument in ("--blockers", str(blocker_file))
        ),
    )

    item = PlanItem(content=published_items(bootstrap_repository)[EXISTING_ITEM])
    assert json.loads(result.stdout)[ReportKey.BLOCKER_COUNT] == len(item.blockers)


def test_replacing_a_note_and_extending_it_cannot_be_asked_for_at_once(
    bootstrap_repository: ScratchRepository,
):
    """
    Replacing a note and extending it cannot be asked for at once.
    """
    note = bootstrap_repository.write(relative_path="note.md", content="Replaces it.\n")
    addition = bootstrap_repository.write(
        relative_path="addition.md", content="Extends it.\n"
    )

    result = run_bootstrap(
        bootstrap_repository,
        "update",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        EXISTING_ITEM,
        "--notes",
        str(note),
        "--append-notes",
        str(addition),
    )

    assert result.returncode == PlanItemBootstrapExitCode.USAGE
    assert "--append-notes" in result.stderr


def test_the_check_subcommand_exits_stale_and_names_the_field(
    bootstrap_repository: ScratchRepository,
):
    """
    The check subcommand exits stale and names the field.
    """
    update_request(values_by_key={ManifestKey.BRANCH: NEW_BRANCH}).update(
        project_root=bootstrap_repository.project_root
    )

    result = run_bootstrap(
        bootstrap_repository,
        "check",
        "--plan",
        PLAN_IDENTIFIER,
        "--item",
        EXISTING_ITEM,
    )

    assert result.returncode == PlanItemBootstrapExitCode.MANIFEST_IS_STALE
    report = json.loads(result.stdout)
    assert list(report)[:2] == [ReportKey.STATUS, ReportKey.EXIT_CODE]
    assert [finding[ReportKey.FIELD] for finding in report[ReportKey.FINDINGS]] == [
        ManifestKey.BRANCH.key
    ]


def test_the_resolve_subcommand_names_the_plan_and_item_a_branch_carries(
    bootstrap_repository: ScratchRepository,
):
    """
    The resolve subcommand names the plan and item a branch carries.
    """
    publish_the_branch_index(bootstrap_repository)

    result = run_bootstrap(
        bootstrap_repository, "resolve", "--branch", second_item_branch()
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS
    report = json.loads(result.stdout)
    assert report[ReportKey.PLAN] == PLAN_IDENTIFIER
    assert report[ReportKey.TRACKED_ITEM][ReportKey.ITEM] == SECOND_ITEM


def test_the_block_subcommand_exits_on_a_branch_that_belongs_to_no_plan(
    bootstrap_repository: ScratchRepository,
):
    """
    The block subcommand exits on a branch that belongs to no plan.
    """
    publish_the_branch_index(bootstrap_repository)
    reason = bootstrap_repository.write(
        relative_path="reasons/conflict.md", content=CONFLICT_REASON
    )

    result = run_bootstrap(
        bootstrap_repository,
        "block",
        "--branch",
        NO_PLANS_BRANCH,
        "--owner",
        OWNER,
        "--reason",
        str(reason),
    )

    assert result.returncode == PlanItemBootstrapExitCode.BRANCH_TRACKS_NO_ITEM
    assert json.loads(result.stdout)[ReportKey.PLAN] is None


@pytest.mark.parametrize("command", ["record", "update"])
def test_finishing_the_last_item_prints_that_the_plan_was_removed(
    repository_with_one_item_left: ScratchRepository, command: str
):
    """
    A command that finishes the last item says that its plan is gone.
    """
    result = run_bootstrap(
        repository_with_one_item_left,
        command,
        *("--plan", PLAN_IDENTIFIER),
        *("--item", EXISTING_ITEM),
        *("--status", ItemStatus.DONE.value),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    assert json.loads(result.stdout)[ReportKey.REMOVED] == LandedRemoval.PLAN


def test_taking_the_last_blocker_off_a_finished_item_prints_only_its_removal(
    bootstrap_repository: ScratchRepository,
):
    """
    No blockers are counted on an item that the same save removed.
    """
    update_request(values_by_key={ManifestKey.BLOCKERS: [CONFLICT_REASON]}).update(
        project_root=bootstrap_repository.project_root
    )
    nothing_blocks = bootstrap_repository.write(relative_path="blockers.md", content="")

    result = run_bootstrap(
        bootstrap_repository,
        "update",
        *("--plan", PLAN_IDENTIFIER),
        *("--item", EXISTING_ITEM),
        *("--status", ItemStatus.DONE.value),
        *("--blockers", nothing_blocks.as_posix()),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    printed = json.loads(result.stdout)
    assert printed[ReportKey.REMOVED] == LandedRemoval.ITEM
    assert ReportKey.BLOCKER_COUNT not in printed
    assert EXISTING_ITEM not in published_items(bootstrap_repository)


def test_naming_what_a_finished_item_depended_on_prints_only_its_removal(
    bootstrap_repository: ScratchRepository,
):
    """
    No dependencies are reported on an item that the same save removed.
    """
    result = run_bootstrap(
        bootstrap_repository,
        "record",
        *("--plan", PLAN_IDENTIFIER),
        *("--item", EXISTING_ITEM),
        *("--status", ItemStatus.DONE.value),
        *("--depends-on", SECOND_ITEM),
    )

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    printed = json.loads(result.stdout)
    assert printed[ReportKey.REMOVED] == LandedRemoval.ITEM
    assert ManifestKey.DEPENDS_ON.key not in printed
    assert EXISTING_ITEM not in published_items(bootstrap_repository)


def test_finishing_the_last_item_of_a_plan_changed_meanwhile_is_a_refused_save(
    repository_with_one_item_left: ScratchRepository, monkeypatch: pytest.MonkeyPatch
):
    """
    A title saved while the command runs stays, and the command says what kept it from
    removing the plan.
    """
    read = published_plan(repository_with_one_item_left)
    latest = retitled(
        PlanVersion(
            manifest_text=read[PlanDocument.MANIFEST],
            roadmap_text=read[PlanDocument.ROADMAP],
        )
    )
    monkeypatch.setenv(
        ConcurrentWriterVariable.CHECKOUT,
        prepare_concurrent_writer(
            repository_with_one_item_left, writes=1, version=latest
        ),
    )

    result = run_bootstrap(
        repository_with_one_item_left,
        "update",
        *("--plan", PLAN_IDENTIFIER),
        *("--item", EXISTING_ITEM),
        *("--status", ItemStatus.DONE.value),
    )

    assert result.returncode == PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED
    assert repr(ManifestKey.TITLE.key) in result.stderr
    assert (
        published_plan(repository_with_one_item_left)[PlanDocument.MANIFEST]
        == latest.manifest_text
    )


def test_every_command_answers_to_a_word_of_its_own():
    """
    Every command answers to a word of its own.
    """
    commands = BootstrapCommand.every_command()

    assert {type(command) for command in commands} == set(
        BootstrapCommand.__subclasses__()
    )
    assert len({command.invoked_as for command in commands}) == len(commands)


def test_the_parser_takes_each_command_s_word(
    bootstrap_repository: ScratchRepository,
):
    """
    The parser is built from the commands themselves, so a word a command answers to is
    a word the command line accepts.
    """
    words = [command.invoked_as for command in BootstrapCommand.every_command()]

    refusals = {
        word: run_bootstrap(bootstrap_repository, word, "--help").returncode
        for word in words
    }

    assert refusals == {word: PlanItemBootstrapExitCode.SUCCESS for word in words}
