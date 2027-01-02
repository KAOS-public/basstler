"""
The rules on keeping the code safe to run.
"""

from __future__ import annotations

from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.rule import Section
from basstler.code_rules.rules.code_quality import CodeQualityRules
from basstler.code_rules.security_weakness import (
    RuffRuleGroup,
    SecurityRuleLeftOut,
    SecurityWeaknessChecker,
)


class SecurityRules(Section):
    """
    The rules on keeping the code safe to run.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`CodeQualityRules`.
        """
        return CodeQualityRules

    NO_KNOWN_WEAKNESSES = (
        "Code outside the tests has none of the weaknesses ruff's security rules "
        f"(`{RuffRuleGroup.SECURITY}`) report, such as a command given to a shell, text "
        "run as code, a loader that builds any object, a hash that is no longer safe "
        "or a request without a timeout. Not among them are "
        f"{', '.join(SecurityRuleLeftOut)}, which report style, names, imports or safe calls",
        (),
        SecurityWeaknessChecker(),
    )
