"""
Writing one file of a repository, and proposing it for a default branch.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from basstler.git.branch import Branch
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.github.exceptions import RepositoryUnknown
from basstler.github.file_proposal import (
    BranchReferenceRead,
    ExistingBranch,
    FileCommit,
    FileWrite,
    RepositoryFile,
)
from basstler.github.git_objects import EncodedContent
from basstler.github.repository import Repository

from basstler_testing.constants.paths import DatasetLocation

# %% a committed file

REPOSITORY = Repository(owner="an-owner", name="a-project")
"""
The repository every file here is committed to.
"""

COMMIT = FileCommit(
    branch=Branch(repository=REPOSITORY, name="trunk"),
    file_path_from_repository_root=".github/workflows/a-workflow.yml",
    text=DatasetLocation.REPOSITORY_TRUNK_DEFAULT_BRANCH.read_text(encoding="utf-8"),
    message="Add a workflow",
)
"""
A workflow committed to the repository's default branch.
"""

CURRENT = RepositoryFile(
    object_hash="a-blob", content=EncodedContent.encode(text="an older version\n")
)
"""
Another version of the file, already on the branch.
"""


def test_a_new_file_is_written_without_a_blob_to_replace():
    """
    A new file is written without a blob to replace.
    """
    assert "sha" not in COMMIT.write_replacing(current=None).to_json()


def test_a_file_already_there_is_replaced_by_its_blob():
    """
    A file already there is replaced by its blob.
    """
    assert (
        COMMIT.write_replacing(current=CURRENT).to_json()["sha"] == CURRENT.object_hash
    )


def test_the_written_content_decodes_to_the_committed_text():
    """
    The written content decodes to the committed text.
    """
    assert COMMIT.write_replacing(current=None).text == COMMIT.text


def test_a_file_write_changes_a_repository_file():
    """
    A file write changes a repository file.
    """
    assert FileWrite.resource_type is RepositoryFile


# %% a branch, as the git references API names it


def test_an_existing_branch_is_read_as_the_branch_of_the_read_s_repository():
    """
    An existing branch is read as the branch of the read s repository.
    """
    branch = Branch(repository=REPOSITORY, name="a-feature")
    existing = BranchReferenceRead(repository=REPOSITORY, branch=branch).parse(
        body={"ref": branch.reference, "object": {"sha": "a-commit"}}
    )
    assert existing.branch == branch


def test_a_branch_read_outside_a_read_has_no_known_repository():
    """
    A branch read outside a read has no known repository.
    """
    with pytest.raises(ValidationError) as raised:
        ExistingBranch.from_json(
            data={
                "ref": f"{ReferenceNamespace.BRANCHES}/a-feature",
                "object": {"sha": "a-commit"},
            }
        )
    assert isinstance(raised.value.errors()[0]["ctx"]["error"], RepositoryUnknown)
