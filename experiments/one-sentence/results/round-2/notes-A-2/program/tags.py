"""Tags: the groups that recipes are put into."""

from collections import Counter

from gathering import gathering_order
from recipes import TAGS


def count_tags(recipes):
    """Return each tag with the number of recipes that have it, sorted by tag.

    A tag is spelled as at its first place among the recipes.
    """
    # A recipe has no tag twice, so each occurrence is another recipe.
    counts = Counter(tag for recipe in recipes for tag in _tags_of(recipe))
    return sorted(counts.items(), key=lambda item: gathering_order(item[0]))


def select_tagged(recipes, tag):
    """Return the recipes that have the tag, a Name, in text order."""
    return [recipe for recipe in recipes if tag in _tags_of(recipe)]


def _tags_of(recipe):
    return recipe.information.get(TAGS, [])
