"""Command line of the referee."""

import os
import sys

from board import Cell
from game import Refusal, refuse_if
from record import RecordReader
from rules import Rules


def report(game, with_log):
    """:return: The lines that show a game."""
    position = game.position
    lines = list(position.log) if with_log else []
    lines += position.board.picture()
    for player in position.players:
        if player.out:
            lines.append(f"{player.letter} out")
            continue
        hand = "" if player.hand is None else f" left {player.hand}"
        lines.append(f"{player.letter} {game.score(player)}{hand}")
    if game.header.teams:
        members = game.side_members()
        for team in ("AC", "BD"):
            result = game.side_score(team, members[team]) if team in members else "out"
            lines.append(f"{team} {result}")
    for cell, tower in position.board.sorted_towers():
        if tower.height > 1:
            lines.append(f"tower {cell} {tower.owner} {tower.height}")
    if not position.over:
        return lines + [f"next {position.current.letter}"]
    lines.append("over")
    if game.rules.names_winner:
        lines.append("winner " + " ".join(game.winners()))
    return lines


def reach(game, cell_text):
    """:return: The lines that tell where the tower on a cell can go."""
    board = game.position.board
    cell = Cell.parse(cell_text)
    refuse_if(cell is None or not board.contains(cell), "bad cell")
    refuse_if(cell not in board.towers, "no tower")
    answers = {"move": game.move_targets(cell), "jump": game.jump_targets(cell)}
    return [
        f"{word} {' '.join(str(target) for target in targets) or '-'}"
        for word, targets in answers.items()
    ]


def main(arguments):
    """:return: The exit code."""
    is_replay = arguments in (["replay"], ["replay", "--log"])
    if not is_replay and not (len(arguments) == 2 and arguments[0] == "reach"):
        print("usage: main.py replay [--log] | reach CELL")
        return 2
    rules = Rules(int(os.environ.get("REFERENCE_STEP", "24")))
    try:
        game = RecordReader(rules).replay(sys.stdin.read())
        if is_replay:
            lines = report(game, with_log=len(arguments) == 2)
        else:
            lines = reach(game, arguments[1])
    except Refusal as refusal:
        print(refusal)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
