"""What each command changed, noted by comparing the items before and after.

This covers every command and every field that `show` gives, so a command
never writes to the journal itself. Whoever watches an item is told of each
entry written to its journal.
"""


def snapshot(items):
    """The fields of all items as they are now, by item number."""
    return {item.item: item.shown_fields() for item in items.including_archived()}


def changes(before, after, by):
    """One entry per field with another value, in the order of the names."""
    return [{"field": name, "from": before[name], "to": after[name], "by": by}
            for name in sorted(after) if before[name] != after[name]]


def record(items, before, by):
    """Note what `by` changed since the snapshot; new items are not in it.

    The snapshot is in the order of the item numbers, and so are the notices.
    """
    written = []
    for number, fields in before.items():
        entries = changes(fields, items.peek(number).shown_fields(), by)
        items.add_to_journal(number, entries)
        written += [(number, entry["field"]) for entry in entries]
    items.notify(written, by)
