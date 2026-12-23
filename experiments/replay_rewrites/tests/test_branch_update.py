"""
Tests bringing a branch across a rewrite of the default branch.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import PurePosixPath

from rewritten_project import ProjectState, RewrittenProject


def test_a_branch_crosses_the_rewrite_its_own_lines_rewritten(
    project: RewrittenProject,
) -> None:
    """
    The branch ends as a merge of both, its change in the default branch's new form.
    """
    update = project.outdated_branch(head=project.branch).update()
    assert update.stopped_at is None
    assert project.git.contains(candidate=project.after, descendant=update.reached)
    assert project.git.contains(candidate=project.branch, descendant=update.reached)
    (path,) = ProjectState.BRANCH.files
    assert update.crossed.repeated_paths == (PurePosixPath(path),)
    result = project.sources_at(commit=update.reached)
    assert result[path].rstrip("\n") == ProjectState.BRANCH_AFTER.files[path]


def test_without_the_rewrite_repeated_the_same_branch_conflicts(
    project: RewrittenProject,
) -> None:
    """
    What a merge leaves to a person is named with the commit it conflicts with.
    """
    outdated = replace(project.outdated_branch(head=project.branch), rewrite=None)
    update = outdated.update()
    assert update.stopped_at == project.after
    assert update.reached == project.branch
    assert update.left_paths == {
        PurePosixPath(path) for path in ProjectState.BRANCH.files
    }


def test_a_branch_that_holds_the_rewrite_is_only_merged(
    project: RewrittenProject,
) -> None:
    """
    A rewrite is repeated on work from before it alone.
    """
    head = project.git.commit_files(
        parent=project.after, files=ProjectState.BRANCH_AFTER.files, message="Draw more"
    )
    update = project.outdated_branch(head=head).update()
    assert update.crossed is None
    assert update.stopped_at is None
