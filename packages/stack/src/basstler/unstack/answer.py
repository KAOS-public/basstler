"""
Whether each stacked pull request can go to the default branch now, and what it needs.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum
from functools import cached_property
from pathlib import PurePosixPath
from typing import Any

from basstler.git.commit import GitCommit
from basstler.json_model import JSONSerializable
from basstler.unstack.named_needs import NamedNeed, NamedNeedSearch
from basstler.unstack.own_change import AppliedChange
from basstler.unstack.partial_placement import PartialPlacement
from basstler.unstack.placement import NeededSet, NeededSetSearch
from basstler.unstack.proof import Proof, ProofResult
from basstler.unstack.stacked_change import OpenStacks, StackedChange
from basstler.unstack.used_names import FileUsesReader

# %% one answer


class Standing(Enum):
    """
    What a stacked pull request needs to go to the default branch, by the words a reader
    sees, the readiest first.
    """

    PROVEN = "Can go now"
    """
    Its change alone applies, misses nothing, and the checks and tests pass.
    """

    NOT_PROVEN = "Applies, but fails its checks or tests"
    """
    Its change alone applies, but a check or test fails, or none of its own tests notices
    when the change is missing.
    """

    UNTESTED = "Applies, checks and tests not run"
    """
    Its change alone applies and misses nothing, and nobody ran the checks and tests.
    """

    IN_PART = "Can go without a small part"
    """
    Its change alone applies and misses nothing once the files named are left out.
    """

    NEEDS_OTHERS = "Needs some of those below it"
    """
    It applies behind the pull requests below that are named.
    """

    COLLIDES = "The default branch moved on"
    """
    It no longer applies even behind everything below it.
    """


@dataclass(frozen=True, kw_only=True)
class UnstackAnswer(JSONSerializable):
    """
    What one stacked pull request needs.
    """

    needed: NeededSet
    """
    What it needs on the default branch.
    """

    partial: PartialPlacement
    """
    Its change alone without the files that are in the way.
    """

    needed_by_name: tuple[NamedNeed, ...]
    """
    Those below whose files or definitions its own change builds on.
    """

    proof: ProofResult | None = None
    """
    What the checks and tests said of its change alone, without the small part where it
    has one, ``None`` where they did not run.
    """

    @property
    def change(self) -> StackedChange:
        """
        The pull request, with those below it.
        """
        return self.needed.alone.change

    @cached_property
    def standing(self) -> Standing:
        """
        What it needs, in one word.
        """
        if self.proof is not None and not self.proof.proves:
            return Standing.NOT_PROVEN
        if self.needed.stands_alone:
            return Standing.PROVEN if self.proof else Standing.UNTESTED
        if self.partial.is_small:
            return Standing.IN_PART
        if self.needed.collides:
            return Standing.COLLIDES
        return Standing.NEEDS_OTHERS

    @property
    def conflicting_paths(self) -> tuple[PurePosixPath, ...]:
        """
        The files its change alone conflicts in on the default branch.
        """
        conflict = self.needed.alone.conflict
        return () if conflict is None else conflict.paths

    @property
    def reasons(self) -> tuple[str, ...]:
        """
        What is in its way and what was run, a sentence each.
        """
        reasons = []
        if self.standing is Standing.NEEDS_OTHERS:
            numbers = ", ".join(f"#{one.number}" for one in self.needed.placement.kept)
            reasons.append(f"Needs {numbers} of the {len(self.change.below)} below it")
        if self.conflicting_paths:
            reasons.append(
                f"Alone it conflicts in {self._listed(paths=self.conflicting_paths)}"
            )
        elif self.needed.alone.missing:
            uses = ", ".join(str(one.use) for one in self.needed.alone.missing)
            reasons.append(f"The default branch lacks {uses}")
        left = self.needed.placement.conflict
        if self.standing is Standing.COLLIDES and left is not None:
            reasons.append(
                f"With those below it, #{left.change.number} still conflicts in "
                f"{self._listed(paths=left.paths)}"
            )
        if self.standing is Standing.IN_PART:
            names = ", ".join(sorted(path.name for path in self.partial.left_out))
            reasons.append(f"Stands alone without {names}")
        for need in self.needed_by_name:
            brought = [path.name for path in need.changed_paths] + [
                lack.use.identifier for lack in need.uses
            ]
            more = f" and {len(brought) - 3} more" if len(brought) > 3 else ""
            reasons.append(
                f"Builds on {', '.join(brought[:3])}{more} of #{need.change.number}"
            )
        if self.proof is not None:
            reasons.append(self.proof.sentence)
        return tuple(reasons)

    @staticmethod
    def _listed(*, paths: tuple[PurePosixPath, ...]) -> str:
        """
        :param paths: At least one file.
        :return: The name of the first, and how many more there are.
        """
        more = f" and {len(paths) - 1} more" if len(paths) > 1 else ""
        return f"{paths[0].name}{more}"

    def to_json(self) -> dict[str, Any]:
        return {
            "number": self.change.number,
            "title": self.change.pull_request.title,
            "standing": self.standing.name,
            "lines": self.change.own_change.line_count,
            "below": [one.number for one in self.change.below],
            "needed": [one.number for one in self.needed.placement.kept],
            "needed_by_name": [need.change.number for need in self.needed_by_name],
            "left_out": sorted(path.as_posix() for path in self.partial.left_out)
            if self.standing is Standing.IN_PART
            else [],
            "conflicting_paths": [path.as_posix() for path in self.conflicting_paths],
            "reasons": list(self.reasons),
        }


# %% all of them


@dataclass(frozen=True, kw_only=True)
class UnstackSearch:
    """
    Answers for the stacked pull requests of one repository.
    """

    stacks: OpenStacks
    """
    The open pull requests.
    """

    reader: FileUsesReader
    """
    Reads what files use.
    """

    def answer(self, *, change: StackedChange) -> UnstackAnswer:
        """
        :param change: A stacked pull request.
        :return: What it needs, without running anything.
        """
        pull_request = change.pull_request
        held = self.stacks.held_change_of(
            pull_request=pull_request, head_commit=pull_request.head.commit
        )
        needed = NeededSetSearch(
            target=self.stacks.default_branch_commit, reader=self.reader
        ).search(change=change)
        return UnstackAnswer(
            needed=needed,
            partial=PartialPlacement(alone=needed.alone),
            needed_by_name=NamedNeedSearch(change=held, reader=self.reader).needs,
        )

    def prove(self, *, answer: UnstackAnswer) -> UnstackAnswer:
        """
        :param answer: An answer.
        :return: It with the checks and tests run where its change alone stands, or does
            but for a small part.
        """
        if answer.standing not in (Standing.UNTESTED, Standing.IN_PART):
            return answer
        proof = Proof(
            git=self.stacks.git,
            base=answer.needed.alone.target,
            commit=answer.partial.commit,
        )
        return replace(answer, proof=proof.run())


# %% together


@dataclass(frozen=True, kw_only=True)
class LandingOrder:
    """
    The changes that can go now, put on the default branch one after the other.
    """

    target: GitCommit
    """
    The commit of the default branch.
    """

    answers: tuple[UnstackAnswer, ...]
    """
    The answers of those that can go, the shortest change first.
    """

    @classmethod
    def of_answers(
        cls, *, target: GitCommit, answers: Iterable[UnstackAnswer]
    ) -> LandingOrder:
        """
        :param target: The commit of the default branch.
        :param answers: Every answer.
        :return: The order of those proven, or not contradicted where none was run.
        """
        ready = (Standing.PROVEN, Standing.UNTESTED)
        return cls(
            target=target,
            answers=tuple(
                sorted(
                    (answer for answer in answers if answer.standing in ready),
                    key=lambda answer: (
                        ready.index(answer.standing),
                        answer.change.own_change.line_count,
                    ),
                )
            ),
        )

    @cached_property
    def applied(self) -> tuple[AppliedChange, ...]:
        """
        Each change put on those before it that applied; one that conflicts with them is
        left out of what the next is put on.
        """
        applied: list[AppliedChange] = []
        commit = self.target
        for answer in self.answers:
            change = answer.change
            applied.append(
                change.own_change.apply_to(
                    target=commit, message=change.pull_request.title
                )
            )
            if not applied[-1].conflicting_paths:
                commit = applied[-1].commit
        return tuple(applied)

    @property
    def commit(self) -> GitCommit:
        """
        The default branch with all of them that do not conflict with each other.
        """
        fitting = [one.commit for one in self.applied if not one.conflicting_paths]
        return fitting[-1] if fitting else self.target
