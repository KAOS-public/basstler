"""The chain of dependent jobs that takes the longest.

A chain is a row of jobs in which each one is a direct dependency of the next.
"""

from graph import followers_by_name, greatest_sums


def critical_chain(jobs):
    """Return the jobs of the chain with the greatest sum, first to last.

    Among equal sums, the earlier job in the text wins at the first place
    where the chains differ. The jobs must be free of cycles.
    """
    followers = followers_by_name(jobs)
    sums = greatest_sums(jobs, followers)
    chain = []
    candidates = jobs
    while candidates:
        # Of equals, max takes the first, and candidates are in text order.
        job = max(candidates, key=lambda job: sums[job.name])
        chain.append(job)
        candidates = [jobs[at] for at in followers[job.name]]
    return chain


def chain_lines(chain):
    lines = [f"{job.name} {job.length}" for job in chain]
    lines.append(f"total {sum(job.length for job in chain)}")
    return lines
