"""The state of a game and the actions of its players."""

import copy
from dataclasses import dataclass, field

from board import DIRECTIONS, MAXIMUM_HEIGHT, Board, Tower
from rules import Rules

LINE_POINTS = 3
"""Points for one line."""


class Refusal(Exception):
    """A record line, or a question, that the referee refuses."""


def refuse_if(condition, reason):
    """Raise a refusal with the reason if the condition holds."""
    if condition:
        raise Refusal(reason)


@dataclass(frozen=True)
class Header:
    """What the first line of a record says."""

    player_count: int
    """Number of players."""

    teams: bool = False
    """Whether A and C play against B and D."""

    columns: int = 5
    """Number of columns of the board."""

    rows: int = 5
    """Number of rows of the board."""

    stones: int | None = None
    """Stones in each hand at the start, None if endless."""


@dataclass
class Player:
    """What the referee keeps about one player."""

    letter: str
    """Name of the player."""

    hand: int | None
    """Stones left, None if endless."""

    captured_stones: int = 0
    """Number of stones captured so far."""

    capture_points: int = 0
    """Points for the captured towers."""

    out: bool = False
    """Whether the player resigned."""


@dataclass
class Position:
    """Everything a line of play can change, and an undo brings back."""

    board: Board
    """The board."""

    players: list
    """All players in turn order."""

    turn: int = 0
    """Index of the player whose turn it is."""

    passes: int = 0
    """Number of passes directly one after another."""

    over: bool = False
    """Whether the game has ended."""

    log: list = field(default_factory=list)
    """Lines that tell the captures."""

    @property
    def current(self):
        """The player whose turn it is."""
        return self.players[self.turn]

    @property
    def remaining(self):
        """The players still in the game."""
        return [player for player in self.players if not player.out]


@dataclass
class Game:
    """A game that is being replayed."""

    header: Header
    """What the record says about the game."""

    rules: Rules
    """The rules that hold."""

    position: Position = field(init=False)
    """The present state."""

    history: list = field(default_factory=list)
    """The states before each line of play not taken back."""

    started: bool = False
    """Whether there has been a line of play, taken back or not."""

    def __post_init__(self):
        letters = "ABCD"[: self.header.player_count]
        self.position = Position(
            Board(self.header.columns, self.header.rows),
            [Player(letter, self.header.stones) for letter in letters],
        )

    # %% setting up

    def add_wall(self, cell):
        """Put a wall on a cell."""
        self.check_setup(cell)
        self.position.board.walls.add(cell)

    def add_gem(self, cell, value):
        """Put a gem on a cell."""
        self.check_setup(cell)
        self.position.board.gems[cell] = value

    def check_setup(self, cell):
        """Refuse a wall or gem that comes too late or has no room."""
        board = self.position.board
        refuse_if(self.started, "bad move")
        refuse_if(not board.contains(cell), "off board")
        refuse_if(cell in board.walls or cell in board.gems, "occupied")

    # %% lines of play

    def begin_play(self, letter, cells=()):
        """Check what all lines of play share, and remember the state before."""
        refuse_if(self.position.over, "game over")
        refuse_if(self.position.current.letter != letter, "not your turn")
        refuse_if(
            not all(self.position.board.contains(cell) for cell in cells), "off board"
        )
        self.started = True
        self.history.append(copy.deepcopy(self.position))

    def end_play(self, passed=False):
        """Count passes, find the end of the game and give the turn on."""
        position = self.position
        position.passes = position.passes + 1 if passed else 0
        sides = {self.side(player.letter) for player in position.remaining}
        position.over = position.passes == len(position.remaining) or len(sides) == 1
        position.turn = (position.turn + 1) % len(position.players)
        while position.current.out:
            position.turn = (position.turn + 1) % len(position.players)

    def place(self, letter, cell, line_number):
        """Put a new stone on the board."""
        self.begin_play(letter, [cell])
        refuse_if(not self.position.board.is_free(cell), "occupied")
        self.take_from_hand()
        self.arrive(cell, Tower(letter), line_number)
        self.end_play()

    def raise_tower(self, letter, cell):
        """Put a stone on an own tower."""
        self.begin_play(letter, [cell])
        board = self.position.board
        refuse_if(not board.is_owned(cell, letter), "not yours")
        height = board.towers[cell].height
        refuse_if(height == MAXIMUM_HEIGHT, "too high")
        self.take_from_hand()
        board.towers[cell] = Tower(letter, height + 1)
        self.end_play()

    def move(self, letter, start, target, line_number):
        """Move a tower along its row or column."""
        self.begin_play(letter, [start, target])
        board = self.position.board
        refuse_if(not board.is_owned(start, letter), "not yours")
        self.check_move(start, target)
        height = board.towers.pop(start).height
        if target in board.towers:
            height += board.towers[target].height
        self.arrive(target, Tower(letter, height), line_number)
        self.end_play()

    def check_move(self, start, target):
        """Refuse a move the tower on the start cell cannot make."""
        board = self.position.board
        tower = board.towers[start]
        reach = tower.height if self.rules.height_is_distance else 1
        refuse_if(not 1 <= start.straight_distance(target) <= reach, "too far")
        refuse_if(
            not all(board.is_free(cell) for cell in start.cells_between(target)),
            "blocked",
        )
        if self.rules.towers_join and board.is_owned(target, tower.owner):
            joined = tower.height + board.towers[target].height
            refuse_if(joined > MAXIMUM_HEIGHT, "too high")
            return
        refuse_if(not board.is_free(target), "occupied")

    def jump(self, letter, cells, line_number):
        """Carry a tower over others, hop by hop."""
        self.begin_play(letter, cells)
        board = self.position.board
        refuse_if(not board.is_owned(cells[0], letter), "not yours")
        tower = board.towers.pop(cells[0])
        for start, landing in zip(cells, cells[1:]):
            refuse_if(start.straight_distance(landing) != 2, "too far")
            between = start.cells_between(landing)[0]
            refuse_if(between not in board.towers, "nothing to jump")
            refuse_if(not board.is_free(landing), "occupied")
        self.arrive(cells[-1], tower, line_number)
        self.end_play()

    def pass_turn(self, letter):
        """Do nothing."""
        self.begin_play(letter)
        self.end_play(passed=True)

    def resign(self, letter):
        """Leave the game with all towers."""
        self.begin_play(letter)
        board = self.position.board
        self.position.current.out = True
        board.towers = {
            cell: tower for cell, tower in board.towers.items() if tower.owner != letter
        }
        self.end_play()

    def undo(self):
        """Take back the latest line of play."""
        refuse_if(not self.history, "nothing to undo")
        self.position = self.history.pop()

    def take_from_hand(self):
        """Take a stone from the hand of the player whose turn it is."""
        player = self.position.current
        refuse_if(player.hand == 0, "no stones")
        if player.hand is not None:
            player.hand -= 1

    # %% capturing

    def arrive(self, cell, tower, line_number):
        """Set a tower down and capture what it closes in."""
        board = self.position.board
        player = self.position.current
        board.towers[cell] = tower
        if not self.rules.captures:
            return
        captured = [
            cell.shifted(direction)
            for direction in DIRECTIONS
            if self.closes_in(cell, direction)
        ]
        for captured_cell in sorted(captured, key=lambda each: each.reading_order):
            victim = board.towers.pop(captured_cell)
            player.captured_stones += victim.height
            player.capture_points += self.rules.capture_points(victim.height)
            self.position.log.append(
                f"line {line_number}: {player.letter} takes {captured_cell}"
                f" from {victim.owner} height {victim.height}"
            )

    def closes_in(self, cell, direction):
        """:return: Whether the tower on the cell captures its neighbour there."""
        board = self.position.board
        arrived = board.towers[cell]
        victim = board.towers.get(cell.shifted(direction))
        if victim is None or self.side(victim.owner) == self.side(arrived.owner):
            return False
        behind = cell.shifted(direction, 2)
        if self.rules.walls_capture and behind in board.walls:
            return True
        partner = board.towers.get(behind)
        if partner is None or self.side(partner.owner) != self.side(arrived.owner):
            return False
        return (
            not self.rules.full_towers_resist
            or victim.height < MAXIMUM_HEIGHT
            or max(arrived.height, partner.height) > 1
        )

    # %% scores

    def side(self, letter):
        """:return: The letters of all who play together with this player."""
        if not self.header.teams:
            return letter
        return "AC" if letter in "AC" else "BD"

    def territory(self, owners):
        """:return: Cells of the areas that touch towers of exactly these players."""
        if not (self.position.over and self.rules.territory_scores):
            return 0
        return sum(
            area.size
            for area in self.position.board.areas()
            if area.neighbours == frozenset(owners)
        )

    def score(self, player):
        """:return: The points of a player."""
        board = self.position.board
        points = player.capture_points + self.territory(player.letter)
        for cell, tower in board.towers.items():
            if tower.owner == player.letter:
                points += tower.height + board.gems.get(cell, 0)
        if self.rules.lines_score:
            points += LINE_POINTS * board.line_count(player.letter)
        return points

    def side_members(self):
        """:return: The players still in the game for each side that is not out."""
        members = {}
        for player in self.position.remaining:
            members.setdefault(self.side(player.letter), []).append(player)
        return dict(sorted(members.items()))

    def side_score(self, side, members):
        """:return: The points of a player or of a team."""
        shared = self.territory(side) if len(side) > 1 else 0
        return shared + sum(self.score(player) for player in members)

    def winners(self):
        """:return: The sides that win."""
        results = {
            side: (
                self.side_score(side, members),
                sum(player.captured_stones for player in members),
            )
            for side, members in self.side_members().items()
        }
        best = max(results.values())
        return [side for side, result in results.items() if result == best]

    # %% where a tower can go

    def move_targets(self, start):
        """:return: The cells the tower on the start cell can move to."""
        targets = []
        for cell in self.position.board.cells():
            try:
                self.check_move(start, cell)
            except Refusal:
                continue
            targets.append(cell)
        return targets

    def jump_targets(self, start):
        """:return: The cells where a jump from the start cell can end."""
        board = self.position.board
        reached = [start]
        for cell in reached:
            for direction in DIRECTIONS:
                between = cell.shifted(direction)
                landing = cell.shifted(direction, 2)
                if (
                    between != start
                    and between in board.towers
                    and board.contains(landing)
                    and board.is_free(landing)
                    and landing not in reached
                ):
                    reached.append(landing)
        return sorted(reached[1:], key=lambda cell: cell.reading_order)
