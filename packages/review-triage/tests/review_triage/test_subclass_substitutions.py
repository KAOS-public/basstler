"""
Triaging the files that replace a class by a subclass made only of members moved down
from it.
"""

from __future__ import annotations

from dataclasses import replace
from enum import StrEnum
from pathlib import PurePosixPath

import pytest

from basstler.review_triage.comparison import MechanicalChange
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.renames import Rename
from basstler.review_triage.subclass_substitutions import SubclassSubstitutionDetection
from basstler.review_triage.triage import PullRequestTriager

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request
from .samples import SubclassSubstitutionSample
from basstler.text_file import TextFile

# %% the sample


class SubclassSubstitutionFile(StrEnum):
    """
    The files of the subclass-substitution sample the tests look for.
    """

    CALLER = "caller.py"
    """
    The file of the sample switching to the subclass.
    """

    SUBCLASS_MODULE = "package/named_branch.py"
    """
    The module of the sample adding the subclass.
    """

    @property
    def path(self) -> PurePosixPath:
        """
        The file's path from the root of the sample's trees.
        """
        return PurePosixPath(self)


@pytest.fixture
def subclass_substitution(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample moving a property down into a new subclass, committed.
    """
    return committed_pull_request(
        scratch_repository,
        SubclassSubstitutionSample.BASE_TREE,
        SubclassSubstitutionSample.HEAD_TREE,
    )


def with_subclass_module(
    changes: PullRequestChanges, head_text: str
) -> PullRequestChanges:
    """
    :param changes: The subclass-substitution sample.
    :param head_text: Another head version of :attr:`SubclassSubstitutionFile.SUBCLASS_MODULE`.
    :return: The sample with that version in place of the committed one.
    """
    return replace(
        changes,
        files=tuple(
            replace(change, head_text=head_text)
            if change.path == SubclassSubstitutionFile.SUBCLASS_MODULE.path
            else change
            for change in changes.files
        ),
    )


# %% detection


def test_a_subclass_of_members_moved_down_substitutes_its_class(
    subclass_substitution: PullRequestChanges,
):
    """
    The class is substituted by the subclass, both as a name and as a dotted path.
    """
    detection = SubclassSubstitutionDetection()
    assert detection.decisions(subclass_substitution).accepted == (
        Rename("Branch", "NamedBranch", detection),
        Rename("package.branch.Branch", "package.named_branch.NamedBranch", detection),
    )


# %% triage


def test_files_switching_to_the_subclass_or_keeping_the_class_are_mechanical(
    subclass_substitution: PullRequestChanges,
):
    """
    The caller switching to the subclass and the file keeping the class are mechanical;
    the class losing a member and the module adding the subclass are not.
    """
    triage = PullRequestTriager().triage(subclass_substitution)
    assert {file.change.path: file.kinds for file in triage.mechanical_files} == {
        SubclassSubstitutionFile.CALLER.path: frozenset(
            {MechanicalChange.IMPORTS, MechanicalChange.SUBCLASS_SUBSTITUTED}
        ),
        PurePosixPath("keeper.py"): frozenset({MechanicalChange.FORMATTING}),
    }


@pytest.mark.parametrize(
    "head_text",
    [
        pytest.param(
            TextFile(
                SubclassSubstitutionSample.HEAD_TREE.path.joinpath(
                    SubclassSubstitutionFile.SUBCLASS_MODULE.path
                )
            )
            .read()
            .replace(
                'f"{self.name} on {self.remote}"', 'f"{self.name} at {self.remote}"'
            ),
            id="member-changed",
        ),
        pytest.param(
            TextFile(
                SubclassSubstitutionSample.HEAD_TREE.path.joinpath(
                    SubclassSubstitutionFile.SUBCLASS_MODULE.path
                )
            ).read()
            + '\n    depth: int = 1\n    """\n    How many commits to fetch.\n    """\n',
            id="field-added",
        ),
        pytest.param(
            TextFile(
                SubclassSubstitutionSample.HEAD_TREE.path.joinpath(
                    SubclassSubstitutionFile.SUBCLASS_MODULE.path
                )
            )
            .read()
            .replace("@dataclass(frozen=True)", "@dataclass"),
            id="decorator-changed",
        ),
        pytest.param(
            TextFile(
                SubclassSubstitutionSample.HEAD_TREE.path.joinpath(
                    SubclassSubstitutionFile.SUBCLASS_MODULE.path
                )
            ).read()
            + "\n    def reference(self) -> str:\n        return self.name\n",
            id="member-overridden",
        ),
    ],
)
def test_a_caller_of_a_subclass_doing_more_needs_review(
    subclass_substitution: PullRequestChanges, head_text: str
):
    """
    A subclass that changes a moved member, adds a field, is decorated otherwise or
    overrides a member of its class is no substitute, so its caller needs review.
    """
    triage = PullRequestTriager().triage(
        with_subclass_module(subclass_substitution, head_text)
    )
    assert SubclassSubstitutionFile.CALLER.path in {
        file.change.path for file in triage.files_needing_review
    }


@pytest.mark.parametrize(
    ("base_signature", "head_signature", "is_substitute"),
    [
        ("described[T: int](self)", "described[T: int](self)", True),
        ("described[T: int](self)", "described[T: str](self)", False),
        ("described[T: int](self)", "described[*T](self)", False),
        ("description(self)", "described(self)", False),
    ],
)
def test_a_member_moved_with_other_type_parameters_or_another_name_needs_review(
    subclass_substitution: PullRequestChanges,
    base_signature: str,
    head_signature: str,
    is_substitute: bool,
):
    """
    The type parameters and the name of a method are part of it, so a method changing
    one of them did not only move.
    """

    def with_signature(text: str | None, signature: str) -> str | None:
        """
        :param text: The text of a module.
        :param signature: What to define the moved method as.
        :return: The text with it.
        """
        return text and text.replace("description(self)", signature)

    detection = SubclassSubstitutionDetection()
    changes = replace(
        subclass_substitution,
        files=tuple(
            replace(
                change,
                base_text=with_signature(change.base_text, base_signature),
                head_text=with_signature(change.head_text, head_signature),
            )
            for change in subclass_substitution.files
        ),
    )
    assert bool(detection.decisions(changes).accepted) is is_substitute
