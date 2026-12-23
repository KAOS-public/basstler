"""Help with the dicts that store something by the name of an account."""


def move_key(mapping, old, new):
    """Stores under `new` what is stored under `old`, if there is anything."""
    if old in mapping:
        mapping[new] = mapping.pop(old)
