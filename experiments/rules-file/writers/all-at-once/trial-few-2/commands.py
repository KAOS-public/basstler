"""The commands of the program; each returns its output and exit code."""
from cells import parse_cell
from movement import jump_targets, move_targets
from output import render_log, render_state
from record import RecordError, replay

USAGE = "usage: main.py replay [--log] | reach CELL\n"


def run(args, text):
    command = _choose(args)
    if command is None:
        return USAGE, 2
    try:
        game = replay(text)
    except RecordError as error:
        return _text([str(error)]), 1
    lines, code = command(game)
    return _text(lines), code


def _choose(args):
    if args == ["replay"]:
        return lambda game: (render_state(game), 0)
    if args == ["replay", "--log"]:
        return lambda game: (render_log(game) + render_state(game), 0)
    if len(args) == 2 and args[0] == "reach":
        return lambda game: _reach(game, args[1])
    return None


def _reach(game, name):
    cell = parse_cell(name)
    if cell is None or not game.board.contains(cell):
        return ["bad cell"], 1
    if cell not in game.position.towers:
        return ["no tower"], 1
    return [_listing("move", move_targets(game, cell)),
            _listing("jump", jump_targets(game, cell))], 0


def _listing(word, cells):
    names = " ".join(cell.name for cell in sorted(cells))
    return f"{word} {names or '-'}"


def _text(lines):
    return "".join(line + "\n" for line in lines)
