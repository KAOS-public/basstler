"""Tags that put recipes into groups, held as a tuple of names."""
from names import Name


def read_tags(written):
    """Return the tags in their order, or None if the text is not a list of tags.

    Commas stand between the tags. None of them may be empty or occur twice.
    """
    tags = tuple(map(Name, written.split(",")))
    if not all(map(str, tags)) or len(set(tags)) < len(tags):
        return None
    return tags


def format_tags(tags):
    return ", ".join(map(str, tags))
