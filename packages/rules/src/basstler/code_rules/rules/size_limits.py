"""
The rules on how large a function or a module may be.
"""

from __future__ import annotations

from typing import override

from basstler.class_property import classproperty
from basstler.code_rules.code_length import (
    FunctionLengthChecker,
    ModuleLengthChecker,
)
from basstler.code_rules.ruff_rules import (
    CheckedModules,
    FunctionLimit,
    RuffRule,
    RuffRuleChecker,
    RuffSetting,
)
from basstler.code_rules.rule import Section
from basstler.code_rules.rules.code_quality import DesignPrinciplesRules


class SizeLimitsRules(Section):
    """
    The limits a function keeps to once a change touches its signature or body, and a
    module once a change makes it longer.
    """

    @classproperty
    @override
    def parent(cls) -> type[Section]:
        """
        :attr:`Section.parent`: :class:`DesignPrinciplesRules`.
        """
        return DesignPrinciplesRules

    FEW_INPUTS = (
        f"A function takes at most {FunctionLimit.INPUTS} inputs, `self`, `cls`, "
        "`*args`, `**kwargs` and names starting with `_` aside: more values, the "
        "options of a command included, are passed as a dataclass of those that "
        "belong together. Exempt are a method marked with `override` from `typing`, "
        "whose inputs its base class chose, and the functions of test modules, "
        "`conftest.py` included, whose inputs pytest passes; a fixture in any other "
        "module is not exempt",
        (),
        RuffRuleChecker(
            lint_rules=(RuffRule.TOO_MANY_ARGUMENTS,),
            settings=(RuffSetting.INPUTS_LIMITED,),
            modules=CheckedModules.OUTSIDE_TESTS,
        ),
    )

    FEW_PATHS = (
        f"A function has at most {FunctionLimit.PATHS} paths: one, and one more for "
        "each `if`, `elif`, `for`, `while`, `except` and `case` statement and each "
        "`else` of a `try` in it, but none for a last `case` matching everything. A "
        "function defined in it, or a method of a class defined in it, adds one, and "
        "one more for each such statement of its own",
        (),
        RuffRuleChecker(
            lint_rules=(RuffRule.COMPLEX_STRUCTURE,),
            settings=(RuffSetting.PATHS_LIMITED,),
        ),
    )

    SHORT_FUNCTIONS = (
        f"In {FunctionLengthChecker.modules}, the body of a function, its docstring "
        f"aside, has at most {FunctionLengthChecker.most_lines} lines; aim for "
        f"{FunctionLengthChecker.intended_lines}",
        (),
        FunctionLengthChecker(),
    )

    SHORT_MODULES = (
        f"The length of {ModuleLengthChecker.modules} is at most "
        f"{ModuleLengthChecker.most_lines} lines, and a longer one never grows: before "
        "adding to it, move a part with a subject of its own into another module",
        (),
        ModuleLengthChecker(),
    )
