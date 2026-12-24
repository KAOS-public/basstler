"""
The report on one experiment, for a reader who does not know the program.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Self

from experiment_rules.checks import RuleCheck
from experiment_rules.experiment import Experiment
from experiment_rules.record import Problem
from experiment_rules.repository import Repository

LEFT_TO_PEOPLE = """\
Not checked, because only people and judges can: whether the problem is real, the rivals
were treated fairly, the texts are true, the reasons are good, and the runs are genuine.
A run that was never committed, or a history rewritten before it was pushed, leaves no
trace here. Push the plan before the first run and every run as soon as it ends."""
"""
What a reader must not take from a report that everything holds.
"""


@dataclass(frozen=True)
class RuleOutcome:
    """
    What the check of one rule found.
    """

    rule: str
    """
    The rule in words.
    """

    problems: tuple[Problem, ...]
    """
    What breaks it.
    """

    facts: tuple[str, ...]
    """
    What a reader should know besides.
    """

    def lines(self, *, most: int | None) -> Iterator[str]:
        """
        :param most: How many problems and facts to show, or ``None`` for all.
        """
        yield f"[{'BROKEN' if self.problems else 'holds'}] {self.rule}"
        shown = [
            *(
                f"- {problem.place} {problem.explanation}"
                for problem in self.problems[:most]
            ),
        ]
        if most is not None and len(self.problems) > most:
            shown.append(f"... and {len(self.problems) - most} more problems (--all)")
        shown += self.facts[:most]
        if most is not None and len(self.facts) > most:
            shown.append(f"... and {len(self.facts) - most} more remarks (--all)")
        yield from (f"    {line}" for line in shown)


@dataclass(frozen=True)
class Report:
    """
    What all checks found in one experiment.
    """

    folder: PurePosixPath
    """
    The experiment's folder, seen from the repository's root.
    """

    commit: str
    """
    The commit that was looked at.
    """

    uncommitted: tuple[str, ...]
    """
    What git lists as changed or new in the folder, and was therefore not looked at.
    """

    outcomes: tuple[RuleOutcome, ...]
    """
    What was found for each rule.
    """

    @classmethod
    def on_folder(cls, *, folder: Path, checks: Sequence[type[RuleCheck]]) -> Self:
        """
        :param folder: The experiment's folder.
        :param checks: The checks to make.
        """
        repository = Repository.containing(folder=folder.resolve())
        commit = repository.text("rev-parse", "HEAD")
        relative = PurePosixPath(
            folder.resolve().relative_to(repository.root.resolve()).as_posix()
        )
        with repository.copy_of(commit=commit, folder=relative) as copy:
            experiment = Experiment(
                repository=repository,
                commit=commit,
                folder=relative,
                copy=copy,
            )
            plan = experiment.plan.record
            outcomes = tuple(
                RuleOutcome(
                    rule=check.rule,
                    problems=tuple(dict.fromkeys(check.problems())),
                    facts=tuple(check.facts(plan=plan)) if plan else (),
                )
                for check in (check_type(experiment) for check_type in checks)
            )
        status = repository.text("status", "--porcelain", "--", relative.as_posix())
        return cls(
            folder=relative,
            commit=commit,
            uncommitted=tuple(status.splitlines()),
            outcomes=outcomes,
        )

    @property
    def holds(self) -> bool:
        """
        Whether no rule is broken.
        """
        return not any(outcome.problems for outcome in self.outcomes)

    def to_text(self, *, most: int | None) -> str:
        """
        :param most: How many problems and facts to show for a rule, or ``None`` for all.
        """
        broken = sum(bool(outcome.problems) for outcome in self.outcomes)
        verdict = (
            "All checked rules hold."
            if self.holds
            else f"{broken} of {len(self.outcomes)} rules are broken: this does not count yet."
        )
        lines = [
            verdict,
            f"Looked at {self.folder}, as committed in {self.commit[:10]}.",
        ]
        if self.uncommitted:
            lines.append("Not looked at, because it is not committed:")
            lines += [f"    {line}" for line in self.uncommitted[:most]]
        for outcome in self.outcomes:
            lines += ["", *outcome.lines(most=most)]
        return "\n".join([*lines, "", LEFT_TO_PEOPLE])
