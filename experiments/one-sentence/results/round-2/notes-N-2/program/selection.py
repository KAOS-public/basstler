"""The option --only <title>, which every command accepts: one recipe only."""
from errors import CannotError, UsageError
from names import Name

OPTION = "--only"


def take_only(arguments):
    """Split the call into the title after --only and all the other arguments.

    The title is None without the option. Raise UsageError if the option is wrong.
    """
    titles, others = [], []
    remaining = iter(arguments)
    for argument in remaining:
        if argument == OPTION:
            # Whatever follows is the title, even another "--only".
            titles.append(Name(next(remaining, "")))
        else:
            others.append(argument)
    _check_titles(titles)
    return (titles[0] if titles else None), others


def _check_titles(titles):
    if any(not str(title) for title in titles):
        raise UsageError("missing title")
    if len(titles) > 1:
        raise UsageError(f"{OPTION} given twice")


def select(recipes, title):
    """Return the recipes to answer for: all of them if the title is None.

    Raise CannotError if there is no recipe with the title.
    """
    if title is None:
        return recipes
    chosen = [recipe for recipe in recipes if recipe.title == title]
    if not chosen:
        raise CannotError(f"no recipe {title}")
    return chosen
