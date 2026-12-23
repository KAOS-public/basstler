"""Which jobs follow which, and how long the chains are that they form.

In a chain each job is a direct dependency of the next. A graph is a list that
holds, for each position of a job in the text, the positions that its arrows
lead to. Nothing here recurses, so that long chains of jobs are no problem.
"""

from collections import defaultdict


def positions_of_dependents(jobs):
    """Map each name to the positions of the jobs that depend on it."""
    dependents = defaultdict(list)
    for position, job in enumerate(jobs):
        for dependency in job.dependencies:
            dependents[dependency].append(position)
    return dependents


def dependent_graph(jobs):
    """Lead from each job to the jobs that depend on it."""
    dependents = positions_of_dependents(jobs)
    return [dependents[job.name] for job in jobs]


def finishing_order(graph):
    """Return all positions in the order a depth-first search leaves them."""
    seen = set()
    order = []
    for root in range(len(graph)):
        if root in seen:
            continue
        seen.add(root)
        path = [(root, iter(graph[root]))]
        while path:
            position, untried = path[-1]
            step = next((other for other in untried if other not in seen), None)
            if step is None:
                path.pop()
                order.append(position)
            else:
                seen.add(step)
                path.append((step, iter(graph[step])))
    return order


def longest_sums(jobs, dependents):
    """Return for each job the greatest sum of a chain that starts with it."""
    sums = [0] * len(jobs)
    # Without cycles, all dependents of a job are finished before the job is.
    for position in finishing_order(dependents):
        following = (sums[other] for other in dependents[position])
        sums[position] = jobs[position].length + max(following, default=0)
    return sums
