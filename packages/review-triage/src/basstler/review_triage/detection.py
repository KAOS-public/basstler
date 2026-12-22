"""
Finding the renames a pull request makes throughout from its diff alone.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.git.commit_tree import CommitTree
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.comparison import PythonComparison
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import Rename, RenameCandidates, RenameDecisions

# %% detection


@dataclass(frozen=True, kw_only=True)
class RenameDetection(RenameSource):
    """
    Detects a rename as an identifier the diff consistently replaces by another, where
    the old identifier is gone from the head commit and the new one absent from the base
    commit.
    """

    @classproperty
    def label(cls) -> str:
        return "diff"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        candidates = RenameCandidates()
        for change in changes.files:
            if PythonComparison().applies_to(change=change):
                self.collect(
                    base=PythonSource(text=change.base_text),
                    head=PythonSource(text=change.head_text),
                    candidates=candidates,
                )
        base = CommitTree(git=changes.commits.git, commit=changes.commits.base_commit)
        head = CommitTree(git=changes.commits.git, commit=changes.commits.head_commit)
        return RenameDecisions(
            accepted=tuple(
                Rename(old=old, new=new, found_by=self)
                for old, new in sorted(candidates.consistent().items())
                if not head.mentions(word=old) and not base.mentions(word=new)
            )
        )

    @staticmethod
    def collect(
        *, base: PythonSource, head: PythonSource, candidates: RenameCandidates
    ) -> None:
        """
        Add each identifier the head version puts in place of another to *candidates*.

        :param base: The file's base version.
        :param head: The file's head version.
        :param candidates: The substitutions found so far.
        """
        base_tokens = base.significant_tokens
        head_tokens = head.significant_tokens
        matcher = difflib.SequenceMatcher(
            a=[token.string for token in base_tokens],
            b=[token.string for token in head_tokens],
            autojunk=False,
        )
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag != "replace" or base_end - base_start != head_end - head_start:
                continue
            for base_token, head_token in zip(
                base_tokens[base_start:base_end],
                head_tokens[head_start:head_end],
                strict=True,
            ):
                if PythonSource.is_identifier(
                    token=base_token
                ) and PythonSource.is_identifier(token=head_token):
                    candidates.add(old=base_token.string, new=head_token.string)
