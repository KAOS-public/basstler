"""Lists of items with counts, as orders and recipes have them."""

from collections import Counter


def join_lines(lines):
    """Return (item, count) pairs, one per item, in the order of first mention."""
    counts = Counter()
    for line in lines:
        counts[line["item"]] += line["count"]
    return list(counts.items())
