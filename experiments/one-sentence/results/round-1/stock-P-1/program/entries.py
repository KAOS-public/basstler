"""Entries that say how many of which item: {"item", "count"}."""


def joined(entries):
    """Make one entry per item, in the order in which the items first appear."""
    counts = {}
    for entry in entries:
        item = entry["item"]
        counts[item] = counts.get(item, 0) + entry["count"]
    return [{"item": item, "count": count} for item, count in counts.items()]
