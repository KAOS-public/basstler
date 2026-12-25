"""The arguments of the command line: pairs of `--set` and `<name>=<value>`."""

from lexis import has_name_form, name_key
from values import cell_key


def given_values(arguments):
    """Returns the keys of the set values by their name keys.

    Returns None if the arguments are not such pairs. A value is read like a
    cell without quotes, but keeps its spaces. A later value takes the place
    of an earlier one of the same name.
    """
    if len(arguments) % 2:
        return None
    given = {}
    for option, setting in zip(arguments[::2], arguments[1::2]):
        name, equals, value = setting.partition("=")
        if option != "--set" or not equals or not has_name_form(name):
            return None
        given[name_key(name)] = cell_key(value)
    return given
