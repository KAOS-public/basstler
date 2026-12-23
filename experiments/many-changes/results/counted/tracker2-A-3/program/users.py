"""The users, known by their names."""

from errors import Refused


GUEST = "guest"
MEMBER = "member"
ROLES = (GUEST, MEMBER)


class Users:
    def __init__(self):
        self._roles = {}
        self._limits = {}

    def add(self, name):
        if name in self._roles:
            raise Refused("exists")
        self._roles[name] = MEMBER

    def remove(self, name):
        """Forgets the user, with their role and their limit."""
        self.require(name)
        del self._roles[name]
        self._limits.pop(name, None)

    def require(self, name):
        if name not in self._roles:
            raise Refused("unknown_user")

    def role(self, name):
        """The role of the user with that name, or None if there is none."""
        return self._roles.get(name)

    def set_role(self, name, role):
        """Gives the user the role and returns the one they had until then."""
        self.require(name)
        before, self._roles[name] = self._roles[name], role
        return before

    def limit(self, name):
        """How many items the user can be doing, or None for no limit."""
        return self._limits.get(name)

    def set_limit(self, name, limit):
        """Gives the user the limit and returns the one they had until then."""
        self.require(name)
        before, self._limits[name] = self.limit(name), limit
        return before
