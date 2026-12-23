"""Chains of jobs, and the critical one: that with the greatest sum of lengths.

In a chain each job is a direct dependency of the next. Only lengths and
dependencies count here.
"""

from cycles import finishing_order, reverse


def longest_chains(jobs):
    """For each job, the chain with the greatest sum of those starting at it.

    Returns two dicts by name: the sum of that chain, and the name of the next
    job in it, None at its end. Of several such chains, the next job is the one
    standing first in the text. The jobs must not wait for each other in a
    circle.
    """
    by_name = {job.name: job for job in jobs}
    graph = {job.name: job.needs for job in jobs}
    dependents = reverse(graph)  # each list in the order of the text
    total = {}
    following = {}
    # Backwards, so that all dependents of a job are done before the job itself.
    # No sum is 0, so None, standing for the end of a chain, never has one.
    for name in reversed(finishing_order(graph)):
        # `max` takes the first of equals.
        following[name] = max(dependents[name], key=total.get, default=None)
        total[name] = by_name[name].minutes + total.get(following[name], 0)
    return total, following


def critical_chain(jobs):
    """The jobs of the critical chain, first to last; empty without jobs.

    Of several chains with the greatest sum, the one whose job stands earlier in
    the text at the first place where they differ. The jobs must not wait for
    each other in a circle.
    """
    by_name = {job.name: job for job in jobs}  # in the order of the text
    total, following = longest_chains(jobs)

    chain = []
    name = max(by_name, key=total.get, default=None)
    while name is not None:
        chain.append(by_name[name])
        name = following[name]
    return chain


def format_chain(chain):
    """A line `<name> <length>` for each job, then `total <sum>`."""
    lines = [f"{job.name} {job.minutes}" for job in chain]
    lines.append(f"total {sum(job.minutes for job in chain)}")
    return "".join(f"{line}\n" for line in lines)
