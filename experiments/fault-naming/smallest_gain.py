"""How large a gain the test can see: made-up faults, some easy and some hard for the rival, some of the hard ones opened by a new way.

A gain of g means the new way names a share g more of all faults on average. The test flips the sign of each fault's difference at random (one-sided, 2.5%:
two ways are compared with the rival, 5% in all). usage: smallest_gain.py
"""
import numpy as np

random = np.random.default_rng(1)
HARD_SHARE, RIVAL_HARD, RIVAL_EASY, OPENED = 0.5, 0.15, 0.92, 0.85
"""From the last test: the plain reader named 20 of 40, 2 of the 20 missed ones when asked again, and 4 of 4 found ones; several tries a little more."""


def chance_seen(faults, repeats, gain, tests=2000, flips=999):
    opened = gain / (HARD_SHARE * (OPENED - RIVAL_HARD))
    seen = 0
    for _ in range(tests):
        hard = random.random(faults) < HARD_SHARE
        rival = np.where(hard, RIVAL_HARD, RIVAL_EASY)
        new = np.where(hard & (random.random(faults) < opened), OPENED, rival)
        difference = random.binomial(repeats, new) - random.binomial(repeats, rival)
        total = difference.sum()
        flipped = (random.choice((-1, 1), (flips, faults)) * difference).sum(axis=1)
        seen += (1 + (flipped >= total).sum()) / (flips + 1) <= 0.025
    return seen / tests


def way_through(faults, gain, tests=20000):
    """How often a way passes the gate on 20 hard faults, then the look after the first repeat, for a gain on all faults."""
    opened = gain / (HARD_SHARE * (OPENED - RIVAL_HARD))
    gate = random.binomial(1, np.where(random.random((tests, 20)) < opened, OPENED, RIVAL_HARD - 0.05)).sum(axis=1) >= 4
    hard = random.random((tests, faults)) < HARD_SHARE
    rival = np.where(hard, RIVAL_HARD, RIVAL_EASY)
    new = np.where(hard & (random.random((tests, faults)) < opened), OPENED, rival)
    ahead = random.binomial(1, new).sum(axis=1) > random.binomial(1, rival).sum(axis=1)
    return gate.mean(), ahead.mean()


if __name__ == "__main__":
    gains = (0.0, 0.10, 0.125, 0.15, 0.175, 0.20, 0.25, 0.30)
    print("faults repeats " + " ".join(f"{g:6.1%}" for g in gains))
    for faults in (20, 40, 50):
        for repeats in (1, 2, 3):
            print(f"{faults:6} {repeats:7} " + " ".join(f"{chance_seen(faults, repeats, g):6.2f}" for g in gains), flush=True)
    through = [way_through(50, g) for g in gains]
    print("passes the gate " + " ".join(f"{a:6.2f}" for a, _ in through))
    print("ahead after one " + " ".join(f"{b:6.2f}" for _, b in through))
