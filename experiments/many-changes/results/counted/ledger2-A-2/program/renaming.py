"""Moving what is kept under a name to another one."""


def move_key(by_name, old, new):
    """Keep what is under the old name, if anything, under the new one."""
    if old in by_name:
        by_name[new] = by_name.pop(old)
