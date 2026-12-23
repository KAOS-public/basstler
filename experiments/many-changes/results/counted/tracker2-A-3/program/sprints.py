"""The sprints, periods of work, known by their names."""

from errors import Refused


class Sprints:
    def __init__(self):
        self._capacities = {}
        self._closed = set()

    def add(self, name, capacity):
        if name in self._capacities:
            raise Refused("exists")
        self._capacities[name] = capacity

    def require(self, name):
        """Refuses a name that no sprint has, and a closed sprint."""
        self.require_known(name)
        if name in self._closed:
            raise Refused("unknown_sprint")

    def require_known(self, name):
        """Refuses only a name that no sprint has; closed ones are known."""
        if name not in self._capacities:
            raise Refused("unknown_sprint")

    def close(self, name):
        self._closed.add(name)

    def capacity(self, name):
        """How many hours of work the sprint has room for."""
        return self._capacities[name]
