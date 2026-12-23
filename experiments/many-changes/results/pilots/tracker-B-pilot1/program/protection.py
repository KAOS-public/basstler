"""Who may give which command, and the check of who gives it."""

from items import GUEST, MEMBER
from refusal import Refusal

# A command that is in neither set needs a member while protection is on, so
# that commands added later are protected unasked.
READING_COMMANDS = {"show", "list", "search", "journal", "load"}
GUEST_COMMANDS = {"create"}

# the errors that come before unknown_user (not_allowed is checked earlier)
BEFORE_UNKNOWN_USER = {"bad_value", "unknown_item"}


def require_allowed(store, do, by):
    """Refuse the command `do` if protection keeps `by` from giving it."""
    if not store.protected or do in READING_COMMANDS:
        return
    roles = (MEMBER, GUEST) if do in GUEST_COMMANDS else (MEMBER,)
    if store.role(by) not in roles:
        raise Refusal("not_allowed")


def run_given(store, by, handler, command):
    """Run a command and check its giver, in the order of the errors.

    Whether the giver is a user is judged as things stand before the command.
    To be run inside Store.transaction, which undoes what the handler did if
    the giver is refused afterwards.
    """
    unknown = by is not None and store.role(by) is None
    try:
        fields = handler(store, command)
    except Refusal as refusal:
        if unknown and refusal.code not in BEFORE_UNKNOWN_USER:
            raise Refusal("unknown_user")
        raise
    if unknown:
        raise Refusal("unknown_user")
    return fields
