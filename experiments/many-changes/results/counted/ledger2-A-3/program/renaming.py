"""Moves what is kept under an account name to a new name."""


def rename_key(mapping, old, new):
    """Move the value of `old`, if it has one, to `new`."""
    if old in mapping:
        mapping[new] = mapping.pop(old)
