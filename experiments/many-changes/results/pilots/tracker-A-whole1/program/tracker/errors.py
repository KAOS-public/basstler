"""Refusals of commands.

When several errors apply, the first in this order is answered:
unknown_command, not_allowed, bad_value, unknown_item, unknown_user,
unknown_sprint, exists, archived, wrong_state, cycle, blocked, open_parts,
too_much_work, sprint_full.

Commands check their conditions in this order; `rules` checks the later ones.
"""


class Refused(Exception):
    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details

    def answer(self):
        return {"ok": False, "error": self.code, **self.details}


def require(condition, code):
    if not condition:
        raise Refused(code)
