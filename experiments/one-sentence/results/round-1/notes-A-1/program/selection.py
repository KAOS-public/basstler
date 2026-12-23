"""The option --only: every command can answer for one recipe alone.

Commands know nothing of it. The option is taken out of the call before the
command is read, and the recipes are narrowed down before the command runs.
"""

from errors import CannotError, UsageError
from names import name_key, tidy_name

ONLY = "--only"


def take_only(arguments):
    """Return the title given with --only, or None, and the other arguments."""
    titles, others = _split_only(arguments)
    if not all(titles):
        raise UsageError("missing title")
    if len(titles) > 1:
        raise UsageError(f"{ONLY} given twice")
    return next(iter(titles), None), others


def _split_only(arguments):
    """Return the titles of all --only, tidied, and the other arguments."""
    titles, others = [], []
    remaining = iter(arguments)
    for argument in remaining:
        if argument == ONLY:
            # A title that is not there counts as an empty one.
            titles.append(tidy_name(next(remaining, "")))
        else:
            others.append(argument)
    return titles, others


def select_recipes(recipes, title):
    """Return the recipe of that title alone, or all recipes if it is None."""
    if title is None:
        return recipes
    wanted = name_key(title)
    selected = [recipe for recipe in recipes if name_key(recipe.title) == wanted]
    if not selected:
        raise CannotError(f"no recipe {title}")
    return selected
