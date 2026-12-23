"""Refusals.

When several errors apply to one command, the first in this order wins:
unknown_command, not_allowed, bad_value, unknown_item, unknown_user,
unknown_sprint, exists, archived, wrong_state, cycle, blocked, open_parts,
too_much_work, sprint_full.
`not_allowed` is checked before any handler runs. Every command handler makes
its checks in this order; `archived` and the last five are checked by
`tracker.rules`.
"""


class Refused(Exception):
    """A command that is not accepted; its message is the error code.

    `fields` are what the answer holds besides the error.
    """

    def __init__(self, error, **fields):
        super().__init__(error)
        self.fields = fields
