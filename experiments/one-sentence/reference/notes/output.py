"""The forms in which recipes and lists are printed."""

import json
from fractions import Fraction

from book import key_of
from quantities import Quantity, number_text, time_text
from steps import Step, reached

INFORMATION_TEXT = {"serves": str, "time": time_text, "tags": ", ".join}


def entry_text(name, quantity):
    """A name with its quantity, if it has one."""
    return f"{name}: {quantity}" if quantity else name


def recipe_text(recipe):
    """A recipe in the tidy form of its own format."""
    lines = [f"# {recipe.title}"]
    for key, value in recipe.information.items():
        lines.append(f"{key}: {INFORMATION_TEXT[key](value)}")
    for one in recipe.ingredients:
        name = f"@{one.name}" if one.is_recipe else one.name
        lines.append(f"- {entry_text(name, one.quantity)}{' ?' if one.optional else ''}")
    lines += [f"> {text}" for text in recipe.step_texts()]
    return "\n".join(lines)


def recipes_text(recipes):
    return "\n\n".join(map(recipe_text, recipes)) or "nothing"


def json_text(value):
    """Compact JSON in which numbers have the digits that are printed elsewhere."""
    if isinstance(value, dict):
        return "{" + ",".join(f"{json_text(k)}:{json_text(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(json_text, value)) + "]"
    if isinstance(value, Fraction):
        return number_text(value)
    return json.dumps(value, ensure_ascii=False)


def ingredient_data(ingredient):
    """An ingredient as JSON data."""
    data = {"recipe" if ingredient.is_recipe else "name": ingredient.name}
    if ingredient.quantity:
        data["amount"] = ingredient.quantity.amount
        if ingredient.quantity.unit:
            data["unit"] = ingredient.quantity.unit
    if ingredient.optional:
        data["optional"] = True
    return data


def recipe_data(recipe):
    """A recipe as JSON data."""
    data = {"title": recipe.title}
    for key in INFORMATION_TEXT:
        if key in recipe.information:
            data[key] = recipe.information[key]
    data["ingredients"] = list(map(ingredient_data, recipe.ingredients))
    data["steps"] = recipe.step_texts()
    return data


class Totals:
    """Adds up ingredients by name and unit, and prints them as a list."""

    def __init__(self, ingredients):
        self.amounts = {}
        """The sum by name key and adding unit."""
        self.without_amount = set()
        self.spelling = {}
        for one in sorted(ingredients, key=lambda one: one.line):
            name = key_of(one.name)
            self.spelling.setdefault(name, one.name)
            if one.quantity:
                quantity = one.quantity.in_adding_unit()
                place = name, quantity.unit
                self.amounts[place] = self.amounts.get(place, 0) + quantity.amount
            else:
                self.without_amount.add(name)

    def subtract(self, stock):
        """Take away what is at home."""
        self.without_amount -= set(stock.spelling)
        self.amounts = {
            (name, unit): amount - stock.amounts.get((name, unit), 0)
            for (name, unit), amount in self.amounts.items()
            if name not in stock.without_amount
            and amount > stock.amounts.get((name, unit), 0)
        }

    def text(self, amounts_win=True):
        """The list, where a name with and without amounts keeps one of the two."""
        with_amount = {name for name, _ in self.amounts}
        entries = []
        for name in self.without_amount:
            if not amounts_win or name not in with_amount:
                entries.append((name, "", None))
        for (name, unit), amount in self.amounts.items():
            if amounts_win or name not in self.without_amount:
                quantity = Quantity(amount, unit).in_printed_unit()
                entries.append((name, quantity.unit, quantity))
        entries.sort(key=lambda entry: (entry[0].lower(), entry[1]))
        lines = [entry_text(self.spelling[name], quantity) for name, _, quantity in entries]
        return "\n".join(lines) or "nothing"
