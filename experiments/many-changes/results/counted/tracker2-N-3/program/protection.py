"""Who may give which command while protection is on.

`execute` checks this for every command that does more than read, so no command
checks it itself.
"""
from errors import Refused
from items import MEMBER, ROLES

OPEN_TO_GUESTS = ("create", "watch", "unwatch")


def check_allowed(items, do, by):
    """not_allowed if protection is on and `by` may not give the command.

    `by` is the name as the command carries it, or None: this check comes
    before the one that refuses a bad name.
    """
    if not items.protected:
        return
    allowed = ROLES if do in OPEN_TO_GUESTS else (MEMBER,)
    if items.role_of((by or "").strip()) not in allowed:
        raise Refused("not_allowed")
