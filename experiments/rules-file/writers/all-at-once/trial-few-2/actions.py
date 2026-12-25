"""The lines of play: what each verb does to the game."""
from capture import capture_from
from movement import check_hop, check_move
from state import MAX_HEIGHT, Refused, Tower


def play(game, player, verb, cells, line):
    """Apply one correctly written line of play, or raise Refused."""
    _check_turn(game, player, cells)
    before = game.position.copy()
    ACTIONS[verb](game, player, cells, line)
    game.history.append(before)
    game.started = True
    _advance_turn(game)


def undo(game):
    if not game.history:
        raise Refused("nothing to undo")
    game.position = game.history.pop()


def _check_turn(game, player, cells):
    if game.is_over():
        raise Refused("game over")
    if player != game.position.turn:
        raise Refused("not your turn")
    if not all(game.board.contains(cell) for cell in cells):
        raise Refused("off board")


def _advance_turn(game):
    order = game.players
    start = order.index(game.position.turn) + 1
    following = order[start:] + order[:start]
    game.position.turn = next(
        (p for p in following if p not in game.position.out),
        game.position.turn)


def _own_tower(game, player, cell):
    tower = game.position.towers.get(cell)
    if tower is None or tower.owner != player:
        raise Refused("not yours")
    return tower


def _spend_stone(game, player):
    hands = game.position.hands
    if player not in hands:
        return
    if not hands[player]:
        raise Refused("no stones")
    hands[player] -= 1


def _arrive(game, cell, tower, line):
    game.position.towers[cell] = tower
    game.position.passes = 0
    capture_from(game, cell, line)


def _place(game, player, cells, line):
    cell = cells[0]
    if not game.is_free(cell):
        raise Refused("occupied")
    _spend_stone(game, player)
    _arrive(game, cell, Tower(player, 1), line)


def _raise(game, player, cells, line):
    tower = _own_tower(game, player, cells[0])
    if tower.height >= MAX_HEIGHT:
        raise Refused("too high")
    _spend_stone(game, player)
    game.position.towers[cells[0]] = Tower(player, tower.height + 1)
    game.position.passes = 0


def _move(game, player, cells, line):
    start, end = cells
    tower = _own_tower(game, player, start)
    check_move(game, start, end)
    towers = game.position.towers
    del towers[start]
    joined = towers[end].height if end in towers else 0
    _arrive(game, end, Tower(player, tower.height + joined), line)


def _jump(game, player, cells, line):
    start = cells[0]
    tower = _own_tower(game, player, start)
    for here, there in zip(cells, cells[1:]):
        check_hop(game, here, there, start)
    del game.position.towers[start]
    _arrive(game, cells[-1], tower, line)


def _pass(game, player, cells, line):
    game.position.passes += 1


def _resign(game, player, cells, line):
    position = game.position
    position.out.add(player)
    position.towers = {cell: tower for cell, tower in position.towers.items()
                       if tower.owner != player}
    position.passes = 0


ACTIONS = {"place": _place, "raise": _raise, "move": _move, "jump": _jump,
           "pass": _pass, "resign": _resign}
