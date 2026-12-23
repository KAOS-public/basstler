"""Who owns the accounts, and so may give the commands that need permission."""

from errors import Refused
from renaming import rename_key


class Owners:
    """Keeps the owner of every account that has one."""

    def __init__(self):
        self._owners = {}  # account name -> the person, or None for no owner

    def set_owner(self, name, owner):
        """Give the account an owner or none; return the one valid until now."""
        before = self._owners.get(name)
        self._owners[name] = owner
        return before

    def rename(self, old, new):
        rename_key(self._owners, old, new)

    def check_allowed(self, name, person):
        """Refuse anyone but the owner, if the account has one."""
        owner = self._owners.get(name)
        if owner is not None and person != owner:
            raise Refused("not_allowed")
