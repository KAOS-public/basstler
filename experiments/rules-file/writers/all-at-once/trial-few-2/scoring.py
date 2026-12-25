"""Scores, territory and the winner."""
from cells import DIRECTIONS


def areas(game):
    """Every connected group of free cells with the owners it touches."""
    unseen = {cell for cell in game.board.cells() if game.is_free(cell)}
    while unseen:
        yield _flood(game, unseen.pop(), unseen)


def _flood(game, first, unseen):
    size, owners, waiting = 0, set(), [first]
    while waiting:
        cell = waiting.pop()
        size += 1
        for direction in DIRECTIONS:
            near = cell.step(direction)
            if near in game.position.towers:
                owners.add(game.position.towers[near].owner)
            elif near in unseen:
                unseen.remove(near)
                waiting.append(near)
    return size, owners


def territory(game):
    """The points for land, by player and by team."""
    points = dict.fromkeys([*game.players, *game.teams], 0)
    if not game.is_over():
        return points
    for size, owners in areas(game):
        if len(owners) == 1:
            points[next(iter(owners))] += size
        for team in game.teams:
            if owners == set(team):
                points[team] += size
    return points


def player_scores(game, land):
    position = game.position
    scores = {player: land[player] for player in game.active()}
    for cell, (owner, height) in position.towers.items():
        scores[owner] += height + game.board.gems.get(cell, 0)
    for capture in position.captures:
        if capture.taker in scores:
            scores[capture.taker] += capture.height ** 2
    return scores


def team_scores(game, scores, land):
    """The sum of each team that still has a member in the game."""
    return {team: land[team] + sum(scores.get(p, 0) for p in team)
            for team in game.teams if set(team) - game.position.out}


def winners(game, scores, sums):
    """The best teams, or the best players if there are no teams."""
    totals = sums if game.teams else scores
    ranks = {name: (total, _captured_stones(game, name))
             for name, total in totals.items()}
    best = max(ranks.values())
    return [name for name, rank in ranks.items() if rank == best]


def _captured_stones(game, members):
    """Stones captured by those of `members` who are still in the game."""
    active = set(members) & set(game.active())
    return sum(c.height for c in game.position.captures if c.taker in active)
