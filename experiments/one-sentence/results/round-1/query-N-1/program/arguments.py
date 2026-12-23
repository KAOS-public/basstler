"""The values that the command line gives to queries: `--set <name>=<value>`."""

from syntax import has_name_form
from table import Name
from values import cell_key


def read_values(arguments):
    """Return the key of each value by its name, or None for bad arguments."""
    options, settings = arguments[::2], arguments[1::2]
    if len(options) != len(settings) or any(option != "--set" for option in options):
        return None
    values = {}
    for setting in settings:
        name, equals, value = setting.partition("=")
        if not equals or not has_name_form(name):
            return None
        # A later value of the same name takes the place of the earlier one.
        # Read as an unquoted cell is: a number if it has the form, else a text.
        values[Name(name)] = cell_key(value)
    return values
