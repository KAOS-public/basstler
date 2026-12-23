"""The numbered things that hold a room for a time."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Block:
    """A numbered stretch of time of a room; as it is, a closure of the room."""
    number: int
    room: str
    start: int
    end: int

    @property
    def span(self):
        return self.start, self.end

    def denied_span(self, gap):
        """The time it denies to bookings: itself and the gap on either side."""
        return self.start - gap, self.end + gap


@dataclass(frozen=True)
class Claim(Block):
    """A numbered claim of a person to a room for a time.

    As it is, it is a waiting request; a Booking is a claim that was granted.
    """
    person: str
    people: int

    def renamed(self, old, new):
        """The claim after the person `old` got the name `new`."""
        if self.person != old:
            return self
        return replace(self, person=new)
