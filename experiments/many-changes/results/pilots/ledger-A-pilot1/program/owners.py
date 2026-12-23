from errors import Refused

# Stands as `by` where the program acts itself, which needs no permission. No
# command read from the input can carry it.
PROGRAM = object()


class Owners:
    """The owners of the accounts that have one."""

    def __init__(self):
        self._owners = {}

    def set(self, account, owner):
        """`owner` is a person's name, None for no owner."""
        if owner is None:
            self._owners.pop(account, None)
        else:
            self._owners[account] = owner

    def rename_account(self, account, new_name):
        if account in self._owners:
            self._owners[new_name] = self._owners.pop(account)

    def refuse_stranger(self, by, account):
        """Refuses `by` if the account has an owner and that is someone else."""
        if by is not PROGRAM and self._owners.get(account, by) != by:
            raise Refused("not_allowed")
