"""
The violations of rules ruff has and ``pyproject.toml`` leaves off.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.code_rules.debt.rule import DebtRule, RuleEnforcement
from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.rule import AgentRule
from basstler.code_rules.rules.code_quality import (
    CodeStyleRules,
    DesignPrinciplesRules,
    ErrorsRules,
    MethodsRules,
    StructuredDataRules,
    TypeHintsRules,
)
from basstler.json_model import ValidatedJSONModel
from basstler.program_call import ProgramCall

# %% what ruff prints


class RuffPosition(ValidatedJSONModel):
    """
    A place in a file, as ruff prints it.
    """

    row: int
    """
    The line, counting from one.
    """


class RuffFinding(ValidatedJSONModel):
    """
    One violation, as ruff prints it.
    """

    code: str | None
    """
    The rule's code; a file that does not parse has another word here, or none.
    """

    filename: Path
    """
    The file, as an absolute path.
    """

    location: RuffPosition
    """
    Where the violation starts.
    """

    message: str
    """
    What is wrong.
    """


# %% the rules


@dataclass(frozen=True)
class RuffRuleChoice:
    """
    A ruff rule and the rule of ``AGENTS.md`` it checks a part of.
    """

    selector: str
    """
    The rule's code, or the start all codes of a family share.
    """

    short_name: str
    """
    What the rule finds.
    """

    agent_rule: AgentRule
    """
    The rule of ``AGENTS.md``.
    """

    counts_tests: bool = False
    """
    Whether the rule is counted in tests as well.
    """

    def matches(self, *, code: str) -> bool:
        """
        :param code: The code of a finding.
        :return: Whether this rule made the finding.
        """
        return code.startswith(self.selector)

    @property
    def debt_rule(self) -> DebtRule:
        """
        The rule as its debt is counted.
        """
        return DebtRule(
            rule_name=f"{self.short_name}-{self.selector}",
            statement=self.agent_rule.statement,
            enforcement=RuleEnforcement.RUFF_RULE_OFF,
        )


class RuffRule(RuffRuleChoice, Enum):
    """
    The ruff rules counted: off in ``pyproject.toml``, broken on main, and checking a
    part of a rule of ``AGENTS.md``.
    """

    COMPLEX_FUNCTION = "C901", "complex-function", MethodsRules.GUARD_CLAUSES, True
    """
    A function with more independent paths than the limit.
    """

    MANY_PARAMETERS = (
        "PLR0913",
        "many-parameters",
        CodeStyleRules.GROUP_PRIMITIVES_INTO_DATACLASSES,
    )
    """
    A function with more than five parameters.
    """

    MAGIC_NUMBER = "PLR2004", "magic-number", StructuredDataRules.NO_MAGIC_NUMBERS
    """
    A comparison with a bare number.
    """

    UNUSED_FUNCTION_PARAMETER = (
        "ARG001",
        "unused-parameter",
        DesignPrinciplesRules.NO_YAGNI,
    )
    """
    A function's parameter its body never reads.
    """

    UNUSED_METHOD_PARAMETER = (
        "ARG002",
        "unused-parameter",
        DesignPrinciplesRules.NO_YAGNI,
    )
    """
    A method's parameter its body never reads.
    """

    POSITIONAL_BOOLEAN = (
        "FBT001",
        "positional-boolean",
        DesignPrinciplesRules.HARD_TO_MISUSE_INTERFACES,
    )
    """
    A boolean parameter a caller may give by position.
    """

    BOOLEAN_BY_POSITION = (
        "FBT003",
        "boolean-by-position",
        DesignPrinciplesRules.HARD_TO_MISUSE_INTERFACES,
    )
    """
    A call giving a bare ``True`` or ``False`` by position.
    """

    MESSAGE_AT_RAISE = (
        "TRY003",
        "message-at-raise",
        ErrorsRules.SUBCLASS_THE_BASE_EXCEPTION,
    )
    """
    An exception whose message is written where it is raised.
    """

    PATH_AS_TEXT = "PTH", "path-as-text", TypeHintsRules.MOST_SPECIFIC_TYPE, True
    """
    A function of ``os`` or ``open`` where ``Path`` has a method.
    """


# %% running ruff


@dataclass(frozen=True, kw_only=True)
class RuffReport:
    """
    What one run of ruff found.
    """

    directory: Path
    """
    The directory the files lie in.
    """

    findings: tuple[RuffFinding, ...]
    """
    Everything ruff printed.
    """

    test_directory_names: frozenset[str] = frozenset({"tests", "test_support"})
    """
    The directories holding tests.
    """

    @classmethod
    def from_run(
        cls,
        *,
        directory: Path,
        paths: Sequence[PurePosixPath],
        most_complex: int = 7,
    ) -> RuffReport:
        """
        :param directory: The directory the files lie in.
        :param paths: The Python files to check, from that directory.
        :param most_complex: The most independent paths a function may have.
        :return: What ruff finds in them under the counted rules alone, whatever the
            repository configures.
        """
        run = ProgramCall.from_words(
            words=[
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--isolated",
                "--no-cache",
                "--exit-zero",
                "--target-version=py312",
                "--output-format=json",
                f"--config=lint.mccabe.max-complexity={most_complex}",
                f"--select={','.join(rule.selector for rule in RuffRule)}",
                *((directory / path).as_posix() for path in paths),
            ]
        ).run()
        run.check_returncode()
        return cls(
            directory=directory,
            findings=tuple(
                RuffFinding.from_json(data=finding)
                for finding in json.loads(run.stdout)
            ),
        )

    @cached_property
    def unparsable_files(self) -> frozenset[Path]:
        """
        The files that are no valid Python.
        """
        return frozenset(
            finding.filename
            for finding in self.findings
            if not self.rules_of(finding=finding)
        )

    @staticmethod
    def rules_of(*, finding: RuffFinding) -> list[RuffRule]:
        """
        :return: The rule that made the finding, none for a syntax error.
        """
        return [rule for rule in RuffRule if rule.matches(code=finding.code or "")]

    def violations(self) -> Iterator[tuple[DebtRule, CodeRuleViolation]]:
        """
        :return: Every violation counted, with its rule.
        """
        for finding in self.findings:
            in_tests = not self.test_directory_names.isdisjoint(
                finding.filename.relative_to(self.directory).parts
            )
            for rule in self.rules_of(finding=finding):
                if in_tests and not rule.counts_tests:
                    continue
                yield (
                    rule.debt_rule,
                    CodeRuleViolation(
                        path=finding.filename,
                        first_line=finding.location.row,
                        last_line=finding.location.row,
                        description=finding.message,
                    ),
                )
