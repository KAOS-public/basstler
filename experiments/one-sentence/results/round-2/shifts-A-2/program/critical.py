"""The critical chain: the row of dependent jobs that takes longest.

In a chain each job is a direct dependency of the next. Nothing here
recurses, so chains of any length can be followed.
"""

from graphlib import TopologicalSorter

from cycles import reverse


def remaining_chains(jobs):
    """Map each job name to the greatest sum of a chain that starts with it.

    The jobs must have no cycle.
    """
    graph = {job.name: job.dependencies for job in jobs}
    dependents = reverse(graph)
    lengths = {job.name: job.length for job in jobs}
    sums = {}
    for name in reversed(tuple(TopologicalSorter(graph).static_order())):
        following = max((sums[other] for other in dependents[name]), default=0)
        sums[name] = lengths[name] + following
    return sums


def critical_chain(jobs):
    """Return the jobs of the chain with the greatest sum, first to last.

    Of chains with the same sum, the one whose jobs stand earliest in the
    text is taken, compared from the first job on. The jobs must be in the
    order of the text and have no cycle.
    """
    by_name = {job.name: job for job in jobs}
    # The dependents of each name are in the order of the text.
    dependents = reverse({job.name: job.dependencies for job in jobs})
    sums = remaining_chains(jobs)
    chain = []
    candidates = list(by_name)
    while candidates:
        # max returns the first of equals: the earliest in the text.
        name = max(candidates, key=sums.get)
        chain.append(by_name[name])
        candidates = dependents[name]
    return chain
