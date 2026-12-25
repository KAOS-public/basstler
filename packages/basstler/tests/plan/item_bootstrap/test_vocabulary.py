"""
Tests for the manifest vocabulary and exit statuses the item-bootstrap commands share.
"""

from __future__ import annotations

import os

import subprocess

import pytest
import yaml

from basstler.bash import Bash
from basstler.locations import PluginLocation, ProjectLocation
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan.item_bootstrap.exceptions import (
    BranchAlreadyPublishedError,
    IncompleteNewItemError,
    PlanNotWrittenError,
    PlanSaveRefusedError,
    PullRequestDetailsMissingError,
    PullRequestRefusedError,
    PullRequestUnconfirmedError,
    UnknownItemError,
    UnknownPlanError,
)
from basstler.plan.item_bootstrap.manifest_text import ManifestText
from basstler.plan.item_bootstrap.record import ItemRecordRequest
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.model import (
    ItemStatus,
    KeySpecification,
    ManifestKey,
    PlanDocument,
    Prose,
    ValueStyle,
)

from basstler_testing.constants.paths import DatasetLocation, RepositoryLocation
from basstler_testing.scratch_repository import ScratchRepository
from .bootstrap_scenario import (
    EXISTING_ITEM,
    NEW_ITEM,
    PLAN_IDENTIFIER,
    PLAN_MANIFEST,
    manifest_line,
)

# %% the vocabulary the manifest is written in


def test_a_rendered_field_line_matches_how_a_real_manifest_writes_it():
    """
    The renderer's indentation and spacing have to match a manifest written by hand,
    since every other test compares the two.
    """
    assert (
        manifest_line(ManifestKey.STATUS, ItemStatus.NOT_STARTED.value) in PLAN_MANIFEST
    )
    assert manifest_line(ManifestKey.TRACK, "a-track") in PLAN_MANIFEST


NARROWLY_INDENTED_MANIFEST = (
    DatasetLocation.DIRECTORY / "narrowly-indented-plan.yaml"
).read_text(encoding="utf-8")
"""
A manifest predating this module's own formatting convention: its items list has no
indent before the ``-`` and its fields sit two spaces in, not the four
``ItemLayout.FIELD_INDENT`` assumes.

``icra-mechanism/plan.yaml`` on the personal-notes branch is written exactly this way.
"""


def test_patching_a_field_matches_the_items_own_indentation_rather_than_a_fixed_one():
    """
    A fixed indentation nests a patched field under whichever key happens to precede it.

    instead of beside it, the moment a manifest's own indentation differs from the
    module's assumed one - which stops the result parsing as YAML at all.
    """
    patched = ManifestText.from_text(
        manifest_text=NARROWLY_INDENTED_MANIFEST
    ).set_item_fields(
        plan_identifier="narrow-plan",
        item_identifier="an-item",
        values_by_key={ManifestKey.STATUS: ItemStatus.IN_PROGRESS.value},
    )

    item = yaml.safe_load(patched)[ManifestKey.ITEMS.key][0]
    assert item[ManifestKey.STATUS.key] == ItemStatus.IN_PROGRESS.value
    assert item[ManifestKey.TITLE.key] == "An item indented two spaces, not four"


def test_a_new_item_matches_the_existing_items_indentation_rather_than_a_fixed_one():
    """
    A new item rendered at a fixed indentation lands inside the previous item instead of
    beside it whenever the manifest's own items sit flush with ``items:``, and the
    result stops parsing as YAML at all.
    """
    request = ItemRecordRequest(
        plan_identifier="narrow-plan",
        item_identifier=NEW_ITEM,
        status=ItemStatus.NOT_STARTED,
        title="A brand new item",
        track="a-track",
        difficulty=ItemDifficulty.ROUTINE,
    )
    manifest = ManifestText.from_text(manifest_text=NARROWLY_INDENTED_MANIFEST)

    extended = manifest.add_item(
        block=request.render_new_item(indentation=manifest.item_indentation())
    )

    items = yaml.safe_load(extended)[ManifestKey.ITEMS.key]
    assert [item[ManifestKey.IDENTIFIER.key] for item in items] == ["an-item", NEW_ITEM]
    assert items[1][ManifestKey.TRACK.key] == "a-track"


def test_a_key_quotes_its_own_value_when_its_style_says_to():
    """
    Quoting is the key's to decide, so no caller has to know that a title is prose and a
    track is a bare identifier.
    """
    assert ManifestKey.TITLE.render(value="A brand new item").endswith(
        ': "A brand new item"\n'
    )
    assert ManifestKey.TRACK.render(value="a-track").endswith(": a-track\n")
    assert ManifestKey.TITLE.style is ValueStyle.DOUBLE_QUOTED
    assert ManifestKey.TRACK.style is ValueStyle.PLAIN


def test_every_key_is_a_specification_in_its_own_right():
    """
    Mixing the specification into the enum is what lets a key carry its style without a
    lookup beside it, so the relationship is asserted rather than assumed.
    """
    assert issubclass(ManifestKey, KeySpecification)
    assert all(
        isinstance(manifest_key, KeySpecification) for manifest_key in ManifestKey
    )


def test_every_key_was_declared_as_specification_arguments():
    """
    A member declared as a built ``KeySpecification`` rather than as its argument tuple
    is accepted silently by the enum machinery and lands the whole instance in ``key``.

    This is what catches that.
    """
    assert all(isinstance(manifest_key.key, str) for manifest_key in ManifestKey)
    assert all(
        isinstance(manifest_key.style, ValueStyle) for manifest_key in ManifestKey
    )


def test_a_key_indexes_a_parsed_manifest_by_the_string_it_names():
    """
    A key reads parsed YAML through its own ``key``, which is the manifest's own
    spelling of it.
    """
    item = yaml.safe_load(PLAN_MANIFEST)[ManifestKey.ITEMS.key][0]
    assert item[ManifestKey.IDENTIFIER.key] == EXISTING_ITEM
    assert item[ManifestKey.STATUS.key] == ItemStatus.NOT_STARTED


def test_the_plans_directory_matches_the_shell_configuration_that_owns_it(
    bootstrap_repository: ScratchRepository,
):
    """
    ``ProjectLocation.PLANS`` mirrors ``PLANS_DIR`` in the shell configuration, and
    ``SiteProjectLocation.PLAN_HUB`` mirrors ``PLAN_HUB_PATH``; this is what stops the
    mirrors drifting, since each pair is edited in different files.
    """
    resolved = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f'source "{(RepositoryLocation.PLUGIN / PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT).as_posix()}" && '
            'printf "%s\\n%s\\n%s\\n" "${PLANS_DIR}" "$(plan_manifest_path "$1")" '
            '"${PLAN_HUB_PATH}"',
            "test",
            PLAN_IDENTIFIER,
        ),
        cwd=bootstrap_repository.project_root,
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    plans_directory, manifest_path, hub_path = resolved.stdout.strip().split("\n")
    assert plans_directory == (ProjectLocation.PLANS).as_posix()
    assert hub_path == (SiteProjectLocation.PLAN_HUB).as_posix()
    assert manifest_path == PlanDocument.MANIFEST.path_within_notes_branch(
        plan_identifier=PLAN_IDENTIFIER
    )


def test_the_branch_index_matches_the_shell_configuration_that_owns_it(
    bootstrap_repository: ScratchRepository,
):
    """
    ``ProjectLocation.PLAN_BRANCH_INDEX`` mirrors ``PLAN_BRANCH_INDEX_PATH``.
    """
    resolved = subprocess.run(
        Bash.locate(environment=os.environ).command(
            "-c",
            f'source "{(RepositoryLocation.PLUGIN / PluginLocation.PERSONAL_NOTES_CONFIGURATION_SCRIPT).as_posix()}" && '
            'printf "%s" "${PLAN_BRANCH_INDEX_PATH}"',
        ),
        cwd=bootstrap_repository.project_root,
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    assert resolved.stdout == (ProjectLocation.PLAN_BRANCH_INDEX).as_posix()


SCALAR_STYLED_KEYS = tuple(
    manifest_key for manifest_key in ManifestKey if not manifest_key.is_block_styled
)
"""
The keys whose value is written on the key's own line, derived from the styles rather
than listed a second time.
"""

VALUES_YAML_READS_BACK_DIFFERENTLY = (
    "opened on #76",
    'a value carrying a "quoted" phrase',
    r"a path like C:\temp",
    "a value ending in a colon:",
)
"""
Values a manifest can legitimately carry that YAML does not read back as written unless
the writer quotes and escapes them.
"""


@pytest.mark.parametrize("hostile_value", VALUES_YAML_READS_BACK_DIFFERENTLY)
@pytest.mark.parametrize("manifest_key", SCALAR_STYLED_KEYS)
def test_a_rendered_scalar_reads_back_as_the_value_it_was_given(
    manifest_key: ManifestKey, hostile_value: str
):
    """
    A rendered scalar reads back as the value it was given.
    """
    written = yaml.safe_load(manifest_key.render(value=hostile_value))

    assert written[manifest_key.key] == hostile_value


def test_a_word_wrapped_at_its_hyphen_is_written_whole():
    """
    A hyphen at the end of a hard-wrapped line is where the author broke a word they
    wrote whole.
    """
    written = Prose(text="the paragraphs have to be blank-\nline separated").folded(
        indent=""
    )

    assert written == "the paragraphs have to be blank-line separated\n"


def test_a_suspended_hyphen_typed_on_one_line_keeps_its_space():
    """
    A suspended hyphen typed on one line keeps its space.
    """
    written = Prose(text="all network- and credential-free tests").folded(indent="")

    assert written == "all network- and credential-free tests\n"


def test_a_paragraph_break_still_separates_paragraphs_after_a_hyphen():
    """
    A paragraph break still separates paragraphs after a hyphen.
    """
    assert Prose(text="ends in a-\n\nnew paragraph").paragraphs == [
        "ends in a-",
        "new paragraph",
    ]


def test_only_the_keys_whose_values_run_over_lines_are_block_styled():
    """
    Only the keys whose values run over lines are block styled.
    """
    assert ManifestKey.block_styled() == {
        ManifestKey.NOTES,
        ManifestKey.BLOCKERS,
        ManifestKey.DEPENDS_ON,
        ManifestKey.EXPERIMENT,
        ManifestKey.EXTERNAL_DEPENDENCIES,
        ManifestKey.FOCUS,
        ManifestKey.SOURCES,
        ManifestKey.STALE_JUDGEMENTS,
    }


# %% exit statuses


def test_every_exit_code_names_itself_from_its_own_member():
    """
    Every exit code names itself from its own member.
    """
    for exit_code in PlanItemBootstrapExitCode:
        assert exit_code.name_for_a_caller == exit_code.name.lower()


def test_each_refusal_carries_its_own_exit_code():
    """
    Each refusal carries its own exit code.
    """
    codes = {
        UnknownPlanError: PlanItemBootstrapExitCode.UNKNOWN_PLAN,
        UnknownItemError: PlanItemBootstrapExitCode.UNKNOWN_ITEM,
        IncompleteNewItemError: PlanItemBootstrapExitCode.INCOMPLETE_NEW_ITEM,
        BranchAlreadyPublishedError: (
            PlanItemBootstrapExitCode.BRANCH_ALREADY_PUBLISHED
        ),
        PullRequestDetailsMissingError: (
            PlanItemBootstrapExitCode.PULL_REQUEST_DETAILS_MISSING
        ),
        PullRequestRefusedError: PlanItemBootstrapExitCode.PULL_REQUEST_REFUSED,
        PullRequestUnconfirmedError: (
            PlanItemBootstrapExitCode.PULL_REQUEST_UNCONFIRMED
        ),
        PlanSaveRefusedError: PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED,
        PlanNotWrittenError: PlanItemBootstrapExitCode.PLAN_NOT_WRITTEN,
    }
    assert {error: error.exit_code for error in codes} == codes


def test_a_refusal_composes_its_message_from_its_own_fields():
    """
    A refusal composes its message from its own fields.
    """
    refusal = UnknownItemError(
        plan_identifier=PLAN_IDENTIFIER, item_identifier="no-such-item"
    )
    assert refusal.error_message() in str(refusal)
    assert refusal.suggest_correction() in str(refusal)
