"""
Tests repeating the keyword-only rewrite on files it was not run on.
"""

from __future__ import annotations

from rewritten_project import ProjectState, RewrittenProject


def test_the_program_reproduces_the_rewrite_from_the_files_before_it(
    project: RewrittenProject,
) -> None:
    """
    Inherited fields are named in the order a dataclass takes them, and a class is the
    one its module imports, not another of the same name.
    """
    expected = ProjectState.AFTER.files
    rewritten = project.rewrite.apply(commit=project.before, paths=frozenset(expected))
    assert {
        path: text.rstrip("\n") for path, text in rewritten.texts.items()
    } == expected
    assert rewritten.undecided == {}


def test_a_call_nothing_is_certain_about_is_left_and_reported(
    project: RewrittenProject,
) -> None:
    """
    A wrong name for an argument is worse than none.
    """
    ((path, unclear),) = ProjectState.UNCLEAR.files.items()
    commit = project.git.commit_files(
        parent=project.before, files={path: unclear}, message="Turn shapes"
    )
    rewritten = project.rewrite.apply(commit=commit, paths=frozenset({path}))
    assert rewritten.texts[path].rstrip("\n") == unclear
    assert rewritten.undecided == {
        path: ("shapes[0].turned(90)", "shapes[0].moved(1, *steps)")
    }
