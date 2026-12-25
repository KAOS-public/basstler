"""The jobs as a graph of their dependencies."""


def needs_by_name(jobs):
    """Map each name to the names of the jobs it depends on."""
    return {job.name: job.needs for job in jobs}


def followers_by_name(jobs):
    """Map each name to the positions of the jobs that depend on it."""
    followers = {job.name: [] for job in jobs}
    for position, job in enumerate(jobs):
        for need in job.needs:
            followers[need].append(position)
    return followers


def finishing_order(needs):
    """Return all names in the order a depth first search is done with them."""
    order = []
    seen = set()
    # A stack of its own, because a chain may exceed the recursion limit.
    for root in needs:
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(needs[root]))]
        while stack:
            name, rest = stack[-1]
            need = next((word for word in rest if word not in seen), None)
            if need is None:
                stack.pop()
                order.append(name)
            else:
                seen.add(need)
                stack.append((need, iter(needs[need])))
    return order


def greatest_sums(jobs, followers):
    """Map each name to the greatest sum of a chain that starts with it.

    A chain is a row of jobs in which each one is a direct dependency of the
    next. Its sum is that of their lengths. The jobs must be free of cycles.
    """
    lengths = {job.name: job.length for job in jobs}
    sums = {}
    # Backwards, every job comes after all the jobs that depend on it.
    for name in reversed(finishing_order(needs_by_name(jobs))):
        rest = max((sums[jobs[at].name] for at in followers[name]), default=0)
        sums[name] = lengths[name] + rest
    return sums
