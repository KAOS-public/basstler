"""
Finds words a merge lost: those a file holds fewer times than both sides' changes add up
to.

Run from the repository's root, in a clone holding the commits::

    .venv/bin/python experiments/replay_rewrites/lost_words.py CLONE NAME HEAD DEFAULT RESULT
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from cyclopts import run

from basstler.git.commands import GitCommandRunner
from basstler.regular_expression import CharacterClass

WORD = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
"""
A name, a number or a word of text.
"""


def lost_words(clone: Path, name: str, head: str, default: str, result: str) -> None:
    """
    Print each file the branch changed that lost words, and the words.

    :param clone: The clone.
    :param name: What the result is, such as ``455 mergiraf``.
    :param head: The branch's head.
    :param default: The default branch.
    :param result: The merge of both.
    """
    git = GitCommandRunner(working_directory=clone)
    base = git.merge_base(first=head, second=default)
    changed = git.run(
        "diff", "--name-only", "--no-renames", "--diff-filter=d", base, head
    )
    for path in changed.splitlines():
        before, branch, main, after = (
            Counter(WORD.findall(git.read_file_at(commit=commit, path=path) or ""))
            for commit in (base, head, default, result)
        )
        lost = {
            word: branch[word] + main[word] - before[word] - after[word]
            for word in branch | main
            if after[word] < branch[word] + main[word] - before[word]
        }
        if lost:
            print(f"{name}\t{path}\t{lost}")


if __name__ == "__main__":
    run(lost_words)
