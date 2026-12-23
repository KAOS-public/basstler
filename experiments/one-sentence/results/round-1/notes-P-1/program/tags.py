"""Tags: the groups of a recipe. They are names, written with commas between them."""

from collections import Counter

from names import first_spellings, line_order, name_key, tidy_name


def read_tags(written):
    """Return the tags in order, or None if one is empty or occurs twice."""
    tags = [tidy_name(part) for part in written.split(",")]
    keys = {name_key(tag) for tag in tags}
    if "" in keys or len(keys) < len(tags):
        return None
    return tags


def format_tags(tags):
    """Return the tags as they are printed."""
    return ", ".join(tags)


def count_tags(recipes):
    """Return every tag with its number of recipes, in the order of the lines."""
    tags = [tag for recipe in recipes for tag in _tags_of(recipe)]
    # No recipe has a tag twice, so each occurrence is another recipe.
    counts = Counter(name_key(tag) for tag in tags)
    # A tag that is written in several ways is printed as it stands first.
    spellings = sorted(first_spellings(tags).values(), key=line_order)
    return [(tag, counts[name_key(tag)]) for tag in spellings]


def tagged_recipes(recipes, tag):
    """Return the recipes that have the tag, in their order."""
    key = name_key(tag)
    return [
        recipe
        for recipe in recipes
        if any(name_key(own) == key for own in _tags_of(recipe))
    ]


def _tags_of(recipe):
    return recipe.information.get("tags", [])
