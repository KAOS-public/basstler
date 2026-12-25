"""How many pieces fit into a place, kept in memory."""
from name_numbers import NameNumbers
from refusal import Refusal


class PlaceFull(Refusal):
    """A place would hold more pieces than its limit.

    `room` says how many more would have fitted.
    """

    error = "place-full"


class Limits(NameNumbers):
    def check_room(self, place, held, count):
        """Raise PlaceFull if `count` more pieces do not fit into the place.

        `held` says how many pieces are there. A place without a limit has room
        for any number.
        """
        limit = self.get(place)
        if limit and held + count > limit:
            raise PlaceFull(room=max(limit - held, 0))
