"""A value for each name, such as the recipe of a kit, kept in memory."""
from functools import partial


class NameValues:
    missing = None  # what a name without a value has

    def __init__(self, history):
        self._values = {}  # name -> value, never a false one
        self._history = history

    def set(self, name, value):
        """Set the value of the name. A false value, such as 0, removes it."""
        self._history.note(partial(self._put, name, self.get(name)))
        self._put(name, value)

    def get(self, name):
        """Return the value of the name, `missing` if it has none."""
        return self._values.get(name, self.missing)

    def _put(self, name, value):
        if value:
            self._values[name] = value
        else:
            self._values.pop(name, None)
