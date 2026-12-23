"""
Every rule over a whole repository.
"""

from __future__ import annotations

from collections.abc import Mapping

from basstler.cross_file_rules.positional_call import PositionalCallRule
from basstler.cross_file_rules.repeated_body import RepeatedBodyRule
from basstler.cross_file_rules.repeated_field import RepeatedFieldRule
from basstler.cross_file_rules.rule import CrossFileRule
from basstler.cross_file_rules.unused_method import UnusedMethodRule

CROSS_FILE_RULES: Mapping[str, CrossFileRule] = {
    rule.name: rule
    for rule in (
        RepeatedFieldRule(),
        PositionalCallRule(),
        RepeatedBodyRule(),
        UnusedMethodRule(),
    )
}
"""
Each rule by its name.
"""
