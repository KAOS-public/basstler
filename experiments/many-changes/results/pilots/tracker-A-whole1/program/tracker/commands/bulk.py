"""One command for many items."""

from tracker import registry
from tracker.errors import Refused, require


@registry.writes("bulk")
def bulk(workspace, command):
    change = command["change"]
    found = registry.COMMANDS.get(change.get("do"))
    require(found is not None and found.takes_item and not found.reads_only,
            "bad_value")
    current = workspace
    for number in command["items"]:
        current = apply_to_item(current, change, number, command.get("by"))
    # `workspace` is the draft of the whole bulk command: take over the result.
    vars(workspace).update(vars(current))
    return {}


def apply_to_item(workspace, change, number, by):
    try:
        changed, _ = registry.apply(workspace, {**change, "item": number, "by": by})
    except Refused as refusal:
        raise Refused(refusal.code, item=number) from None
    return changed
