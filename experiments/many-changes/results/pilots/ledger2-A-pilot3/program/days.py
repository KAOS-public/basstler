"""The days, and the money that has left each account on the present one."""

from keys import move_key


class Days:
    def __init__(self):
        self.today = 1
        # Account -> money that has left it today.
        self._outflows = {}

    def start_next(self):
        self.today += 1
        self._outflows = {}

    def rename(self, old, new):
        move_key(self._outflows, old, new)

    def add_outflow(self, account, amount):
        self._outflows[account] = self.outflow_of(account) + amount

    def outflow_of(self, account):
        return self._outflows.get(account, 0)
