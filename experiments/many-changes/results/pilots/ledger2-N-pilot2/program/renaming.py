"""What it takes to give an account a new name in the places that keep it."""


def move_key(by_name, old, new):
    """Keep under `new` what was kept under `old`, if there is anything."""
    if old in by_name:
        by_name[new] = by_name.pop(old)


def renamed(name, old, new):
    """The name to use from now on where `name` was used."""
    return new if name == old else name
