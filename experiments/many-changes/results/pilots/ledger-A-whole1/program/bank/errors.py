"""Refusing a command.

When several errors apply, the first one in this order is answered, so every
command makes its checks in this order:

unknown_command, nothing_to_undo, bad_command, bad_amount, bad_day,
unknown_account, unknown_hold, unknown_payment, exists, reserved, same_account,
closed, not_allowed, frozen, not_empty, over_daily_limit, insufficient
"""


class Refused(Exception):
    def __init__(self, code, at=None):
        super().__init__(code)
        self.code = code
        self.at = at

    def answer(self):
        answer = {"ok": False, "error": self.code}
        if self.at is not None:
            answer["at"] = self.at
        return answer
