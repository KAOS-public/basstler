"""The way a command is refused."""


class Refusal(Exception):
    """Raised with an error code; a refused command changes nothing.

    Order of the checks in every command: unknown_command, not_allowed,
    bad_value, unknown_item, unknown_user, exists, archived, wrong_state,
    cycle, blocked, open_parts, too_much_work.
    """

    def __init__(self, code):
        super().__init__(code)
        self.code = code
