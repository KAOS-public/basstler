"""Tags, the groups of a recipe: how they are written and how they are printed."""

from dataclasses import dataclass

from names import Name


@dataclass(frozen=True)
class Tags:
    """The tags of one recipe, in the order of the line: at least one, none twice.

    str() gives them as `show` prints them.
    """

    names: tuple[Name, ...]

    def __iter__(self):
        return iter(self.names)

    def __str__(self):
        return ", ".join(str(name) for name in self)


def read_tags(text):
    """Return the Tags written as text, or None if it is none."""
    names = tuple(Name(part) for part in text.split(","))
    has_empty_tag = any(not name.key for name in names)
    has_repeated_tag = len(set(names)) < len(names)
    if has_empty_tag or has_repeated_tag:
        return None
    return Tags(names)
