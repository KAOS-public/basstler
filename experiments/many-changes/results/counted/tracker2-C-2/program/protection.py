"""Who gives a command, and who may give which command."""

from refusal import Refused

ROLES = ("guest", "member")
# A command that is not named here changes something, so protection covers it.
READING_ONLY = frozenset({"show", "list", "search", "journal", "load", "sprint", "inbox"})
# The roles that may give a command while protection is on. A command not named here is for members only.
ROLES_BY_COMMAND = {"create": ROLES, "watch": ROLES, "unwatch": ROLES}


def giver_of(command):
    """What the command carries under `by`, a name without the white space around it; None without `by`."""
    giver = command.get("by")
    return giver.strip() if isinstance(giver, str) else giver


def check_allowed(items, command):
    name = command["do"]
    if not items.protected or name in READING_ONLY:
        return
    if items.role_of(giver_of(command)) not in ROLES_BY_COMMAND.get(name, ("member",)):
        raise Refused("not_allowed")
