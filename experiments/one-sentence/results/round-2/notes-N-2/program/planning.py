"""Planning: the recipes a call asks for, each with the servings wanted."""
from errors import CannotError, UsageError
from names import Name
from recipes import read_servings
from scaling import servings_factor

# Between the title and the servings of an argument.
SEPARATOR = "="


def read_wish(argument):
    """Read an argument <title>=<servings> and return both."""
    # A title may hold the separator itself, so the last one counts.
    written_title, separator, written_servings = argument.rpartition(SEPARATOR)
    title = Name(written_title)
    if not separator or not str(title):
        raise UsageError("bad argument")
    servings = read_servings(written_servings)
    if servings is None:
        raise UsageError("bad servings")
    return title, servings


def planned_recipes(recipes, wishes, only):
    """Return the named recipes, and how often each is wanted, by title.

    wishes holds (title, servings) as the call has them. With only, the wishes
    for other titles are left out. Raise CannotError for the first other wish
    that the recipes cannot fulfil.
    """
    titled = {recipe.title: recipe for recipe in recipes}
    named, times = {}, {}
    for title, servings in wishes:
        if only is not None and title != only:
            continue
        if title not in titled:
            raise CannotError(f"no recipe {title}")
        recipe = named[title] = titled[title]
        factor = servings_factor(recipe, servings)
        times[recipe.title] = times.get(recipe.title, 0) + factor
    return list(named.values()), times
