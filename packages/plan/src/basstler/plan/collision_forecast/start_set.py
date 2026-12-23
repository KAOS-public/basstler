"""
Choosing which work to start beside the work already running.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from basstler.plan.collision_forecast.change_forecast import ChangeForecast

# %% results


@dataclass(frozen=True, kw_only=True)
class ForecastCollision:
    """
    Two pieces of work that will probably change the same code.
    """

    candidate: ChangeForecast
    """
    The work that could be started.
    """

    obstacle: ChangeForecast
    """
    The running or chosen work it collides with.
    """

    risk: float
    """
    :meth:`ChangeForecast.collision_risk` of the two.
    """

    named_path_count: int = 3
    """
    How many of the files both change :attr:`shared_paths` names.
    """

    @property
    def shared_paths(self) -> tuple[PurePosixPath, ...]:
        """
        The files both will most likely change, likeliest first.
        """
        return self.candidate.likeliest_shared_paths(
            other=self.obstacle, count=self.named_path_count
        )


@dataclass(frozen=True, kw_only=True)
class StartSet:
    """
    The work to start now, and why the rest waits.
    """

    chosen: tuple[ChangeForecast, ...]
    """
    The work to start, in the order it was offered.
    """

    left_out: tuple[ForecastCollision, ...]
    """
    For each other candidate that collides, its likeliest collision.
    """

    not_needed: tuple[ChangeForecast, ...]
    """
    The candidates that collide with nothing chosen, left out because enough was chosen.
    """


# %% choosing


@dataclass(frozen=True, kw_only=True)
class StartSetChooser:
    """
    Finds the most work that can probably run at the same time.
    """

    highest_risk: float = 0.9
    """
    The highest risk of a collision at which two pieces of work still run side by side.
    """

    def collision(
        self, *, candidate: ChangeForecast, others: Sequence[ChangeForecast]
    ) -> ForecastCollision | None:
        """
        :param candidate: Work that could be started.
        :param others: Work it would run beside.
        :return: Its likeliest collision, ``None`` when none is likely enough to wait.
        """
        likeliest = max(
            (
                ForecastCollision(
                    candidate=candidate,
                    obstacle=other,
                    risk=candidate.collision_risk(other=other),
                )
                for other in others
            ),
            key=lambda collision: collision.risk,
            default=None,
        )
        if likeliest is None or likeliest.risk <= self.highest_risk:
            return None
        return likeliest

    def choose(
        self,
        *,
        candidates: Sequence[ChangeForecast],
        running: Sequence[ChangeForecast],
        count: int,
    ) -> StartSet:
        """
        :param candidates: The work that could be started, most wanted first.
        :param running: The work already running.
        :param count: How much to start at most.
        :return: The largest set, up to *count*, in which nothing probably collides;
            among sets of that size the one with the most wanted work.
        """
        startable = [
            candidate
            for candidate in candidates
            if self.collision(candidate=candidate, others=running) is None
        ]
        compatible = {
            position: {
                other
                for other in range(position + 1, len(startable))
                if self.collision(
                    candidate=startable[position], others=[startable[other]]
                )
                is None
            }
            for position in range(len(startable))
        }
        positions = self.largest_compatible(
            offered=list(compatible), compatible=compatible, count=count
        )
        chosen = tuple(startable[position] for position in positions)
        rest = [candidate for candidate in candidates if candidate not in chosen]
        collisions = {
            candidate.work.label: self.collision(
                candidate=candidate, others=[*running, *chosen]
            )
            for candidate in rest
        }
        return StartSet(
            chosen=chosen,
            left_out=tuple(
                collision for collision in collisions.values() if collision is not None
            ),
            not_needed=tuple(
                candidate
                for candidate in rest
                if collisions[candidate.work.label] is None
            ),
        )

    def largest_compatible(
        self, *, offered: Sequence[int], compatible: dict[int, set[int]], count: int
    ) -> tuple[int, ...]:
        """
        :param offered: The positions to choose from, in order.
        :param compatible: The later positions each position can run beside.
        :param count: How many to choose at most.
        :return: The first largest choice of positions that can all run together.
        """
        best: tuple[int, ...] = ()
        for index, position in enumerate(offered):
            if len(best) == count or len(offered) - index <= len(best):
                break
            following = [
                other for other in offered[index + 1 :] if other in compatible[position]
            ]
            found = (
                position,
                *self.largest_compatible(
                    offered=following, compatible=compatible, count=count - 1
                ),
            )
            if len(found) > len(best):
                best = found
        return best
