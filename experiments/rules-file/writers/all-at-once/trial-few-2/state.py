"""The data of a game: the fixed board and the changing position."""
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from cells import Cell

PLAYERS = "ABCD"
TEAMS = ("AC", "BD")
MAX_HEIGHT = 3


class Refused(Exception):
    """A line of the record breaks a rule; the message is the reason."""


class Tower(NamedTuple):
    owner: str
    height: int


class Capture(NamedTuple):
    line: int
    taker: str
    cell: Cell
    owner: str
    height: int


@dataclass
class Board:
    width: int = 5
    height: int = 5
    walls: set = field(default_factory=set)
    gems: dict = field(default_factory=dict)

    def contains(self, cell):
        return 0 <= cell.row < self.height and 0 <= cell.col < self.width

    def cells(self):
        return [Cell(row, col) for row in range(self.height)
                for col in range(self.width)]


@dataclass
class Position:
    """Everything that `undo` brings back."""
    turn: str = "A"
    passes: int = 0
    towers: dict = field(default_factory=dict)
    hands: dict = field(default_factory=dict)
    out: set = field(default_factory=set)
    captures: list = field(default_factory=list)

    def copy(self):
        return replace(self, towers=dict(self.towers), hands=dict(self.hands),
                       out=set(self.out), captures=list(self.captures))


class Game:
    def __init__(self, players, board, teams=False, stones=None):
        self.players = PLAYERS[:players]
        self.board = board
        self.teams = TEAMS if teams else ()
        hands = {} if stones is None else dict.fromkeys(self.players, stones)
        self.position = Position(hands=hands)
        self.history = []
        self.started = False

    def active(self):
        return [p for p in self.players if p not in self.position.out]

    def is_over(self):
        active = self.active()
        team_gone = any(set(team) <= self.position.out for team in self.teams)
        return (len(active) <= 1 or team_gone
                or self.position.passes >= len(active))

    def allies(self, player):
        """The player and, in a game of teams, the partner."""
        return next((team for team in self.teams if player in team), player)

    def is_free(self, cell):
        """On the board, with neither a tower nor a wall."""
        return (self.board.contains(cell) and cell not in self.board.walls
                and cell not in self.position.towers)
