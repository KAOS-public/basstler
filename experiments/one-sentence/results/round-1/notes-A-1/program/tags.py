"""Tags: the groups of a recipe. Each tag is a name."""

from names import name_key, tidy_name

_BETWEEN = ","


def read_tags(written):
    """Return the tags, or None if one is empty or occurs twice."""
    tags = [tidy_name(part) for part in written.split(_BETWEEN)]
    different = len(set(map(name_key, tags)))
    if not all(tags) or different < len(tags):
        return None
    return tags


def format_tags(tags):
    return f"{_BETWEEN} ".join(tags)


def has_tag(tags, wanted):
    return name_key(wanted) in map(name_key, tags)
