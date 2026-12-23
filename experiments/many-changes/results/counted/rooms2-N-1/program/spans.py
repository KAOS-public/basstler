"""Stretches of time as (start, end) pairs: from start up to, not including, end."""


def overlap(span, other):
    return span[0] < other[1] and other[0] < span[1]


def repeated(span, period, times):
    """The span and its later copies, `period` apart: `times` in all."""
    start, end = span
    for index in range(times):
        shift = index * period
        yield start + shift, end + shift


def uncovered(span, covers):
    """The longest parts of `span` that no cover overlaps, earliest first."""
    start, end = span
    parts = []
    for cover_start, cover_end in sorted(covers):
        if start < min(cover_start, end):
            parts.append((start, min(cover_start, end)))
        start = max(start, cover_end)
    if start < end:
        parts.append((start, end))
    return parts
