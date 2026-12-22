"""
What the source alone proves about letting a cube go over its hole, what a simulated drop
costs, and what a learned model gains from being told the geometry.

The dimensions are those of coraplex_tracy_montessori_demo. The scene is one cube and one
hole, without a robot, so its success rates say nothing about the real demo.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import mujoco
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

HOLE = 0.032
"""
Side of the square hole in metres, read off the board's mesh.
"""

CUBE = 0.03
"""
Edge of the cube in metres, ``cube_edge_length``.
"""

LID_THICKNESS = 0.008
"""
Thickness of the lid in metres, read off the mesh.
"""

GRAVITY = 9.81
"""
Acceleration of a falling piece, in metres per second squared.
"""

SPREAD = np.array([0.0015, 0.0015, math.radians(3), math.radians(3), 0.02])
"""
Assumed standard deviations of the release: sideways x and y in metres, turn and tilt in
radians, sideways speed in metres per second. Guesses, not measurements of Tracy.
"""


# %% what follows from the source


def turn_limit() -> float:
    """
    :return: The largest turn, in radians, at which a centred, level cube still fits.
    """
    return math.asin(HOLE / CUBE / math.sqrt(2)) - math.pi / 4


def drift_speed_limit(release_height: float) -> float:
    """
    :return: The largest sideways speed at which a centred, level cube drifts less than
        its clearance before it reaches the lid.
    """
    return (HOLE - CUBE) / 2 / math.sqrt(2 * release_height / GRAVITY)


def margin(releases: np.ndarray) -> np.ndarray:
    """
    :param releases: Height, x, y, turn, tilt and speed along x of each release.
    :return: The clearance left, in metres, once the cube reaches the lid; negative where
        its outline overlaps the lid.
    """
    height, x, y, turn, tilt, speed = releases.T
    turned = CUBE / 2 * (np.cos(turn) + np.abs(np.sin(turn)))
    tilted = turned + CUBE / 2 * np.abs(np.sin(tilt))
    drift = np.abs(x + speed * np.sqrt(2 * height / GRAVITY))
    return HOLE / 2 - np.maximum(tilted + drift, turned + np.abs(y))


# %% simulated drops


@dataclass
class DropSimulation:
    """
    One cube falling onto a lid with one square hole.
    """

    seconds: float = 0.5
    """
    How long each drop is simulated.
    """

    def __post_init__(self) -> None:
        """
        Build the scene.
        """
        half, thick, wide = HOLE / 2, LID_THICKNESS / 2, 0.03
        walls = "".join(
            f'<geom type="box" size="{sx} {sy} {thick}" pos="{px} {py} {-thick}"/>'
            for sx, sy, px, py in (
                (wide, half + 2 * wide, half + wide, 0),
                (wide, half + 2 * wide, -half - wide, 0),
                (half, wide, 0, half + wide),
                (half, wide, 0, -half - wide),
            )
        )
        self.model = mujoco.MjModel.from_xml_string(f"""<mujoco>
            <option timestep="0.001"/>
            <default><geom solref="0.002 1" solimp="0.99 0.999 0.001"/></default>
            <worldbody>{walls}<body><freejoint/>
            <geom type="box" size="{CUBE / 2} {CUBE / 2} {CUBE / 2}" density="700"/>
            </body></worldbody></mujoco>""")
        self.data = mujoco.MjData(self.model)

    def falls_through(self, release: np.ndarray) -> bool:
        """
        :return: Whether the cube's centre ends below the lid.
        """
        height, x, y, turn, tilt, speed = release
        mujoco.mj_resetData(self.model, self.data)
        self.data.qpos[:3] = x, y, height + CUBE / 2
        turned = np.array([math.cos(turn / 2), 0, 0, math.sin(turn / 2)])
        tilted = np.array([math.cos(tilt / 2), 0, math.sin(tilt / 2), 0])
        mujoco.mju_mulQuat(self.data.qpos[3:7], turned, tilted)
        self.data.qvel[0] = speed
        for _ in range(int(self.seconds / self.model.opt.timestep)):
            mujoco.mj_step(self.model, self.data)
        return bool(self.data.qpos[2] < -LID_THICKNESS)


# %% the study


def draw(
    generator: np.random.Generator, count: int, height: float | None = None
) -> np.ndarray:
    """
    :param height: The release height in metres, drawn between 2 and 30 mm when ``None``.
    :return: Releases with the assumed spread.
    """
    heights = (
        generator.uniform(0.002, 0.03, count)
        if height is None
        else np.full(count, height)
    )
    return np.column_stack([heights, generator.normal(0, SPREAD, (count, len(SPREAD)))])


def main() -> None:
    """
    Print every number the page reports.
    """
    generator = np.random.default_rng(20261222)
    print("clearance per side, mm:", round((HOLE - CUBE) / 2 * 1000, 2))
    print("turn limit, degrees:", round(math.degrees(turn_limit()), 2))
    for height in (0.005, 0.01):
        print(
            f"drift speed limit from {height} m, mm/s:",
            round(drift_speed_limit(height) * 1000, 1),
        )

    simulation = DropSimulation()
    releases = draw(generator, 4000)
    started = time.perf_counter()
    outcomes = np.array([simulation.falls_through(release) for release in releases])
    spent = time.perf_counter() - started
    print("drops:", len(releases), "seconds each:", round(spent / len(releases), 5))
    print("fell through:", outcomes.mean().round(3))
    positive = margin(releases) > 0
    print("margin positive:", positive.mean().round(3))
    print(
        "fell through where the margin is positive:",
        outcomes[positive].mean().round(3),
        positive.sum(),
    )
    print(
        "fell through where it is negative:",
        outcomes[~positive].mean().round(3),
        (~positive).sum(),
    )

    for height in (0.005, 0.01):
        paired = draw(np.random.default_rng(7), 1500, height)
        rate = np.mean([simulation.falls_through(release) for release in paired])
        print(f"fell through from {height} m:", round(float(rate), 3))

    test = slice(2000, 4000)
    print("trials | tree on raw inputs | logistic on raw sizes | told the margin")
    for trials in (10, 30, 100, 300, 1000):
        scores = []
        for repeat in range(30):
            chosen = np.random.default_rng(repeat).choice(2000, trials, replace=False)
            if len(set(outcomes[chosen])) < 2:
                continue
            row = []
            for model, features in (
                (DecisionTreeClassifier(min_samples_leaf=3, random_state=0), releases),
                (LogisticRegression(max_iter=1000), np.abs(releases) / [0.01, *SPREAD]),
                (LogisticRegression(max_iter=1000), margin(releases)[:, None] * 1000),
            ):
                model.fit(features[chosen], outcomes[chosen])
                row.append(model.score(features[test], outcomes[test]))
            scores.append(row)
        print(trials, np.mean(scores, axis=0).round(3), "of", len(scores), "repeats")
    print(
        "always the commoner answer:",
        max(outcomes[test].mean(), 1 - outcomes[test].mean()).round(3),
    )


if __name__ == "__main__":
    main()
