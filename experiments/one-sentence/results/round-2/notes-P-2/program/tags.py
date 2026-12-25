"""Tags: how the groups of a recipe are read and printed."""

from names import name_key, tidy_name

TAG_END = ","


def read_tags(text):
    """Return the tags of a value in its order, or None if it is bad.

    No tag may be empty, and none may occur twice.
    """
    tags = [tidy_name(part) for part in text.split(TAG_END)]
    if not all(tags) or len(set(map(name_key, tags))) < len(tags):
        return None
    return tags


def format_tags(tags):
    return f"{TAG_END} ".join(tags)
