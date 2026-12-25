"""Jobs that wait for each other in a circle."""

from faults import Fault
from graph import finishing_order, followers_by_name, needs_by_name


def collect_unseen(root, followers, seen):
    """Return root and the unseen names that wait for it, marking them seen."""
    seen.add(root)
    group = [root]
    for name in group:  # The group grows while it is walked.
        for follower in followers[name]:
            if follower not in seen:
                seen.add(follower)
                group.append(follower)
    return group


def names_on_cycles(needs, followers):
    """Return the names that depend on themselves (Kosaraju's algorithm)."""
    on_cycles = set()
    seen = set()
    for root in reversed(finishing_order(needs)):
        if root in seen:
            continue
        group = collect_unseen(root, followers, seen)
        if len(group) > 1 or root in needs[root]:
            on_cycles.update(group)
    return on_cycles


def path_to(name, came_from):
    path = [name]
    while path[-1] in came_from:
        path.append(came_from[path[-1]])
    return path[::-1]


def shortest_cycle(start, needs):
    """Search breadth first, left to right, from a start that is on a cycle.

    So the first way back found is the shortest and, among equals, leftmost.
    """
    came_from = {}
    queue = [start]
    for name in queue:  # The queue grows while it is walked.
        for need in needs[name]:
            if need == start:
                return path_to(name, came_from) + [start]
            if need not in came_from:
                came_from[need] = name
                queue.append(need)
    raise ValueError(f"{start} is on no cycle")


def check_no_cycle(jobs):
    """Raise for the first job in the text that depends on itself."""
    needs = needs_by_name(jobs)
    followers = {
        name: [jobs[position].name for position in positions]
        for name, positions in followers_by_name(jobs).items()
    }
    on_cycles = names_on_cycles(needs, followers)
    for job in jobs:
        if job.name in on_cycles:
            cycle = " ".join(shortest_cycle(job.name, needs))
            raise Fault(f"cycle {cycle}")
