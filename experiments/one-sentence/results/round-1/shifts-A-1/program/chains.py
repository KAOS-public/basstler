"""Chains of jobs, in which each job is a direct dependency of the next."""
from backlog import dependents_by_name, in_dependency_order


def critical_chain(jobs):
    """Return the chain with the greatest sum of lengths, from first to last job.

    Among several such chains, the one whose jobs stand earliest in the list,
    compared from the first job on. There must be no cycle.
    """
    dependents = dependents_by_name(jobs)
    sums = remaining_chains(jobs)
    chain = []
    candidates = jobs
    while candidates:
        # max takes the first of equals, and candidates keep the list's order.
        # Lengths are positive, so the chain goes on as long as it can.
        job = max(candidates, key=lambda candidate: sums[candidate.name])
        chain.append(job)
        candidates = [jobs[i] for i in dependents[job.name]]
    return chain


def remaining_chains(jobs):
    """Map each name to the greatest sum of a chain that starts with that job.

    There must be no cycle.
    """
    dependents = dependents_by_name(jobs)
    sums = {}
    for job in reversed(in_dependency_order(jobs)):
        rest = max((sums[jobs[i].name] for i in dependents[job.name]), default=0)
        sums[job.name] = job.length + rest
    return sums
