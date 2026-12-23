"""
Counts the files of a rewrite its program reproduces from the default branch before it.

Run from the repository's root::

    .venv/bin/python experiments/replay_rewrites/reproduction.py CLONE
"""

from __future__ import annotations

import ast
from pathlib import Path

from cyclopts import run
from rewrites import CommitSources, KeywordOnlyRewrite

from basstler.git.commands import GitCommandRunner


def without_docstrings(*, source: str) -> str:
    """
    :param source: A module's source, which has to parse.
    :return: Its syntax tree as text, every string standing as a statement left out.
    """
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef):
            node.body = [
                statement
                for statement in node.body
                if not (
                    isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Constant)
                )
            ]
    return ast.dump(tree)


def reproduction(clone: Path) -> None:
    """
    Print how many of the Python files the rewrite changed the program gives exactly,
    and how many but for their docstrings.

    :param clone: A clone holding the default branch.
    """
    git = GitCommandRunner(working_directory=clone)
    rewrite = KeywordOnlyRewrite(git=git)
    parent = f"{rewrite.commit}^"
    before = CommitSources(git=git, commit=parent).texts
    after = rewrite.rewritten.texts
    changed = frozenset(
        path for path in before if path in after and before[path] != after[path]
    )
    repeated = rewrite.apply(commit=parent, paths=changed).texts
    exact = sum(repeated[path] == after[path] for path in changed)
    alike = sum(
        without_docstrings(source=repeated[path])
        == without_docstrings(source=after[path])
        for path in changed
    )
    print(f"{len(changed)} changed, {exact} exact, {alike} but for docstrings")


if __name__ == "__main__":
    run(reproduction)
