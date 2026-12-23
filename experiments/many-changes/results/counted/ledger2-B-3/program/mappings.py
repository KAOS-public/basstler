"""Help with the mappings that are kept per account name."""


def move_key(mapping, old, new):
    """Put what is kept under `old`, if anything, under `new` instead."""
    if old in mapping:
        mapping[new] = mapping.pop(old)
