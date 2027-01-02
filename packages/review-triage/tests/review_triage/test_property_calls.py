"""
Judging a property read turned into a call of a method, against the definitions of both
commits.
"""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.review_triage.comparison import (
    FileVerdict,
    JudgmentContext,
    MechanicalChange,
    MechanicalFile,
)
from basstler.review_triage.property_calls import (
    PropertyCallChange,
    UnprovenPropertyCall,
    UnprovenReplacement,
)
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.triage import (
    FileTriager,
    PullRequestTriager,
    TriageOutcome,
)

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request
from .samples import (
    FileSample,
    PropertyBindingRenameSample,
    PropertyOfTakenNameSample,
)

# %% verdicts


def triaged(sample: FileSample, renames: RenameMap) -> FileVerdict:
    """
    :param sample: A file in two versions.
    :param renames: The renames of the pull request.
    :return: The sample's verdict, each version's definitions as its commit's.
    """
    context = JudgmentContext(
        renames=renames,
        definitions=BaseAndHead(
            base=sample.base_definitions(), head=sample.head_definitions()
        ),
    )
    return FileTriager(context=context).triage(change=sample.change())


def test_a_property_read_called_as_a_method_reproducing_it_is_mechanical(
    poses_renamed: RenameMap,
):
    """
    Reading a property becomes calling a method without arguments whose body is the
    property's, under the pull request's renames.
    """
    sample = FileSample.PROPERTY_READ_AS_METHOD_CALL
    assert triaged(sample, poses_renamed) == MechanicalFile(
        change=sample.change(),
        kinds=frozenset(
            {
                PropertyCallChange.PROPERTIES_CALLED,
                MechanicalChange.RENAME,
                MechanicalChange.IMPORTS,
            }
        ),
    )


def test_a_method_call_not_reproducing_the_property_is_the_reason_for_review(
    poses_renamed: RenameMap,
):
    """
    A method whose body differs from the property's, a receiver of unknown class
    reaching such a method, and a method that was no property all need review.
    """
    sample = FileSample.PROPERTY_READ_AS_METHOD_CALL_UNPROVEN
    expected = [
        (
            "return pose.to_transform()",
            "to_transform",
            UnprovenReplacement.NOT_REPRODUCED,
            ("PlanarPose.as_matrix",),
        ),
        (
            "return [pose.to_transform()]",
            "to_transform",
            UnprovenReplacement.RECEIVER_CLASS_UNKNOWN,
            ("PlanarPose.as_matrix",),
        ),
        (
            "return pose.offset()",
            "offset",
            UnprovenReplacement.NOT_A_PROPERTY,
            ("Pose.offset",),
        ),
    ]
    assert triaged(sample, poses_renamed).reasons == tuple(
        UnprovenPropertyCall(
            line=sample.head_line(code),
            method_name=method,
            cause=cause,
            unproven_definitions=definitions,
        )
        for code, method, cause, definitions in expected
    )


def test_an_abstract_method_of_an_abstract_base_class_is_never_reached(
    poses_renamed: RenameMap,
):
    """
    An instance never runs a method its abstract base class leaves abstract, so only the
    override has to reproduce the property.
    """
    sample = FileSample.PROPERTY_READ_AS_ABSTRACT_INTERFACE_METHOD
    assert triaged(sample, poses_renamed) == MechanicalFile(
        change=sample.change(),
        kinds=frozenset(
            {
                PropertyCallChange.PROPERTIES_CALLED,
                MechanicalChange.RENAME,
                MechanicalChange.IMPORTS,
            }
        ),
    )


def test_a_class_sharing_the_abstract_base_class_name_leaves_its_method_unreached(
    poses_renamed: RenameMap,
):
    """
    Another class of the abstract base class's name that does not define the method does
    not make the abstract method reachable.
    """
    sample = FileSample.PROPERTY_READ_AS_ABSTRACT_METHOD_OF_A_SHARED_CLASS_NAME
    assert triaged(sample, poses_renamed) == MechanicalFile(
        change=sample.change(),
        kinds=frozenset(
            {
                PropertyCallChange.PROPERTIES_CALLED,
                MechanicalChange.RENAME,
                MechanicalChange.IMPORTS,
            }
        ),
    )


def test_an_abstract_method_of_a_plain_class_is_the_reason_for_review(
    poses_renamed: RenameMap,
):
    """
    A class that does not derive from :class:`abc.ABC` lets an instance run a method it
    marks abstract, so the call may reach a decorated method.
    """
    sample = FileSample.PROPERTY_READ_AS_UNENFORCED_ABSTRACT_METHOD
    assert triaged(sample, poses_renamed).reasons == tuple(
        UnprovenPropertyCall(
            line=sample.head_line(code),
            method_name="to_transform",
            cause=UnprovenReplacement.DECORATED_METHOD,
            unproven_definitions=("Placeable.to_transform",),
        )
        for code in (
            "return pose.to_transform()",
            "return pose.to_transform().entries",
        )
    )


def test_a_call_reaching_only_abstract_methods_is_the_reason_for_review(
    poses_renamed: RenameMap,
):
    """
    A call whose every method is abstract on a class with :class:`abc.ABCMeta` as its
    metaclass runs nothing the head commit defines.
    """
    sample = FileSample.PROPERTY_READ_AS_UNIMPLEMENTED_ABSTRACT_METHOD
    assert triaged(sample, poses_renamed).reasons == tuple(
        UnprovenPropertyCall(
            line=sample.head_line(code),
            method_name="to_transform",
            cause=UnprovenReplacement.NO_METHOD,
            unproven_definitions=(),
        )
        for code in (
            "return pose.to_transform()",
            "return pose.to_transform().entries",
        )
    )


# %% properties of classes renamed in their module


@pytest.fixture
def property_binding_rename_triage(
    scratch_repository: ScratchRepository,
) -> TriageOutcome:
    """
    :return: The sample renaming the classes whose properties become methods, triaged.
    """
    return PullRequestTriager().triage(
        changes=committed_pull_request(
            scratch_repository,
            PropertyBindingRenameSample.base_tree,
            PropertyBindingRenameSample.head_tree,
        )
    )


def test_a_property_of_a_renamed_class_reproduced_under_its_renames_is_mechanical(
    property_binding_rename_triage: TriageOutcome,
):
    """
    A method reproduces the property of a class its module renames once the names its
    body proves bound to renamed members are renamed, whatever its docstring.
    """
    assert {
        file.change.path: file.kinds
        for file in property_binding_rename_triage.mechanical_files
    }[PurePosixPath("app/placement.py")] == frozenset(
        {PropertyCallChange.PROPERTIES_CALLED, MechanicalChange.RENAME}
    )


def test_a_property_naming_an_unrelated_class_of_a_renamed_name_needs_review(
    property_binding_rename_triage: TriageOutcome,
):
    """
    A property building an unrelated class of the renamed class's old name is not
    reproduced by a method building the renamed class.
    """
    (verdict,) = (
        file
        for file in property_binding_rename_triage.files_needing_review
        if file.change.path == PurePosixPath("app/planar_placement.py")
    )
    assert verdict.reasons == (
        UnprovenPropertyCall(
            line=verdict.change.texts.head.splitlines().index(
                "    return pose.transform()"
            )
            + 1,
            method_name="transform",
            cause=UnprovenReplacement.NOT_REPRODUCED,
            unproven_definitions=("PlanarPose.transform",),
        ),
    )


def test_a_property_of_a_class_already_named_as_a_renamed_one_needs_review(
    scratch_repository: ScratchRepository,
):
    """
    A class that had the new name of a renamed class before is not taken for it, so its
    own property has to be reproduced.
    """
    triage = PullRequestTriager().triage(
        changes=committed_pull_request(
            scratch_repository,
            PropertyOfTakenNameSample.base_tree,
            PropertyOfTakenNameSample.head_tree,
        )
    )
    (verdict,) = (
        file
        for file in triage.files_needing_review
        if file.change.path == PurePosixPath("app/totals.py")
    )
    assert [reason.unproven_definitions for reason in verdict.reasons] == [
        ("Crate.extent",)
    ]
