"""The rules on items that are parts of other items.

Both functions take the items as maps of numbers to the fields of the item.
"""


def part_links(items):
    """Each item with the list of the items it is directly a part of."""
    return {number: [] if fields["parent"] is None else [fields["parent"]]
            for number, fields in items.items()}


def with_open_parts(items, done_state):
    """The numbers of the items that have a direct part that is not done."""
    return {fields["parent"] for fields in items.values()
            if fields["parent"] is not None and fields["state"] != done_state}
