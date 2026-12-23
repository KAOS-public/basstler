"""
The rewrites of the default branch a program can repeat on other files.
"""

from __future__ import annotations

import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from keyword_only import KeywordCalls, KeywordOnlyDefinitions
from method_renames import RenamedDefinitions, Renames
from project_names import ProjectNames

from basstler.git.commands import GitCommandRunner
from basstler.text_file import TextFile

TEST_DATA = "/dataset/"
"""
In the path of every file that is test data rather than code.
"""

# %% the sources of a commit


@dataclass(frozen=True, kw_only=True)
class CommitSources:
    """
    The Python sources of one commit.
    """

    git: GitCommandRunner
    """
    The clone holding the commit.
    """

    commit: str
    """
    The commit.
    """

    @cached_property
    def texts(self) -> dict[str, str]:
        """
        The text of every Python file that is code, by its path.
        """
        with tempfile.TemporaryDirectory() as scratch:
            archive = Path(scratch) / "commit.tar"
            self.git.run(
                "archive", f"--output={archive.as_posix()}", self.commit
            )
            with tarfile.open(archive) as files:
                return {
                    member.name: files.extractfile(member).read().decode("utf-8")
                    for member in files.getmembers()
                    if member.isfile()
                    and member.name.endswith(".py")
                    and TEST_DATA not in member.name
                }


# %% formatting


@dataclass(frozen=True, kw_only=True)
class ProjectFormatter:
    """
    Formats files as the project's own commit hook does.
    """

    git: GitCommandRunner
    """
    The clone holding the commit.
    """

    commit: str
    """
    The commit whose hook and settings apply.
    """

    script: str = "scripts/format_docstrings.py"
    """
    The hook, which reads the settings of the project it lies in.
    """

    settings: str = "pyproject.toml"
    """
    The project's settings.
    """

    def format_all(self, *, texts: Mapping[str, str]) -> dict[str, str]:
        """
        :param texts: Files, by their path.
        :return: The same files, formatted.
        """
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for name in (self.script, self.settings):
                content = self.git.read_file_at(commit=self.commit, path=name)
                self.write(path=root / name, text=f"{content}\n")
            for name, text in texts.items():
                self.write(path=root / name, text=text)
            subprocess.run(
                [
                    sys.executable,
                    (root / self.script).as_posix(),
                    *((root / name).as_posix() for name in texts),
                ],
                capture_output=True,
                check=False,
            )
            return {name: TextFile(path=root / name).read() for name in texts}

    @staticmethod
    def write(*, path: Path, text: str) -> None:
        """
        Write a file, making the directories around it.

        :param path: Where to.
        :param text: The file's text.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        TextFile(path=path).write(text=text)


# %% a rewrite


@dataclass(frozen=True, kw_only=True)
class RewrittenFiles:
    """
    What a rewrite's program made of some files.
    """

    texts: dict[str, str]
    """
    The files, by their path.
    """

    undecided: dict[str, tuple[str, ...]]
    """
    The places the program left alone because it could not tell, by path.
    """

    @property
    def places(self) -> tuple[str, ...]:
        """
        Each of these places, after the path of its file.
        """
        return tuple(
            f"{path}: {place}"
            for path, places in self.undecided.items()
            for place in places
        )


@dataclass(frozen=True, kw_only=True)
class KeywordOnlyRewrite:
    """
    Pull request 523: every dataclass and method keyword-only, and the methods named by
    a leading preposition renamed.
    """

    git: GitCommandRunner
    """
    A clone holding the default branch.
    """

    commit: str = "ddc3c9f39ad92299445848587565d4ec6e7e63fe"
    """
    The commit of the default branch that brought the rewrite.
    """

    renaming_commit: str = "5b47defd53af866164b612de6863bc20743a7a6c"
    """
    The commit in it that did nothing but rename.
    """

    @cached_property
    def rewritten(self) -> CommitSources:
        """
        The default branch after the rewrite.
        """
        return CommitSources(git=self.git, commit=self.commit)

    @cached_property
    def renames(self) -> Renames:
        """
        What the rewrite renamed.
        """
        steps = (
            (f"{self.renaming_commit}^", self.renaming_commit),
            (f"{self.commit}^", self.commit),
        )
        return Renames.between(
            versions=[
                (text, after[path])
                for old, new in steps
                for before, after in [
                    (
                        CommitSources(git=self.git, commit=old).texts,
                        CommitSources(git=self.git, commit=new).texts,
                    )
                ]
                for path, text in before.items()
                if path in after and after[path] != text
            ]
        )

    def apply(self, *, commit: str, paths: frozenset[str]) -> RewrittenFiles:
        """
        :param commit: The commit whose files to rewrite.
        :param paths: The files.
        :return: Those of them that are Python code, rewritten.
        """
        sources = CommitSources(git=self.git, commit=commit).texts
        original = ProjectNames.from_sources(sources=sources)
        known = ProjectNames.from_sources(sources=self.rewritten.texts)
        undecided: dict[str, tuple[str, ...]] = {}
        texts = {}
        for path in sorted(paths & sources.keys()):
            renaming = RenamedDefinitions(renames=self.renames, original=original)
            texts[path] = KeywordOnlyDefinitions(rewritten=known).edited(
                source=renaming.edited(source=sources[path])
            )
            undecided[path] = tuple(renaming.undecided)
        rewritten = known.add_definitions(sources=texts)
        for path, text in texts.items():
            calls = KeywordCalls(
                original=original.read_by(source=sources[path]),
                rewritten=rewritten.read_by(source=text),
            )
            texts[path] = calls.edited(source=text)
            undecided[path] += tuple(
                f"{call.function}({call.arguments})" for call in calls.undecided
            )
        return RewrittenFiles(
            texts=ProjectFormatter(git=self.git, commit=self.commit).format_all(
                texts=texts
            ),
            undecided={path: places for path, places in undecided.items() if places},
        )
