"""How often would the planned test show a real difference? usage: python3 power.py

A program has a mean number of mistakes per run, drawn from a gamma distribution whose spread is that of the plain and careful
runs of experiments/one-sentence (shape 3.4). A run's mistakes are drawn from it (Poisson). The better way avoids each mistake
with a fixed chance. The test is the one of the plan: the exact sign-flip test on the differences of the programs, two-sided.
"""

import math
import random
from functools import lru_cache

SHAPE = 3.4
TRIALS = 3000
LEVEL = 0.05 / 3


def poisson(chance, mean):
    limit, count, product = math.exp(-mean), 0, chance.random()
    while product > limit:
        count, product = count + 1, product * chance.random()
    return count


@lru_cache(maxsize=None)
def sums_of_signs(differences):
    """How many choices of signs give each sum."""
    ways = {0: 1}
    for size in differences:
        after = {}
        for total, number in ways.items():
            for sign in (size, -size):
                after[total + sign] = after.get(total + sign, 0) + number
        ways = after
    return ways


def is_shown(differences, level):
    ways = sums_of_signs(tuple(sorted(abs(d) for d in differences if d)))
    seen = abs(sum(differences))
    return sum(n for total, n in ways.items() if abs(total) >= seen) / sum(ways.values()) <= level


def power(programs, mean, avoided, level, runs=1, seed=1):
    chance = random.Random(seed)
    shown = 0
    for _ in range(TRIALS):
        differences = []
        for _ in range(programs):
            rate = chance.gammavariate(SHAPE, mean / SHAPE)
            differences.append(sum(poisson(chance, rate) - poisson(chance, rate * (1 - avoided)) for _ in range(runs)))
        shown += is_shown(differences, level)
    return shown / TRIALS


def smallest_avoided(programs, mean, wanted=0.8):
    """The smallest share of avoided mistakes, in steps of 5 percent, that is shown with the wanted chance."""
    return next((f"{share}%" for share in range(30, 101, 5) if power(programs, mean, share / 100, LEVEL) >= wanted), "none")


def main():
    print(f"Level {LEVEL:.4f}: 0.05 shared by three comparisons, the strictest step of Holm's rule.\n")
    sizes = (8, 12, 16, 24)
    print("Smallest share of the weaker way's mistakes that the better way must avoid, to be shown in 4 of 5 experiments:\n")
    print("| mistakes per run of the weaker way | " + " | ".join(f"{n} programs" for n in sizes) + " |")
    print("|---|" + "---|" * len(sizes))
    for mean in (1, 1.5, 2, 3):
        print(f"| {mean} | " + " | ".join(smallest_avoided(n, mean) for n in sizes) + " |", flush=True)
    print("\nMost ties that still allow a result, when all other programs differ by the same amount in one direction:")
    for n in sizes:
        print(f"- {n} programs:", max(ties for ties in range(n) if is_shown([1] * (n - ties), LEVEL)))
    print("\nNo difference at all, 16 programs, mean 2, shown by accident in", f"{power(16, 2, 0, LEVEL):.1%}")
    print("\nFirst step, 4 programs with the stored requests: chance of at least 6 broken rules, in at least 3 programs")
    chance = random.Random(1)
    for mean in (0.5, 1, 1.5, 2, 3):
        passed = 0
        for _ in range(20000):
            counts = [poisson(chance, chance.gammavariate(SHAPE, mean / SHAPE)) for _ in range(4)]
            passed += sum(counts) >= 6 and sum(c > 0 for c in counts) >= 3
        print(f"- true mean {mean}: {passed / 20000:.0%}")


if __name__ == "__main__":
    main()
