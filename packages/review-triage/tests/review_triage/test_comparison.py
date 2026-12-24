"""
Judging one file's change as mechanical or needing review.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

import pytest

from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import (
    ChangeKind,
    FileJudgment,
    FileNeedingReview,
    FileTriager,
    MechanicalChange,
    MechanicalFile,
    ProseComparison,
    PythonComparison,
)
from basstler.review_triage.renames import RenameMap

from .samples import FileSample

# %% file contents


@pytest.mark.parametrize(
    ("sample", "kinds"),
    [
        (FileSample.IMPORTS_REORDERED, {MechanicalChange.IMPORTS}),
        (FileSample.UNUSED_IMPORT_REMOVED, {MechanicalChange.IMPORTS}),
        (
            FileSample.IDENTIFIER_RENAMED,
            {MechanicalChange.IMPORTS, MechanicalChange.RENAME},
        ),
        (FileSample.DOCSTRING_REFLOWED, {MechanicalChange.FORMATTING}),
        (FileSample.CODE_REFORMATTED, {MechanicalChange.FORMATTING}),
        (FileSample.DOCUMENTATION_RENAMED, {MechanicalChange.RENAME}),
        (
            FileSample.DOCUMENTATION_REFLOWED,
            {MechanicalChange.RENAME, MechanicalChange.FORMATTING},
        ),
    ],
)
def test_a_mechanical_change_is_reported_with_its_kinds(
    sample: FileSample, kinds: set[MechanicalChange], old_name_renamed: RenameMap
):
    """
    Each sample whose change cannot alter what the file does or says is mechanical, with
    the kinds of change it consists of.
    """
    change = sample.change()
    assert FileTriager(renames=old_name_renamed).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset(kinds))


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.IMPORT_SOURCE_CHANGED,
        FileSample.STRING_LITERAL_RENAMED,
        FileSample.DOCSTRING_REWORDED,
        FileSample.BEHAVIOUR_CHANGED,
    ],
)
def test_a_change_of_meaning_needs_review(
    sample: FileSample, old_name_renamed: RenameMap
):
    """
    A changed import source, string literal, docstring wording or expression needs
    review, renames or not.
    """
    change = sample.change()
    assert FileTriager(renames=old_name_renamed).triage(
        change=change
    ) == FileNeedingReview(change=change)


def test_a_rename_the_pull_request_does_not_make_needs_review():
    """
    Renamed identifiers are mechanical only when the pull request makes the rename
    throughout.
    """
    change = FileSample.IDENTIFIER_RENAMED.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


# %% the order of imports binding one name


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.STAR_IMPORTS_SWAPPED,
        FileSample.SAME_NAME_IMPORTS_SWAPPED,
        FileSample.STAR_AND_NAMED_IMPORT_SWAPPED,
        FileSample.STAR_IMPORT_ADDED_AFTER_NAMED,
        FileSample.STAR_IMPORT_REPLACED_BY_NAMED,
        FileSample.CONDITIONAL_IMPORT_MOVED,
        FileSample.SUBMODULE_IMPORT_ALIASED,
        FileSample.REPEATED_IMPORT_ADDED_ABOVE_CALL,
        FileSample.REPEATED_IMPORT_ADDED_ABOVE_USE,
        FileSample.REPEATED_IMPORT_MOVED_ABOVE_USE,
    ],
)
def test_an_import_change_that_may_rebind_a_name_needs_review(sample: FileSample):
    """
    A change of imports needs review when another import than before may be the last to
    bind a name.
    """
    change = sample.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


@pytest.mark.parametrize(
    "sample",
    [FileSample.SUBMODULE_IMPORTS_REORDERED, FileSample.STAR_IMPORT_KEPT],
)
def test_reordered_imports_binding_each_name_as_before_are_mechanical(
    sample: FileSample,
):
    """
    Imports of one package's modules bind the same package in any order, and imports on
    the same side of a star import as before keep their names.
    """
    change = sample.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.IMPORTS})
    )


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.IMPORT_MOVED_PAST_ASSIGNMENT,
        FileSample.IMPORT_MOVED_BETWEEN_ASSIGNMENTS,
        FileSample.IMPORT_MOVED_BETWEEN_LOCAL_NAMES,
        FileSample.STAR_IMPORT_MOVED_PAST_DEFINITION,
    ],
)
def test_an_import_moved_past_code_binding_its_name_needs_review(sample: FileSample):
    """
    An import moved past an assignment or a definition of a name it may bind needs
    review.
    """
    change = sample.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.IMPORT_HIDING_DEFINITION_ADDED,
        FileSample.IMPORT_REPLACING_ASSIGNMENT_REMOVED,
        FileSample.STAR_IMPORT_ADDED_AFTER_DEFINITION,
    ],
)
def test_an_import_one_version_has_of_a_name_the_code_binds_needs_review(
    sample: FileSample,
):
    """
    An import added or removed needs review when the file's other code binds its name,
    although nothing in the file reads it.
    """
    change = sample.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


def test_an_import_moved_past_code_binding_other_names_is_mechanical():
    """
    An import moved past code that binds none of its names changes the layout only.
    """
    change = FileSample.IMPORT_MOVED_PAST_UNRELATED_CODE.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.FORMATTING})
    )


# %% imports and the code that reads their names


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.USED_IMPORT_REMOVED,
        FileSample.EXPORTED_IMPORT_REMOVED,
        FileSample.REEXPORT_REMOVED,
        FileSample.IMPORT_HIDING_BUILTIN_ADDED,
        FileSample.IMPORT_MOVED_BELOW_USE,
        FileSample.IMPORT_MOVED_BELOW_CALL,
        FileSample.IMPORT_MOVED_INTO_CONDITION,
    ],
)
def test_an_import_change_the_code_reading_its_name_sees_needs_review(
    sample: FileSample,
):
    """
    A change of imports needs review when a place in the file that reads a name finds
    other imports of it than before.
    """
    change = sample.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.GUARDED_IMPORT_REMOVED,
        FileSample.SUPPRESSED_IMPORT_MOVED_OUT,
        FileSample.UNREAD_IMPORT_MOVED_OUT_OF_CONDITION,
        FileSample.UNREAD_IMPORT_MOVED_OUT_OF_HANDLER,
        FileSample.UNREAD_IMPORT_MOVED_OUT_OF_ELSE,
        FileSample.UNREAD_IMPORT_MOVED_OUT_OF_FINALLY_TRY,
        FileSample.IMPORT_OF_ASSIGNED_NAME_MOVED_OUT_OF_CONDITION,
        FileSample.IMPORT_MOVED_ABOVE_DOCSTRING,
        FileSample.IMPORT_MOVED_ABOVE_CLASS_DOCSTRING,
        FileSample.IMPORT_MOVED_ABOVE_FUTURE,
    ],
)
def test_a_changed_import_whose_place_matters_needs_review(sample: FileSample):
    """
    An import needs review, whatever name it binds, when it leaves the block of
    statements it stood in or stands above what has to come first.
    """
    change = sample.change()
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


# %% whole files


def test_an_unchanged_moved_file_is_mechanical():
    """
    A file moved without changing its content is a move.
    """
    change = replace(
        FileSample.BEHAVIOUR_CHANGED.change(),
        head_text=FileSample.BEHAVIOUR_CHANGED.change().base_text,
        previous_path=PurePosixPath("old/sample.py"),
    )
    assert FileTriager(renames=RenameMap()).triage(change=change) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.MOVE})
    )


@pytest.mark.parametrize(
    "change",
    [
        replace(FileSample.BEHAVIOUR_CHANGED.change(), base_text=None),
        replace(FileSample.BEHAVIOUR_CHANGED.change(), head_text=None),
        FileVersions(path=PurePosixPath("logo.png"), is_binary=True),
        replace(
            FileSample.DOCUMENTATION_RENAMED.change(), path=PurePosixPath("sample.yaml")
        ),
    ],
    ids=["added", "deleted", "binary", "unjudged type"],
)
def test_a_file_no_judgment_proves_mechanical_needs_review(change: FileVersions):
    """
    An added, deleted or binary file, or a changed file of a type nothing judges, needs
    review.
    """
    assert FileTriager(renames=RenameMap()).triage(change=change) == FileNeedingReview(
        change=change
    )


# %% extending the triage


class GeneratedChange(ChangeKind):
    """
    The kind of change an extension declares.
    """

    GENERATED = "generated"


class GeneratedFileJudgment(FileJudgment):
    """
    Judges every file under a generated directory mechanical.
    """

    def applies_to(self, *, change: FileVersions) -> bool:
        return change.path.parts[0] == "generated"

    def changes(
        self, *, change: FileVersions, renames: RenameMap
    ) -> frozenset[ChangeKind] | None:
        return frozenset({GeneratedChange.GENERATED})


def test_an_extension_judgment_decides_the_files_it_applies_to():
    """
    A judgment placed first decides its files, with change kinds its extension declares.
    """
    change = replace(
        FileSample.BEHAVIOUR_CHANGED.change(), path=PurePosixPath("generated/sample.py")
    )
    triager = FileTriager(
        renames=RenameMap(),
        judgments=(GeneratedFileJudgment(), PythonComparison(), ProseComparison()),
    )
    assert triager.triage(change=change) == MechanicalFile(
        change=change, kinds=frozenset({GeneratedChange.GENERATED})
    )
