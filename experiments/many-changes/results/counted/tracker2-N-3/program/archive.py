"""What archiving forbids.

An archived item may only be named by the commands in ALLOWED, and no other
command may change it. Both are checked here for every command, so no command
checks it itself; see rules.py. The one addition: a command that changes items
it does not name, and may still refuse with wrong_state or cycle, calls
check_none_archived first, as those errors come after `archived`.
"""
from errors import Refused

ALLOWED = ("show", "journal", "unarchive")

# The errors that come before `archived` in the order of errors.
EARLIER_ERRORS = (
    "unknown_command", "not_allowed", "bad_value", "unknown_item",
    "unknown_user", "unknown_sprint", "exists")


def check_none_archived(changing):
    """archived if one of the items about to be changed is archived."""
    if any(item.archived for item in changing):
        raise Refused("archived")


def check_not_named(items, do, before):
    """archived if the command named an item that was archived `before`."""
    if do not in ALLOWED and any(
            before.get(number, {}).get("archived") for number in items.named):
        raise Refused("archived")


def check_unchanged(items, do, before):
    """archived if the command changed an item that was archived `before`."""
    if do not in ALLOWED and any(
            fields["archived"]
            and items.peek(number).shown_fields() != fields
            for number, fields in before.items()):
        raise Refused("archived")
