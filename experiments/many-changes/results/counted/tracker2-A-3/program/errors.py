"""The reason why a command is refused."""


class Refused(Exception):
    """Raised before anything is changed; `code` is the error to answer with.

    A command checks in this order, so the first error that applies wins:
    unknown_command, not_allowed, bad_value, unknown_item, unknown_user,
    unknown_sprint, exists, archived, wrong_state, cycle, blocked, open_parts,
    too_much_work, sprint_full.

    `item` is the number of the item for which a command on several items was
    refused, else None.
    """

    def __init__(self, code, item=None):
        super().__init__(code)
        self.code = code
        self.item = item

    def fields(self):
        """What the answer says about the refusal."""
        named = {} if self.item is None else {"item": self.item}
        return {"error": self.code, **named}
