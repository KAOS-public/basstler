"""The critical chain: the dependent jobs that take longest, one after another.

In a chain each job is a direct dependency of the next. Jobs are handled by
their positions in the text, as in graph.py, and nothing here recurses.
"""

from graph import dependent_graph, longest_sums


def first_with_greatest(positions, sums):
    """Return the first of the positions with the greatest sum, or None."""
    return max(positions, key=sums.__getitem__, default=None)


def critical_chain(jobs):
    """Return the jobs of the chain with the greatest sum, first to last.

    Of equal chains, the one is taken whose jobs stand earlier in the text, as
    decided by the first job in which they differ. The jobs have no cycle.
    """
    dependents = dependent_graph(jobs)  # each list in the order of the text
    sums = longest_sums(jobs, dependents)
    chain = []
    position = first_with_greatest(range(len(jobs)), sums)
    while position is not None:
        chain.append(jobs[position])
        position = first_with_greatest(dependents[position], sums)
    return chain


def chain_lines(jobs):
    """Return the lines that show the critical chain and its sum."""
    chain = critical_chain(jobs)
    lines = [f"{job.name} {job.length}" for job in chain]
    lines.append(f"total {sum(job.length for job in chain)}")
    return lines
