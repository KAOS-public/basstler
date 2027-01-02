"""
Finds the code that ruff's security rules report.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import override

from basstler.code_rules.ruff_rules import CheckedModules, RuffChecker
from basstler.code_rules.ruff_finding_cause import FindingCause

# %% which of ruff's rules hold


class RuffRuleGroup(StrEnum):
    """
    The groups of ruff's lint rules, valued with what each of their codes starts with.
    """

    SECURITY = "S"
    """
    The weaknesses that flake8-bandit knows.
    """


class SecurityRuleLeftOut(StrEnum):
    """
    The security rules of ruff that are not checked, named as ruff names them, each with
    the reason.
    """

    ASSERT = "S101"
    """
    Whether code may use ``assert`` is a question of style more than of security.
    """

    HARDCODED_PASSWORD_STRING = "S105"
    """
    It judges by names: an enum member called ``TOKEN`` that names a setting breaks it.
    """

    HARDCODED_PASSWORD_FUNCTION_ARGUMENT = "S106"
    """
    It judges by names, as :attr:`HARDCODED_PASSWORD_STRING` does.
    """

    HARDCODED_PASSWORD_DEFAULT = "S107"
    """
    It judges by names, as :attr:`HARDCODED_PASSWORD_STRING` does.
    """

    SUSPICIOUS_URL_OPEN_USAGE = "S310"
    """
    It asks for a look at every address that is no literal, and a checked one still
    breaks it.
    """

    SUSPICIOUS_SUBPROCESS_IMPORT = "S404"
    """
    It reports every import of :mod:`subprocess`, however the module is used. Ruff
    offers it in preview only.
    """

    SUBPROCESS_WITHOUT_SHELL_EQUALS_TRUE = "S603"
    """
    It reports the safe way to start a program: a list of arguments and no shell.
    """

    START_PROCESS_WITH_NO_SHELL = "S606"
    """
    It reports a program started without a shell, as
    :attr:`SUBPROCESS_WITHOUT_SHELL_EQUALS_TRUE` does.
    """

    START_PROCESS_WITH_PARTIAL_PATH = "S607"
    """
    A program is found through ``PATH``, as its place differs between machines, and the
    rule sees only a name written in the call.
    """


# %% the check


@dataclass(frozen=True, kw_only=True)
class SecurityWeaknessChecker(RuffChecker):
    """
    Finds what ruff's security rules report outside the tests, apart from the rules in
    :class:`SecurityRuleLeftOut`.
    """

    modules: CheckedModules = CheckedModules.OUTSIDE_TESTS
    """
    The modules the rule covers; a test runs only on what its author wrote.
    """

    @property
    @override
    def selected_codes(self) -> tuple[RuffRuleGroup, ...]:
        return (RuffRuleGroup.SECURITY,)

    @override
    def is_selected(self, *, code: str | None) -> bool:
        return (
            code is not None
            and code.startswith(RuffRuleGroup.SECURITY)
            and code not in list(SecurityRuleLeftOut)
        )

    @staticmethod
    @override
    def cause_lines(*, lint_rule: str, cause: FindingCause) -> frozenset[int]:
        """
        Every line of a call whose function ruff names, unlike
        :meth:`RuffChecker.cause_lines`.
        """
        return cause.code_of_call()
