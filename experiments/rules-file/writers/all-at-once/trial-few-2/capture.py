"""Capturing with the tower that has just arrived."""
from cells import DIRECTIONS
from state import MAX_HEIGHT, Capture


def capture_from(game, cell, line):
    towers = game.position.towers
    taken = sorted(
        cell.step(direction) for direction in DIRECTIONS
        if _closes_in(game, cell, direction))
    player = towers[cell].owner
    for middle in taken:
        owner, height = towers.pop(middle)
        game.position.captures.append(
            Capture(line, player, middle, owner, height))


def _closes_in(game, cell, direction):
    towers = game.position.towers
    arrived = towers[cell]
    middle = towers.get(cell.step(direction))
    other = towers.get(cell.step(direction, 2))
    if middle is None or other is None:
        return False
    side = game.allies(arrived.owner)
    if middle.owner in side or other.owner not in side:
        return False
    return middle.height < MAX_HEIGHT or max(arrived.height, other.height) > 1
