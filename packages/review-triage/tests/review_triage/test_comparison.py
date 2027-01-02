"""
Judging one file's change as mechanical or needing review.
"""

from __future__ import annotations

from dataclasses import replace
from enum import Enum
from pathlib import PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commit_range import FileVersions
from krrood.patterns.specificity_ranking import concrete_subclasses, mro_depth

from basstler.class_property import classproperty
from basstler.old_and_new import OldAndNew
from basstler.review_triage.comparison import (
    ChangeKind,
    ChangeKindDetector,
    ChangeKinds,
    ChangedPart,
    FileJudgment,
    FileNeedingReview,
    ImportMismatch,
    JudgmentContext,
    MechanicalChange,
    MechanicalFile,
    UnprovenChange,
    UnprovenImport,
)
from basstler.review_triage.triage import FileTriager
from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum
from basstler.review_triage.renames import Rename, RenameMap
from basstler.review_triage.rules import TriageRule
from basstler.text_file import TextFile

from .samples import FileSample, ReviewTriageDataset

# %% file contents


@pytest.mark.parametrize(
    ("sample", "kinds"),
    [
        (FileSample.IMPORTS_REORDERED, {MechanicalChange.IMPORTS}),
        (FileSample.IMPORT_ADDED_UNUSED, {MechanicalChange.IMPORTS}),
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
    assert FileTriager(context=JudgmentContext(renames=old_name_renamed)).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset(kinds))


def test_a_future_import_added_is_mechanical():
    """
    A ``__future__`` import the head version has and the base version lacks is a change
    of imports.
    """
    with_import = FileSample.IMPORT_ADDED_UNUSED.change().texts.base
    without_import = with_import.split("\n", 2)[2]
    change = replace(
        FileSample.IMPORT_ADDED_UNUSED.change(),
        texts=BaseAndHead(base=without_import, head=with_import),
    )

    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset({MechanicalChange.IMPORTS}))


@pytest.mark.parametrize(
    "sample",
    [
        FileSample.IMPORT_SOURCE_CHANGED,
        FileSample.IMPORT_ADDED_UNDER_STAR_IMPORT,
        FileSample.IMPORT_ADDED_FROM_OTHER_MODULE,
        FileSample.STRING_LITERAL_RENAMED,
        FileSample.DOCSTRING_REWORDED,
        FileSample.BEHAVIOUR_CHANGED,
    ],
)
def test_a_change_of_meaning_needs_review(
    sample: FileSample, old_name_renamed: RenameMap
):
    """
    A changed import source, an import of a name a star import supplied, or a changed
    string literal, docstring wording or expression needs review, renames or not.
    """
    change = sample.change()
    assert FileTriager(context=JudgmentContext(renames=old_name_renamed)).triage(
        change=change
    ) == FileNeedingReview(change=change)


@pytest.mark.parametrize(
    ("sample", "code", "bound_name", "mismatch"),
    [
        (
            FileSample.IMPORT_SOURCE_CHANGED,
            "from pickle import loads",
            "loads",
            ImportMismatch.SOURCE_CHANGED,
        ),
        (
            FileSample.IMPORT_ADDED_UNDER_STAR_IMPORT,
            "from os.path import join",
            "join",
            ImportMismatch.SOURCE_CHANGED,
        ),
        (
            FileSample.IMPORT_HIDING_DEFINITION_ADDED,
            "from json import load",
            "load",
            ImportMismatch.ONLY_HEAD,
        ),
        (
            FileSample.USED_IMPORT_REMOVED,
            "print(os.sep)",
            "os",
            ImportMismatch.ONLY_BASE,
        ),
        (
            FileSample.IMPORT_MOVED_BELOW_USE,
            "import os",
            "os",
            ImportMismatch.MOVED,
        ),
    ],
)
def test_an_import_not_proven_to_bind_as_before_is_the_reason_for_review(
    sample: FileSample, code: str, bound_name: str, mismatch: ImportMismatch
):
    """
    A file importing a name differently names it and how, on the line of the head
    version showing *code*: its import, or the first line when none is left.
    """
    verdict = FileTriager(context=JudgmentContext()).triage(change=sample.change())
    assert verdict.reasons == (
        UnprovenImport(
            line=sample.head_line(code), bound_name=bound_name, mismatch=mismatch
        ),
    )


@pytest.mark.parametrize(
    ("sample", "code", "changed_part"),
    [
        (FileSample.DOCSTRING_REWORDED, '"""', ChangedPart.DOCSTRING),
        (FileSample.COMMENT_REWORDED, "# Both sides are in feet.", ChangedPart.COMMENT),
        (FileSample.BEHAVIOUR_CHANGED, "return width + height", ChangedPart.CODE),
        (FileSample.STATEMENT_APPENDED, "print(total)", ChangedPart.CODE),
        (FileSample.DOCSTRING_ADDED_OVER_CODE, '"""', ChangedPart.CODE),
        (
            FileSample.DOCSTRING_EXAMPLE_CHANGED,
            "assert area(2.0, 4.0) == 8.0",
            ChangedPart.CODE,
        ),
        (
            FileSample.DOCSTRING_EXAMPLE_IMPORT_CHANGED,
            "from solids import Cube",
            ChangedPart.CODE,
        ),
        (FileSample.CONFLICT_MARKERS, 'name = "earth"', ChangedPart.TEXT),
    ],
)
def test_the_first_part_not_proven_mechanical_is_the_reason_for_review(
    sample: FileSample, code: str, changed_part: ChangedPart
):
    """
    A file needing review names the docstring, comment, code or text no judgment could
    prove mechanical, on the line of the head version showing *code*.
    """
    verdict = FileTriager(context=JudgmentContext()).triage(change=sample.change())
    assert verdict.reasons == (
        UnprovenChange(line=sample.head_line(code), changed_part=changed_part),
    )


@pytest.mark.parametrize(
    ("change", "changed_part"),
    [
        (
            replace(
                FileSample.BEHAVIOUR_CHANGED.change(),
                texts=replace(FileSample.BEHAVIOUR_CHANGED.change().texts, base=None),
            ),
            ChangedPart.ADDED_FILE,
        ),
        (
            replace(
                FileSample.BEHAVIOUR_CHANGED.change(),
                texts=replace(FileSample.BEHAVIOUR_CHANGED.change().texts, head=None),
            ),
            ChangedPart.DELETED_FILE,
        ),
        (
            FileVersions(
                paths=OldAndNew.from_unchanged(side=PurePosixPath("logo.png")),
                is_binary=True,
            ),
            ChangedPart.BINARY_FILE,
        ),
    ],
    ids=["added", "deleted", "binary"],
)
def test_a_whole_file_no_judgment_reads_is_the_reason_for_review(
    change: FileVersions, changed_part: ChangedPart
):
    """
    An added, deleted or binary file needs review for being one, on its first line.
    """
    verdict = FileTriager(context=JudgmentContext()).triage(change=change)
    assert verdict.reasons == (UnprovenChange(line=1, changed_part=changed_part),)


def test_a_rename_the_pull_request_does_not_make_needs_review():
    """
    Renamed identifiers are mechanical only when the pull request makes the rename
    throughout.
    """
    change = FileSample.IDENTIFIER_RENAMED.change()
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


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
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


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
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset({MechanicalChange.IMPORTS}))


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
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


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
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


def test_an_import_moved_past_code_binding_other_names_is_mechanical():
    """
    An import moved past code that binds none of its names changes the layout only.
    """
    change = FileSample.IMPORT_MOVED_PAST_UNRELATED_CODE.change()
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset({MechanicalChange.FORMATTING}))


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
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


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
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


# %% whole files


def test_an_unchanged_moved_file_is_mechanical():
    """
    A file moved without changing its content is a move.
    """
    change = replace(
        FileSample.BEHAVIOUR_CHANGED.change(),
        texts=replace(
            FileSample.BEHAVIOUR_CHANGED.change().texts,
            head=FileSample.BEHAVIOUR_CHANGED.change().texts.base,
        ),
        paths=OldAndNew(
            old=PurePosixPath("old/sample.py"), new=PurePosixPath("sample.py")
        ),
    )
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset({MechanicalChange.MOVE}))


@pytest.mark.parametrize(
    "change",
    [
        replace(
            FileSample.BEHAVIOUR_CHANGED.change(),
            texts=replace(FileSample.BEHAVIOUR_CHANGED.change().texts, base=None),
        ),
        replace(
            FileSample.BEHAVIOUR_CHANGED.change(),
            texts=replace(FileSample.BEHAVIOUR_CHANGED.change().texts, head=None),
        ),
        FileVersions(
            paths=OldAndNew.from_unchanged(side=PurePosixPath("logo.png")),
            is_binary=True,
        ),
        replace(
            FileSample.DOCUMENTATION_RENAMED.change(),
            paths=OldAndNew.from_unchanged(side=PurePosixPath("sample.yaml")),
        ),
    ],
    ids=["added", "deleted", "binary", "unjudged type"],
)
def test_a_file_no_judgment_proves_mechanical_needs_review(change: FileVersions):
    """
    An added, deleted or binary file, or a changed file of a type nothing judges, needs
    review.
    """
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


# %% relative imports


def test_a_relative_import_following_its_file_s_move_is_mechanical():
    """
    A moved file whose relative import is respelled to reach the same module changes
    only its imports.
    """
    change = replace(
        FileSample.RELATIVE_IMPORT_MOVED.change(),
        paths=OldAndNew(
            old=PurePosixPath("tests/maintenance/test_branch.py"),
            new=PurePosixPath("tests/git/test_branch.py"),
        ),
    )
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(
        change=change,
        kinds=frozenset({MechanicalChange.IMPORTS, MechanicalChange.MOVE}),
    )


def test_a_relative_import_reaching_another_module_needs_review():
    """
    The same respelling in a file that did not move reaches another module.
    """
    change = replace(
        FileSample.RELATIVE_IMPORT_MOVED.change(),
        paths=OldAndNew.from_unchanged(side=PurePosixPath("tests/git/test_branch.py")),
    )
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


# %% added package initializers


@pytest.mark.parametrize("text", ["", "\n"])
def test_an_added_empty_package_initializer_is_mechanical(text: str):
    """
    An added empty package initializer is mechanical.
    """
    change = FileVersions(
        paths=OldAndNew.from_unchanged(side=PurePosixPath("package/__init__.py")),
        texts=BaseAndHead(base=None, head=text),
    )
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.EMPTY_PACKAGE})
    )


@pytest.mark.parametrize(
    "change",
    [
        FileVersions(
            paths=OldAndNew.from_unchanged(side=PurePosixPath("package/__init__.py")),
            texts=BaseAndHead(base=None, head="VALUE = 1\n"),
        ),
        FileVersions(
            paths=OldAndNew.from_unchanged(side=PurePosixPath("package/empty.py")),
            texts=BaseAndHead(base=None, head=""),
        ),
    ],
    ids=["with code", "another module"],
)
def test_another_added_file_needs_review(change: FileVersions):
    """
    Another added file needs review.
    """
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


# %% other text files


class FollowedRenameMap(RenameMap, DataclassInstanceEnum):
    """
    The renames the samples of other text files follow.
    """

    MODULE_MOVED = RenameMap(
        renames=(
            Rename(
                identifiers=OldAndNew(
                    old="package.repository", new="package.storage.repository"
                ),
                found_by="test",
            ),
        )
    )
    """
    The rename the template sample follows.
    """

    DEFINITION_MOVED = RenameMap(
        renames=(
            Rename(
                identifiers=OldAndNew(
                    old="package.repository.Repository",
                    new="package.storage.repository.Repository",
                ),
                found_by="test",
            ),
        )
    )
    """
    The rename of a definition to the same name in another module.
    """


def test_a_text_file_of_another_type_that_only_follows_a_rename_is_mechanical():
    """
    A template whose only change is a module rename is mechanical.
    """
    change = FileSample.TEMPLATE_RENAMED.change()
    assert FileTriager(
        context=JudgmentContext(renames=FollowedRenameMap.MODULE_MOVED)
    ).triage(change=change) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.RENAME})
    )


def test_a_documented_import_of_a_moved_definition_is_mechanical():
    """
    An import line in documentation that only follows the module a definition moved
    to is mechanical, like the import of a Python file.
    """
    change = FileSample.DOCUMENTATION_IMPORT_MOVED.change()
    assert FileTriager(
        context=JudgmentContext(renames=FollowedRenameMap.DEFINITION_MOVED)
    ).triage(change=change) == MechanicalFile(
        change=change,
        kinds=frozenset({MechanicalChange.RENAME, MechanicalChange.IMPORTS}),
    )


def test_a_text_file_of_another_type_whose_whitespace_changes_needs_review():
    """
    Whitespace can carry meaning in a file of unknown type, so a renamed line that is
    also reindented needs review.
    """
    change = replace(
        FileSample.TEMPLATE_RENAMED.change(),
        texts=replace(
            FileSample.TEMPLATE_RENAMED.change().texts,
            head=TextFile(path=ReviewTriageDataset.TEMPLATE_REINDENTED).read(),
        ),
    )
    assert FileTriager(
        context=JudgmentContext(renames=FollowedRenameMap.MODULE_MOVED)
    ).triage(change=change) == FileNeedingReview(change=change)


# %% rules


def test_a_reworded_module_documentation_is_mechanical_by_default():
    """
    A file whose only change is its module's documentation is mechanical unless the
    module documentation rule is turned off.
    """
    change = FileSample.MODULE_DOCUMENTATION_REWORDED.change()
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.MODULE_DOCUMENTATION})
    )


def test_a_reworded_module_documentation_needs_review_once_its_rule_is_off():
    """
    With no rule on, reworded module documentation needs review.
    """
    change = FileSample.MODULE_DOCUMENTATION_REWORDED.change()
    assert FileTriager(context=JudgmentContext(rules=frozenset())).triage(
        change=change
    ) == FileNeedingReview(change=change)


@pytest.mark.parametrize(
    "sample",
    [FileSample.MODULE_DOCUMENTATION_AND_CODE_CHANGED, FileSample.DOCSTRING_REWORDED],
    ids=["code changes too", "documentation of a function"],
)
def test_the_module_documentation_rule_skips_nothing_else(sample: FileSample):
    """
    Changed code, and the documentation of anything but the module, need review under
    the module documentation rule too.
    """
    change = sample.change()
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == FileNeedingReview(change=change)


# %% docstrings added or removed


@pytest.mark.parametrize(
    ("path", "is_test"),
    [
        ("tests/shapes.py", True),
        ("robot/test/shapes.py", True),
        ("robot/test_shapes.py", True),
        ("robot/shapes_test.py", True),
        ("robot/conftest.py", True),
        ("robot/shapes.py", False),
        ("robot/testing/shapes.py", False),
        ("robot/contest_shapes.py", False),
    ],
)
def test_docstrings_added_or_removed_are_mechanical_by_default_only_in_tests(
    path: str, is_test: bool
):
    """
    Docstrings that a function, class or field gains or loses are mechanical by default
    in a test file alone.
    """
    change = replace(
        FileSample.DOCSTRINGS_ADDED_AND_REMOVED.change(),
        paths=OldAndNew.from_unchanged(side=PurePosixPath(path)),
    )
    expected = (
        MechanicalFile(
            change=change,
            kinds=frozenset({MechanicalChange.DOCSTRINGS_ADDED_OR_REMOVED}),
        )
        if is_test
        else FileNeedingReview(change=change)
    )
    assert FileTriager(context=JudgmentContext()).triage(change=change) == expected


def test_docstrings_added_or_removed_are_mechanical_once_their_rule_is_on():
    """
    Under the rule for every file, docstrings gained or lost outside the tests are
    mechanical too.
    """
    change = FileSample.DOCSTRINGS_ADDED_AND_REMOVED.change()
    context = JudgmentContext(rules=frozenset({TriageRule.DOCSTRINGS_ADDED_OR_REMOVED}))
    assert FileTriager(context=context).triage(change=change) == MechanicalFile(
        change=change, kinds=frozenset({MechanicalChange.DOCSTRINGS_ADDED_OR_REMOVED})
    )


def test_docstrings_added_or_removed_in_a_test_need_review_once_its_rule_is_off():
    """
    With the rule for test files turned off, a test's docstrings gained or lost need
    review.
    """
    change = replace(
        FileSample.DOCSTRINGS_ADDED_AND_REMOVED.change(),
        paths=OldAndNew.from_unchanged(side=PurePosixPath("tests/test_shapes.py")),
    )
    context = JudgmentContext(
        rules=TriageRule.on_by_default - {TriageRule.TEST_DOCSTRINGS_ADDED_OR_REMOVED}
    )
    assert FileTriager(context=context).triage(change=change) == FileNeedingReview(
        change=change
    )


@pytest.mark.parametrize(
    ("sample", "code", "changed_part"),
    [
        (
            FileSample.DOCSTRING_ADDED_AND_CODE_CHANGED,
            "return self.width * self.height * 2",
            ChangedPart.CODE,
        ),
        (FileSample.DOCSTRING_REWORDED, '"""', ChangedPart.DOCSTRING),
    ],
    ids=["code changes too", "a docstring reworded"],
)
def test_the_docstrings_added_or_removed_rule_skips_nothing_else(
    sample: FileSample, code: str, changed_part: ChangedPart
):
    """
    Changed code, and a docstring both versions have but word differently, need review
    under the rule too, on the line of the head version showing *code*.
    """
    context = JudgmentContext(rules=frozenset({TriageRule.DOCSTRINGS_ADDED_OR_REMOVED}))
    verdict = FileTriager(context=context).triage(change=sample.change())
    assert verdict.reasons == (
        UnprovenChange(line=sample.head_line(code), changed_part=changed_part),
    )


# %% extending the triage


class GeneratedChange(ChangeKind, Enum):
    """
    The kind of change an extension declares.
    """

    GENERATED = "generated"


class GeneratedFileJudgment(FileJudgment):
    """
    Judges every file under a generated directory mechanical, whatever its type.
    """

    @classproperty
    def kinds(cls) -> ChangeKinds:
        return frozenset({GeneratedChange.GENERATED})

    @classproperty
    def specificity(cls) -> int:
        """
        Above every other judgment's, so a generated file is decided here.
        """
        return 1 + max(
            mro_depth(judgment)
            for judgment in FileJudgment.alternatives()
            if judgment is not cls
        )

    @classmethod
    def applies(cls, *, change: FileVersions) -> bool:
        return change.path.parts[0] == "generated"

    def changes(
        self, *, change: FileVersions, context: JudgmentContext
    ) -> ChangeKinds | None:
        return frozenset({GeneratedChange.GENERATED})


def test_an_extension_judgment_decides_the_files_it_applies_to():
    """
    A judgment an extension declares more specific than the built-in ones decides its
    files, with change kinds the extension declares.
    """
    change = replace(
        FileSample.BEHAVIOUR_CHANGED.change(),
        paths=OldAndNew.from_unchanged(side=PurePosixPath("generated/sample.py")),
    )
    assert FileTriager(context=JudgmentContext()).triage(
        change=change
    ) == MechanicalFile(change=change, kinds=frozenset({GeneratedChange.GENERATED}))


# %% the detectors of each kind


def test_every_mechanical_change_has_a_detector():
    """
    Each built-in kind of mechanical change is declared by a class that finds it.
    """
    declared = frozenset().union(
        *(detector.kinds for detector in concrete_subclasses(ChangeKindDetector))
    )
    assert set(MechanicalChange) <= declared
