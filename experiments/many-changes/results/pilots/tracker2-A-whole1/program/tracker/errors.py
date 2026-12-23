"""Refusals.

When several errors apply, the first in this order is answered:
unknown_command, not_allowed, bad_value, unknown_item, unknown_user,
unknown_sprint, exists, archived, wrong_state, cycle, blocked, open_parts,
too_much_work, sprint_full.

The order comes from the order of the checks in pipeline.py and rules.py.
"""


class Refused(Exception):
    def __init__(self, code, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def refuse_if(condition, code):
    if condition:
        raise Refused(code)
