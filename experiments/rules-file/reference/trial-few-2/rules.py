"""Which rules hold after each requirement."""

from dataclasses import dataclass

INTRODUCED = {
    "place": 1,
    "move": 3,
    "pass": 4,
    "raise": 6,
    "wall": 7,
    "gem": 11,
    "jump": 14,
    "resign": 16,
    "undo": 20,
}
"""The requirement that brought each word a record line can hold."""


@dataclass(frozen=True)
class Rules:
    """The rules as they are after one requirement."""

    step: int = 24
    """Number of the latest requirement that holds."""

    def knows(self, word):
        """:return: Whether record lines with this word exist."""
        return INTRODUCED.get(word, self.step + 1) <= self.step

    @property
    def notes_allowed(self):
        """Whether empty lines and lines with ``#`` are skipped."""
        return self.step >= 2

    @property
    def captures(self):
        """Whether towers are captured."""
        return self.step >= 5

    @property
    def walls_capture(self):
        """Whether a wall closes in a tower."""
        return 7 <= self.step < 15

    @property
    def lines_score(self):
        """Whether lines bring points."""
        return 10 <= self.step < 21

    @property
    def height_is_distance(self):
        """Whether higher towers move further."""
        return self.step >= 12

    @property
    def names_winner(self):
        """Whether the winner is printed."""
        return self.step >= 13

    @property
    def full_towers_resist(self):
        """Whether two single stones fail to capture a full tower."""
        return self.step >= 17

    @property
    def towers_join(self):
        """Whether a move may end on an own tower."""
        return self.step >= 23

    @property
    def territory_scores(self):
        """Whether areas bring points at the end."""
        return self.step >= 24

    def capture_points(self, height):
        """:return: Points for capturing a tower of this height."""
        return height * height if self.step >= 19 else 2 * height
