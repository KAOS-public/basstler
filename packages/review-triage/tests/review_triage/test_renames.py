"""
Combining the renames of several sources and applying them to identifiers and prose.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum
from basstler.git.base_and_head import BaseAndHead
from basstler.old_and_new import OldAndNew
from basstler.review_triage.declaration import DescriptionDeclaration
from basstler.review_triage.detection import MemberRenameDetection, RenameDetection
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.renames import (
    DottedPath,
    MemberRename,
    Rename,
    RenameCandidates,
    RenameDecisions,
    RenameMap,
)


from .samples import FileSample

# %% combining sources


@pytest.fixture
def detected() -> Rename:
    """
    :return: A rename an earlier source finds.
    """
    return Rename(
        identifiers=OldAndNew(old="old_name", new="new_name"),
        found_by=RenameDetection(),
    )


@pytest.fixture
def declared() -> Rename:
    """
    :return: A later source's rename of the same identifier.
    """
    return Rename(
        identifiers=OldAndNew(old="old_name", new="newer_name"),
        found_by=DescriptionDeclaration(),
    )


@pytest.fixture
def other() -> Rename:
    """
    :return: A rename of another identifier.
    """
    return Rename(
        identifiers=OldAndNew(old="other", new="renamed_other"),
        found_by=RenameDetection(),
    )


def test_a_later_source_outranks_an_earlier_one(
    detected: Rename, declared: Rename, other: Rename
):
    """
    A rename of a later source replaces an earlier source's rename of the same
    identifier.
    """
    renames = RenameMap.from_decisions(
        decisions=[
            RenameDecisions(accepted=(detected, other)),
            RenameDecisions(accepted=(declared,)),
        ]
    )
    assert renames.renames == (declared, other)


def test_a_rejection_drops_an_earlier_source_rename(detected: Rename, other: Rename):
    """
    A rejection removes the rename an earlier source found.
    """
    renames = RenameMap.from_decisions(
        decisions=[
            RenameDecisions(accepted=(detected, other)),
            RenameDecisions(rejected=frozenset({"old_name"})),
        ]
    )
    assert renames.renames == (other,)


@pytest.fixture
def member() -> MemberRename:
    """
    :return: A rename of a module member whose old name an earlier source also renames.
    """
    return MemberRename(
        identifiers=OldAndNew(
            old="package.module.old_name", new="package.module.new_name"
        ),
        found_by=MemberRenameDetection(),
    )


def test_rejecting_a_name_drops_the_rename_of_a_member_of_that_name(
    other: Rename, member: MemberRename
):
    """
    A rejection of an old identifier removes the renames of module members it names.
    """
    renames = RenameMap.from_decisions(
        decisions=[
            RenameDecisions(accepted=(member, other)),
            RenameDecisions(rejected=frozenset({"old_name"})),
        ]
    )
    assert renames.renames == (other,)


def test_a_member_rename_the_word_rename_makes_everywhere_is_dropped(
    detected: Rename, member: MemberRename
):
    """
    A member rename to the name its old name is renamed to everywhere adds nothing.
    """
    renames = RenameMap.from_decisions(
        decisions=[RenameDecisions(accepted=(detected, member))]
    )
    assert renames.renames == (detected,)


def test_a_member_rename_into_another_module_is_kept_beside_the_word_rename(
    detected: Rename, member: MemberRename
):
    """
    The word rename leaves the member in its module, so it does not make the move.
    """
    moved = replace(
        member,
        identifiers=replace(member.identifiers, new="package.other.new_name"),
    )
    renames = RenameMap.from_decisions(
        decisions=[RenameDecisions(accepted=(detected, moved))]
    )
    assert renames.renames == (detected, moved)


def test_a_member_rename_to_another_name_than_the_word_rename_is_kept(
    declared: Rename, member: MemberRename
):
    """
    A member rename is kept when the word rename gives its old name another name.
    """
    renames = RenameMap.from_decisions(
        decisions=[RenameDecisions(accepted=(declared, member))]
    )
    assert renames.renames == (declared, member)


# %% pairing old and new names by the diff


def substitutions(*pairs: tuple[str, str, int]) -> RenameCandidates:
    """
    :param pairs: Each old identifier, its replacement and how often it was seen.
    :return: The substitutions seen.
    """
    candidates = RenameCandidates()
    for old, new, count in pairs:
        for _ in range(count):
            candidates.add(identifiers=OldAndNew(old=old, new=new))
    return candidates


def test_a_stray_substitution_does_not_hide_the_dominant_one():
    """
    An old name replaced once by another new name is still paired with the new name that
    replaces it most often.
    """
    candidates = substitutions(("Pose", "PoseRenamed", 3), ("Pose", "Line", 1))
    assert candidates.dominant_pairs(
        identifiers=OldAndNew(
            old=frozenset({"Pose"}), new=frozenset({"PoseRenamed", "Line"})
        )
    ) == {"Pose": "PoseRenamed"}


def test_a_new_name_more_often_replacing_another_old_name_is_not_paired():
    """
    An old name is not paired with a new name that more often replaces another old name.
    """
    candidates = substitutions(("Resolver", "Renamed", 4), ("Value", "Renamed", 1))
    assert candidates.dominant_pairs(
        identifiers=OldAndNew(
            old=frozenset({"Resolver", "Value"}), new=frozenset({"Renamed"})
        )
    ) == {"Resolver": "Renamed"}


def test_an_old_name_replaced_equally_often_by_two_new_names_is_not_paired():
    """
    A tie between two new names leaves the old name unpaired.
    """
    candidates = substitutions(("Pose", "First", 2), ("Pose", "Second", 2))
    assert (
        candidates.dominant_pairs(
            identifiers=OldAndNew(
                old=frozenset({"Pose"}), new=frozenset({"First", "Second"})
            )
        )
        == {}
    )


def test_a_file_that_does_not_parse_contributes_no_substitutions():
    """
    The diff of a file one version of which is not valid Python, such as one holding
    merge conflict markers, is not searched for renamed identifiers.
    """
    change = FileSample.CONFLICT_MARKERS.change()
    candidates = RenameCandidates()
    RenameDetection.collect(
        sources=BaseAndHead(
            base=PythonSource.from_text(text=change.texts.base),
            head=PythonSource.from_text(text=change.texts.head),
        ),
        candidates=candidates,
    )
    assert candidates.replacements == {}


# %% applying renames


def test_every_renamed_component_of_a_dotted_identifier_is_replaced(detected: Rename):
    """
    Each renamed component of a dotted path is replaced.
    """
    renames = RenameMap(renames=(detected,))
    assert (
        renames.renamed_identifier(identifier="package.old_name.size")
        == "package.new_name.size"
    )


def test_prose_is_renamed_only_at_whole_words(detected: Rename):
    """
    An identifier inside a longer word is left alone.
    """
    renames = RenameMap(renames=(detected,))
    assert (
        renames.renamed_prose(text="old_name, not old_names")
        == "new_name, not old_names"
    )


def test_renames_swapping_two_identifiers_apply_together():
    """
    Renames apply simultaneously, so two identifiers can swap.
    """
    renames = RenameMap(
        renames=(
            Rename(
                identifiers=OldAndNew(old="first", new="second"),
                found_by=RenameDetection(),
            ),
            Rename(
                identifiers=OldAndNew(old="second", new="first"),
                found_by=RenameDetection(),
            ),
        )
    )
    assert renames.renamed_prose(text="first then second") == "second then first"


def test_a_moved_module_path_is_replaced_as_a_prefix():
    """
    A renamed dotted module path is replaced where an identifier starts with it, and
    only there.
    """
    renames = RenameMap(
        renames=(
            Rename(
                identifiers=OldAndNew(old="package.old", new="package.new.old"),
                found_by="file move",
            ),
        )
    )
    assert [
        renames.renamed_identifier(identifier=identifier)
        for identifier in ("package.old.Member", "package.older", "other.package.old")
    ] == ["package.new.old.Member", "package.older", "other.package.old"]


def test_an_original_identifier_is_found_from_its_replacement(detected: Rename):
    """
    The identifier the base commit used is found from the one replacing it.
    """
    assert (
        RenameMap(renames=(detected,)).original_identifier(
            identifier=detected.identifiers.new
        )
        == detected.identifiers.old
    )


def test_every_name_a_renamed_member_may_have_had_is_an_original_identifier(
    member: MemberRename,
):
    """
    A name given to two members stands for the old name of either, or for another member
    the base commit already gave it.
    """
    renamed_alike = replace(
        member,
        identifiers=OldAndNew(
            old="package.other.older_name", new="package.other.new_name"
        ),
    )
    renames = RenameMap(renames=(member, renamed_alike))
    assert renames.original_identifiers(identifier=member.unqualified_names.new) == {
        member.unqualified_names.old,
        renamed_alike.unqualified_names.old,
        member.unqualified_names.new,
    }


# %% file paths


class FileMoveRename(Rename, DataclassInstanceEnum):
    """
    The renames of file paths the tests apply.
    """

    MOVED_FILE = Rename(
        identifiers=OldAndNew(old="repository.py", new="storage/repository.py"),
        found_by="file path move",
        is_file_path=True,
    )
    """
    A moved file's path from the first directory the move changes.
    """


def test_a_file_path_is_renamed_where_it_stands_whole():
    """
    A file path is renamed where it stands whole.
    """
    renames = RenameMap(renames=(FileMoveRename.MOVED_FILE,))
    assert renames.renamed_prose(text="see `repository.py`.") == (
        "see `storage/repository.py`."
    )


def test_a_file_path_is_not_renamed_as_the_end_of_a_longer_path():
    """
    A file path is not renamed as the end of a longer path.
    """
    renames = RenameMap(renames=(FileMoveRename.MOVED_FILE,))
    assert (
        renames.renamed_prose(text="see other/repository.py")
        == "see other/repository.py"
    )


def test_a_file_path_is_not_a_module_prefix():
    """
    A file path is not a module prefix.
    """
    renames = RenameMap(renames=(FileMoveRename.MOVED_FILE,))
    assert renames.renamed_identifier(identifier="repository.py") == "repository.py"


# %% the old identifiers found in prose


@pytest.mark.parametrize(
    ("prose", "renamed"),
    [
        ("calls old_name here", "calls new_name here"),
        ("old_name, old_name.", "new_name, new_name."),
        ("(old_name)", "(new_name)"),
        ("old_names and bold_name", "old_names and bold_name"),
        ("an other and old_name", "an renamed_other and new_name"),
        ("nothing to rename", "nothing to rename"),
    ],
)
def test_an_old_identifier_is_replaced_only_where_it_is_a_whole_word(
    prose: str, renamed: str, detected: Rename, other: Rename
):
    """
    Each prose is listed beside the text it becomes.
    """
    assert RenameMap(renames=(detected, other)).renamed_prose(text=prose) == renamed


# %% dotted paths


def test_a_dotted_path_reads_back_as_the_text_it_was_parsed_from() -> None:
    """
    A dotted path reads back as the text it was parsed from.
    """
    assert DottedPath.parse(text="package.module.Name").text == "package.module.Name"


def test_a_dotted_paths_parent_holds_its_last_name() -> None:
    """
    A dotted path's parent holds its last name.
    """
    assert DottedPath.parse(text="package.module.Name").parent == DottedPath(
        names=("package", "module")
    )


def test_a_member_of_a_dotted_path_follows_it() -> None:
    """
    A member of a dotted path follows it.
    """
    assert DottedPath(names=("package", "module")).member(name="Name") == DottedPath(
        names=("package", "module", "Name")
    )
