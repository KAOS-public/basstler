"""Reads a recipe text into a book and finds its wrong lines."""

from book import BRACES, Book, Ingredient, Recipe, key_of, tidy
from quantities import parse_quantity, parse_time, parse_whole
from steps import Step, reached


def parse_tags(text):
    """The tags of a comma-separated list, or nothing if one is empty or repeated."""
    tags = [tidy(tag) for tag in text.split(",")]
    if not all(tags) or len({key_of(tag) for tag in tags}) < len(tags):
        return None
    return tags


INFORMATION = {
    "serves": (Step.SERVES, parse_whole),
    "time": (Step.TIME, parse_time),
    "tags": (Step.TAGS, parse_tags),
}


class Reader:
    """Reads the lines of one text in order."""

    def __init__(self):
        self.book = Book()
        self.recipe = None

    def read(self, text):
        """The book the text describes, with an error for each wrong line."""
        for number, raw in enumerate(text.split("\n"), 1):
            line = raw.strip(" \t\r")
            if line:
                self.note(number, self.read_line(number, line))
        self.check_used_recipes()
        if reached(Step.BRACES):
            self.check_steps()
        return self.book

    def note(self, number, message):
        if message:
            self.book.errors[number] = message

    def read_line(self, number, line):
        """Take in one line and return what is wrong with it, if anything."""
        text = line[1:].strip(" \t")
        if line[0] == "#":
            return self.read_title(text)
        if line[0] == "-" or line[0] == ">":
            return self.read_body(number, line[0], text)
        if line[0] == "+" and reached(Step.STOCK):
            return self.read_stock(number, text)
        return self.read_information(line)

    def read_title(self, text):
        self.recipe = Recipe(tidy(text))
        self.book.recipes.append(self.recipe)
        if not text:
            return "missing text"
        if reached(Step.NAMES) and self.book.find(text):
            return "duplicate title"
        self.book.by_title.setdefault(key_of(text), self.recipe)
        return None

    def read_body(self, number, mark, text):
        if self.recipe:
            self.recipe.has_body = True
        if not text:
            return "missing text"
        if not self.recipe:
            return "no recipe yet"
        if mark == ">":
            self.recipe.steps.append((number, text))
            return None
        optional = reached(Step.OPTIONAL) and text.endswith("?")
        if optional:
            text = text[:-1].rstrip(" \t")
        is_recipe = reached(Step.NESTED) and text.startswith("@")
        return self.read_ingredient(
            self.recipe.ingredients, number, text[is_recipe:], optional, is_recipe
        )

    def read_stock(self, number, text):
        if not text:
            return "missing text"
        if self.recipe:
            return "too late"
        return self.read_ingredient(self.book.stock, number, text)

    def read_ingredient(self, target, number, text, optional=False, is_recipe=False):
        """Add the ingredient the text describes to the target list."""
        name, colon, value = text.partition(":")
        if not reached(Step.AMOUNTS):
            name, colon = text, ""
        name = tidy(name)
        quantity = parse_quantity(value.strip(" \t")) if colon else None
        if not name:
            return "missing name"
        if colon and not quantity or is_recipe and (not quantity or quantity.unit):
            return "bad amount"
        target.append(Ingredient(number, name, quantity, optional, is_recipe))
        return None

    def read_information(self, line):
        key, colon, text = line.partition(":")
        key = key.strip(" \t")
        if not colon or key not in INFORMATION:
            return "unknown line"
        since, parse = INFORMATION[key]
        if not reached(since):
            return "unknown line"
        if not self.recipe:
            return "no recipe yet"
        if self.recipe.has_body:
            return "too late"
        if key in self.recipe.given_keys:
            return "given twice"
        self.recipe.given_keys.add(key)
        value = parse(text.strip(" \t"))
        if value is None:
            return "bad value"
        self.recipe.information[key] = value
        return None

    def drop_wrong_ingredients(self):
        for recipe in self.book.recipes:
            recipe.ingredients = [
                one for one in recipe.ingredients if one.line not in self.book.errors
            ]

    def check_used_recipes(self):
        """Find the lines whose used recipe is unknown, unusable or circular."""
        used = [
            (recipe, one)
            for recipe in self.book.recipes
            for one in recipe.ingredients
            if one.is_recipe
        ]
        for _, one in used:
            target = self.book.find(one.name)
            if not target:
                self.note(one.line, "unknown recipe")
            elif not target.serves:
                self.note(one.line, "no serves")
        self.drop_wrong_ingredients()
        for recipe, one in used:
            if one.line not in self.book.errors and self.leads_to(one, recipe):
                self.note(one.line, "circular recipe")
        self.drop_wrong_ingredients()

    def leads_to(self, ingredient, goal):
        """Whether following used recipes from this ingredient reaches the goal."""
        waiting = [self.book.find(ingredient.name)]
        seen = []
        while waiting:
            recipe = waiting.pop()
            if recipe is goal:
                return True
            if any(recipe is other for other in seen):
                continue
            seen.append(recipe)
            waiting += [self.book.find(one.name) for one in recipe.ingredients if one.is_recipe]
        return False

    def check_steps(self):
        """Find the steps that name an ingredient their recipe does not have."""
        for recipe in self.book.recipes:
            for number, text in recipe.steps:
                if not all(recipe.ingredient_named(name) for name in BRACES.findall(text)):
                    self.note(number, "unknown ingredient")
