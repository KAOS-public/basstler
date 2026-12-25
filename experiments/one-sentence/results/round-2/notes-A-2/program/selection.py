"""Selection: the option --only, which makes a command answer for one recipe."""

from errors import CannotError, UsageError
from names import Name

ONLY = "--only"


def take_only(arguments):
    """Return the title given with --only and the remaining arguments.

    The title is None if the option is not given. Raises UsageError if a title
    is missing or blank, or else if the option is given twice.
    """
    titles, rest = _split_off_titles(arguments)
    if not all(titles):
        raise UsageError("missing title")
    if len(titles) > 1:
        raise UsageError(f"{ONLY} given twice")
    return (titles[0] if titles else None), rest


def _split_off_titles(arguments):
    """Split the arguments into the titles of all --only and all others.

    The title of an --only without a following argument is an empty Name.
    """
    titles, rest = [], []
    remaining = iter(arguments)
    for argument in remaining:
        if argument == ONLY:
            # Whatever follows is the title, even another "--only".
            titles.append(Name(next(remaining, "")))
        else:
            rest.append(argument)
    return titles, rest


def select_recipes(recipes, title):
    """Return the recipe with the title, or all recipes if the title is None.

    Raises CannotError if no recipe has the title.
    """
    if title is None:
        return recipes
    selected = [recipe for recipe in recipes if recipe.title == title]
    if not selected:
        raise CannotError(f"no recipe {title}")
    return selected
