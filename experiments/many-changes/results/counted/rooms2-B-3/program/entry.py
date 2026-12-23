"""What bookings, waiting requests and blocks have in common."""

from dataclasses import dataclass


@dataclass
class Slot:
    """A time of a room, under a number."""

    number: int
    room: str
    start: int
    end: int

    def blocked_span(self, gap=0):
        """The time this slot and a gap around it keep others out of."""
        return self.start - gap, self.end + gap

    def crowds(self, start, end, gap=0):
        """Whether the span overlaps this slot or is within `gap` of it."""
        blocked_start, blocked_end = self.blocked_span(gap)
        return blocked_start < end and start < blocked_end


@dataclass
class Entry(Slot):
    """A room wanted or held by a person."""

    person: str
    people: int

    def listing_as(self, kind):
        """The entry as a list gives it, its number under the name `kind`."""
        return {kind: self.number, "start": self.start, "end": self.end,
                "person": self.person, "people": self.people}
