"""The command line: pairs of `--set` and `<name>=<value>`."""
from tokens import NAME, name_key
from values import cell_value


class BadArguments(Exception):
    """Arguments that are not such pairs."""


def parse_setting(setting):
    """`<name>=<value>` as (name_key, value); the first `=` ends the name."""
    name, equals, text = setting.partition("=")
    if not equals or not NAME.fullmatch(name):
        raise BadArguments()
    return name_key(name), cell_value(text)


def parse_arguments(arguments):
    """Map the name_key of each set name to its value; a later one counts."""
    flags, settings = arguments[::2], arguments[1::2]
    if len(flags) != len(settings) or any(flag != "--set" for flag in flags):
        raise BadArguments()
    return dict(map(parse_setting, settings))
