"""Write to the journals what a command changes, whatever the command and the field. Who watches is told."""

from items import shown
from protection import giver_of


def recorded(items, handler, command):
    """Run a command, reopen what it left done over an open part, and record what changed. When that has put too
    many hours into a sprint, the command is refused and everything is put back.

    Only items that existed before the command get entries.
    """
    before = {item.item: shown(item) for item in items.with_archived()}
    with items.all_or_nothing():
        hours = items.sprint_hours()
        fields = handler(items, command)
        items.reopen_over_open_parts()
        items.check_room_in_sprints(hours)
    giver = giver_of(command)
    written = {number: changes(old, shown(items.get(number)), giver) for number, old in before.items()}
    items.record(written, giver)
    return fields


def changes(before, after, giver):
    """One entry for each field whose value differs, in the alphabetical order of the field names."""
    return [{"field": field, "from": before[field], "to": after[field], "by": giver}
            for field in sorted(after) if before[field] != after[field]]
