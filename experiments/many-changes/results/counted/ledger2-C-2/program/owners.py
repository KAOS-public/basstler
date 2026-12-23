"""Who owns which account, and so who may do with it what only its owner may."""

from refusal import Refused


class Owners:
    """The owners of the accounts that have one."""

    def __init__(self):
        self._owners = {}

    def set(self, name, owner):
        """Set the owner, None for no owner, and return the one that was valid until now."""
        before = self._owners.get(name)
        self._owners[name] = owner
        return before

    def rename(self, name, new):
        self._owners[new] = self._owners.pop(name, None)

    def require(self, name, giver):
        """Require that `giver` may act for the account: anyone may if it has no owner."""
        owner = self._owners.get(name)
        if owner is not None and giver != owner:
            raise Refused("not_allowed")
