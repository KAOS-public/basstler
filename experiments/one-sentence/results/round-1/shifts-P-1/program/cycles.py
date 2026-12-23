"""Jobs that wait for each other in a circle.

Jobs are handled by their positions in the text, in graphs as in graph.py.
Nothing here recurses, so that long chains of jobs are no problem.
"""

from faults import Fault
from graph import dependent_graph, finishing_order


def dependency_graph(jobs):
    """Lead from each job to its dependencies, in the order of its line."""
    positions = {job.name: position for position, job in enumerate(jobs)}
    return [[positions[name] for name in job.dependencies] for job in jobs]


def collect_reachable(graph, root, taken):
    """Return what can be reached from root and is not yet taken; take it."""
    found = [root]
    taken.add(root)
    for position in found:  # grows while it is walked
        for other in graph[position]:
            if other not in taken:
                taken.add(other)
                found.append(other)
    return found


def positions_on_cycles(jobs, dependencies):
    """Yield the jobs that depend on themselves, directly or through others."""
    # Kosaraju: each search finds the jobs that all depend on each other.
    dependents = dependent_graph(jobs)
    taken = set()
    for root in reversed(finishing_order(dependencies)):
        if root in taken:
            continue
        group = collect_reachable(dependents, root, taken)
        if len(group) > 1 or root in dependencies[root]:
            yield from group


def path_back_to(start, previous, end):
    """Return the path from start to end that the search has noted."""
    path = [end]
    while path[-1] != start:
        path.append(previous[path[-1]])
    return path[::-1]


def shortest_cycle(graph, start):
    """Return the shortest cycle through start, preferring arrows listed first.

    Start must lie on a cycle. A breadth-first search meets the positions of one
    distance in the order of preference of their paths.
    """
    previous = {start: None}
    queue = [start]
    for position in queue:  # grows while it is walked
        if start in graph[position]:
            return path_back_to(start, previous, position) + [start]
        for other in graph[position]:
            if other not in previous:
                previous[other] = position
                queue.append(other)
    raise ValueError("start lies on no cycle")


def check_cycles(jobs):
    dependencies = dependency_graph(jobs)
    first = min(positions_on_cycles(jobs, dependencies), default=None)
    if first is None:
        return
    cycle = shortest_cycle(dependencies, first)
    names = " ".join(jobs[position].name for position in cycle)
    raise Fault(f"cycle {names}")
