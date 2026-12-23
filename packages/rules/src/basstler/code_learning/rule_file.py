"""
Files holding one learned rule as Python code a person can read and change.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.code_learning.exceptions import NoRuleInFileError
from basstler.code_learning.rewrites import Rewrite, RewriteRule
from basstler.code_learning.rules import LearnedRule
from basstler.python_source_file import PythonSourceFile

RULE_NAME = "RULE"
"""
The name a rule file binds its rule to.
"""

# %% writing a rule


@dataclass(frozen=True, kw_only=True)
class RuleSource:
    """
    The code that writes a rule of rewrites out.
    """

    rule: RewriteRule
    """
    The rule.
    """

    correction_count: int
    """
    From how many corrections it was learned.
    """

    @property
    def text(self) -> str:
        """
        The module holding the rule.
        """
        rewrites = "".join(
            self.rewrite_text(rewrite=rewrite) for rewrite in self.rule.rewrites
        )
        return (
            '"""\n'
            f"A rule learned from {self.correction_count} correction(s).\n"
            '"""\n\n'
            "from __future__ import annotations\n\n"
            f"from {Rewrite.__module__} import Rewrite, RewriteRule\n\n"
            f"{RULE_NAME} = RewriteRule(\n    rewrites=(\n{rewrites}    )\n)\n"
        )

    @staticmethod
    def rewrite_text(*, rewrite: Rewrite) -> str:
        """
        :return: The code building *rewrite*, with what it takes for granted.
        """
        assumed = "".join(
            f"        # Takes for granted that {assumption}.\n"
            for assumption in rewrite.assumptions
        )
        return (
            f"{assumed}"
            "        Rewrite(\n"
            f"            before={rewrite.before!r},\n"
            f"            after={rewrite.after!r},\n"
            f"            holes={rewrite.holes!r},\n"
            f"            imports={rewrite.imports!r},\n"
            "        ),\n"
        )


# %% reading a rule


@dataclass(frozen=True, kw_only=True)
class RuleFile(PythonSourceFile):
    """
    A Python file that binds a rule to :data:`RULE_NAME`.
    """

    def load(self) -> LearnedRule:
        """
        :return: The rule, by running the file.
        :raises NoRuleInFileError: If the file binds none.
        """
        rule = vars(self.load_module()).get(RULE_NAME)
        if not isinstance(rule, LearnedRule):
            raise NoRuleInFileError(path=self.path)
        return rule
