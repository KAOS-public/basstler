"""The rules that hold for every command, applied to what it has done."""
import archive
import blocking
import journal
import parts
import sprints
import workload
from errors import Refused

# The errors that come before `unknown_user` in the order of errors.
BEFORE_UNKNOWN_USER = (
    "unknown_command", "not_allowed", "bad_value", "unknown_item")


def check_sender(items, sender):
    """unknown_user if the sender is a name that no user has."""
    if sender is not None and not items.has_user(sender):
        raise Refused("unknown_user")


def run_for_sender(handler, items, command, sender):
    """Run the handler; unknown_user if the sender is not a user.

    What counts are the users from before the command.
    """
    unknown = sender is not None and not items.has_user(sender)
    try:
        fields = handler(items, command)
    except Refused as refusal:
        if not unknown or refusal.code in BEFORE_UNKNOWN_USER:
            raise
        raise Refused("unknown_user") from refusal
    if unknown:
        raise Refused("unknown_user")
    return fields


def run_under_rules(handler, items, command, sender, before):
    """Run the handler and apply the rules to the result.

    `sender` is the user named by `by`, or None. `before` is the snapshot of
    the items from before the command. If the handler or a rule refuses, all
    that the handler did is taken back, and `archived` takes the place of an
    error that comes after it.
    """
    do = command["do"]
    checkpoint = items.checkpoint()
    items.named.clear()
    try:
        fields = run_for_sender(handler, items, command, sender)
        archive.check_not_named(items, do, before)
        parts.reopen_unfinished(items, before)
        archive.check_unchanged(items, do, before)
        blocking.check_state_changes(items, before)
        parts.check_closing(items, before)
        workload.check_limits(items, before)
        sprints.check_capacities(items, before)
    except Refused as refusal:
        items.restore(checkpoint)
        if refusal.code not in archive.EARLIER_ERRORS:
            archive.check_not_named(items, do, before)
        raise
    return fields


def run_for_each(handler, items, commands, sender):
    """Run the handler for one command after the other, each under the rules.

    Every command names its item in `item`. When one is refused, all that the
    earlier ones did is taken back too, and the refusal names that item.
    """
    checkpoint = items.checkpoint()
    for command in commands:
        try:
            run_under_rules(handler, items, command, sender,
                            journal.snapshot(items))
        except Refused as refusal:
            items.restore(checkpoint)
            raise Refused(refusal.code, command["item"]) from refusal
