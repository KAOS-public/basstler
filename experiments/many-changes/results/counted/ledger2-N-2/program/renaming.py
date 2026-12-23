"""Moving what is kept under the name of an account to another name."""


def move_key(table, old, new):
    """Files the value of `old`, if there is one, under `new`."""
    if old in table:
        table[new] = table.pop(old)


def move_member(names, old, new):
    """Puts `new` in the place of `old`, if `old` is in the set."""
    if old in names:
        names.remove(old)
        names.add(new)
