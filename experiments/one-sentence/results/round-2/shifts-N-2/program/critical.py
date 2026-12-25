"""Finding the critical chain: the dependent jobs that take longest together.

A chain is a row of jobs in which each one is a direct dependency of the next.
"""

from cycles import finishing_order, reversed_graph


def critical_chain(jobs):
    """Return the jobs of the chain with the greatest sum of lengths.

    Of chains with equal sums, the one taking the job standing earlier in the
    text where they first differ is returned. The jobs must have no unknown
    dependencies and no circles.
    """
    by_name = {job.name: job for job in jobs}  # in the order of the text
    # Each list of dependents is in the order of the text.
    dependents = reversed_graph(dependency_graph(jobs))
    sums = remaining_chains(jobs)
    chain = []
    candidates = list(by_name)
    while candidates:
        # max returns the first of equal ones, which stands earliest.
        name = max(candidates, key=sums.__getitem__)
        chain.append(by_name[name])
        candidates = dependents[name]
    return chain


def remaining_chains(jobs):
    """Map each name to the greatest sum of a chain that starts with its job.

    The jobs must have no unknown dependencies and no circles.
    """
    by_name = {job.name: job for job in jobs}
    graph = dependency_graph(jobs)
    dependents = reversed_graph(graph)
    sums = {}
    # Reversed, every job comes after all the jobs that depend on it.
    for name in reversed(finishing_order(graph)):
        rest = max((sums[other] for other in dependents[name]), default=0)
        sums[name] = by_name[name].length + rest
    return sums


def dependency_graph(jobs):
    """Map each job name to the names it depends on, as cycles takes them."""
    return {job.name: job.dependencies for job in jobs}
