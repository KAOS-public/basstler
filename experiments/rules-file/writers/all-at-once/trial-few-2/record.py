"""Reading a record and replaying it line by line."""
import re

from actions import play, undo
from cells import parse_cell
from state import PLAYERS, Board, Game, Refused

HEADER = re.compile(
    r"players (?P<players>4(?P<teams> teams)?|[23])"
    r"( size (?P<width>[3-9])x(?P<height>[3-9]))?"
    r"( stones (?P<stones>50|[1-4][0-9]|[1-9]))?")
# verb: the fewest and the most cells that follow it
CELL_COUNTS = {"place": (1, 1), "raise": (1, 1), "move": (2, 2),
               "jump": (2, None), "pass": (0, 0), "resign": (0, 0)}
GEM_VALUES = tuple("123456789")


class RecordError(Exception):
    def __init__(self, line, reason):
        super().__init__(f"line {line}: {reason}")


def replay(text):
    """The game after the whole record, or RecordError at the first fault."""
    lines = [(number, line)
             for number, line in enumerate(text.split("\n"), 1)
             if line.strip(" ") and not line.startswith("#")]
    if not lines:
        raise RecordError(1, "bad header")
    game = _new_game(*lines[0])
    for number, line in lines[1:]:
        try:
            _apply(game, line, number)
        except Refused as refusal:
            raise RecordError(number, refusal) from refusal
    return game


def _new_game(number, line):
    header = HEADER.fullmatch(line)
    if header is None:
        raise RecordError(number, "bad header")
    board = Board(int(header["width"] or 5), int(header["height"] or 5))
    stones = header["stones"]
    return Game(int(header["players"][0]), board, bool(header["teams"]),
                None if stones is None else int(stones))


def _apply(game, line, number):
    words = line.split(" ")
    if words == ["undo"]:
        undo(game)
    elif words[0] == "wall":
        _add_wall(game, words[1:])
    elif words[0] == "gem":
        _add_gem(game, words[1:])
    else:
        play(game, *_parse_play(words), number)


def _parse_play(words):
    if len(words) < 2 or words[0] not in tuple(PLAYERS) \
            or words[1] not in CELL_COUNTS:
        raise Refused("bad move")
    player, verb, *rest = words
    fewest, most = CELL_COUNTS[verb]
    cells = [parse_cell(word) for word in rest]
    too_many = most is not None and len(cells) > most
    if len(cells) < fewest or too_many or None in cells:
        raise Refused("bad move")
    return player, verb, cells


def _setup_cell(game, words):
    """The cell of a wall or gem line, after the checks both share."""
    cell = parse_cell(words[0]) if words else None
    if cell is None or game.started:
        raise Refused("bad move")
    return cell


def _check_bare(game, cell):
    if not game.board.contains(cell):
        raise Refused("off board")
    if cell in game.board.walls or cell in game.board.gems:
        raise Refused("occupied")


def _add_wall(game, words):
    cell = _setup_cell(game, words)
    if len(words) != 1:
        raise Refused("bad move")
    _check_bare(game, cell)
    game.board.walls.add(cell)


def _add_gem(game, words):
    cell = _setup_cell(game, words)
    if len(words) != 2 or words[1] not in GEM_VALUES:
        raise Refused("bad move")
    _check_bare(game, cell)
    game.board.gems[cell] = int(words[1])
