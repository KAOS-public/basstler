"""The printed form of a game."""
from cells import Cell
from scoring import player_scores, team_scores, territory, winners


def render_log(game):
    return [f"line {c.line}: {c.taker} takes {c.cell.name} "
            f"from {c.owner} height {c.height}"
            for c in game.position.captures]


def render_state(game):
    land = territory(game)
    scores = player_scores(game, land)
    sums = team_scores(game, scores, land)
    return [*_board_lines(game),
            *_score_lines(game, scores),
            *_team_lines(game, sums),
            *_tower_lines(game),
            *_end_lines(game, scores, sums)]


def _board_lines(game):
    return ["".join(_symbol(game, Cell(row, col))
                    for col in range(game.board.width))
            for row in range(game.board.height)]


def _symbol(game, cell):
    if cell in game.board.walls:
        return "#"
    if cell in game.position.towers:
        return game.position.towers[cell].owner
    return "*" if cell in game.board.gems else "."


def _score_lines(game, scores):
    return [_score_line(game, player, scores) for player in game.players]


def _score_line(game, player, scores):
    if player not in scores:
        return f"{player} out"
    hands = game.position.hands
    left = f" left {hands[player]}" if player in hands else ""
    return f"{player} {scores[player]}{left}"


def _team_lines(game, sums):
    return [f"{team} {sums.get(team, 'out')}" for team in game.teams]


def _tower_lines(game):
    return [f"tower {cell.name} {owner} {height}"
            for cell, (owner, height) in sorted(game.position.towers.items())
            if height > 1]


def _end_lines(game, scores, sums):
    if not game.is_over():
        return [f"next {game.position.turn}"]
    return ["over", " ".join(["winner", *winners(game, scores, sums)])]
