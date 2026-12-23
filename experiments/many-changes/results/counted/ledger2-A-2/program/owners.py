"""Who owns which account and may therefore give commands about it.

This module only keeps the owners and compares them with the name of the person
giving the current command. Accounts decides which commands need the owner.
"""

import contextlib

import checks
from renaming import move_key


class Owners:
    def __init__(self):
        # Only the accounts that have an owner.
        self._owners = {}
        # What the current command carries as "by", None if it has none.
        self.giver = None
        self._asking = True

    def set(self, account, owner):
        """Set the owner, None for none, and return the one before."""
        before = self._owners.pop(account, None)
        if owner is not None:
            self._owners[account] = owner
        return before

    def rename(self, old, new):
        move_key(self._owners, old, new)

    def require(self, account):
        """Refuse unless the current command may be given about the account."""
        if not self._asking or account not in self._owners:
            return
        if self._owners[account] != self.giver:
            raise checks.Refused("not_allowed")

    @contextlib.contextmanager
    def not_asked(self):
        """Let what happens inside need no permission."""
        asking, self._asking = self._asking, False
        try:
            yield
        finally:
            self._asking = asking
