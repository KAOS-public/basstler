"""How many minutes a person can have booked in one week."""
from booking.errors import Refused


class Quotas:
    def __init__(self):
        self._limits = {}

    def set(self, person, minutes):
        """None stands for no limit."""
        self._limits[person] = minutes

    def check(self, wanted, others):
        """Refuses `wanted` if it and the others are too much for its week."""
        limit = self._limits.get(wanted.person)
        if limit is None:
            return
        booked = sum(other.minutes for other in others
                     if other.person == wanted.person
                     and other.week == wanted.week)
        if booked + wanted.minutes > limit:
            raise Refused("over_quota")
