"""Where towers can move and jump."""
from cells import DIRECTIONS
from state import MAX_HEIGHT, Refused


def check_move(game, start, end):
    """Refuse the move of the tower on `start` to `end` if it is illegal."""
    tower = game.position.towers[start]
    rows, cols = end.row - start.row, end.col - start.col
    distance = abs(rows) + abs(cols)
    if (rows and cols) or not 1 <= distance <= tower.height:
        raise Refused("too far")
    direction = (_sign(rows), _sign(cols))
    if not all(game.is_free(start.step(direction, i))
               for i in range(1, distance)):
        raise Refused("blocked")
    _check_target(game, tower, end)


def _check_target(game, tower, end):
    other = game.position.towers.get(end)
    if end in game.board.walls or (other and other.owner != tower.owner):
        raise Refused("occupied")
    if other and other.height + tower.height > MAX_HEIGHT:
        raise Refused("too high")


def _sign(number):
    return (number > 0) - (number < 0)


def check_hop(game, start, end, lifted):
    """Refuse one hop of the tower that was lifted from the cell `lifted`."""
    rows, cols = end.row - start.row, end.col - start.col
    if sorted((abs(rows), abs(cols))) != [0, 2]:
        raise Refused("too far")
    between = start.step((rows // 2, cols // 2))
    if between == lifted or between not in game.position.towers:
        raise Refused("nothing to jump")
    if end != lifted and not game.is_free(end):
        raise Refused("occupied")


def move_targets(game, start):
    height = game.position.towers[start].height
    ends = (start.step(direction, distance) for direction in DIRECTIONS
            for distance in range(1, height + 1))
    return [end for end in ends
            if game.board.contains(end)
            and _allows(check_move, game, start, end)]


def jump_targets(game, start):
    """All cells on which one or more hops from `start` could end."""
    reached, waiting = {start}, [start]
    while waiting:
        cell = waiting.pop()
        for direction in DIRECTIONS:
            end = cell.step(direction, 2)
            if end not in reached and game.board.contains(end) \
                    and _allows(check_hop, game, cell, end, start):
                reached.add(end)
                waiting.append(end)
    return reached - {start}


def _allows(check, *args):
    try:
        check(*args)
    except Refused:
        return False
    return True
