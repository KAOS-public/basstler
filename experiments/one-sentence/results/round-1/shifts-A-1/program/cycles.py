"""Finding the circle of waiting jobs to report.

A graph maps each name to the names it leads to. Nothing here recurses, so
long chains of jobs are no problem.
"""
from collections import deque


def find_cycle(dependencies, dependents):
    """Return the names of the cycle to report; there must be a cycle.

    dependencies lists the jobs in the order of the text, and the names each
    one depends on in the order of its line. dependents is the reverse graph.
    """
    cyclic = names_on_cycles(dependencies, dependents)
    first = next(name for name in dependencies if name in cyclic)
    return shortest_cycle(dependencies, first)


def names_on_cycles(dependencies, dependents):
    """Return the names that depend on themselves (Kosaraju's algorithm)."""
    cyclic = set()
    seen = set()
    for root in reversed(finishing_order(dependencies)):
        if root in seen:
            continue
        component = collect_unseen(dependents, root, seen)
        if len(component) > 1 or root in dependencies[root]:
            cyclic.update(component)
    return cyclic


def finishing_order(graph):
    """Return all names in the order a depth-first search leaves them."""
    order = []
    seen = set()
    for root in graph:
        if root in seen:
            continue
        seen.add(root)
        path = [(root, iter(graph[root]))]
        while path:
            name, untried = path[-1]
            step = next((other for other in untried if other not in seen), None)
            if step is None:
                path.pop()
                order.append(name)
            else:
                seen.add(step)
                path.append((step, iter(graph[step])))
    return order


def collect_unseen(graph, root, seen):
    """Return the unseen names reachable from root and mark them as seen."""
    seen.add(root)
    found = [root]
    for name in found:  # found grows while it is walked
        for other in graph[name]:
            if other not in seen:
                seen.add(other)
                found.append(other)
    return found


def shortest_cycle(graph, start):
    """Return the shortest path from start back to it, leftmost on ties.

    A breadth-first search that tries the names from left to right reaches
    every name first by the path to report.
    """
    reached_from = {}
    queue = deque([start])
    while queue:
        name = queue.popleft()
        for other in graph[name]:
            if other == start:
                return [*path_to(reached_from, start, name), start]
            if other not in reached_from:
                reached_from[other] = name
                queue.append(other)
    raise AssertionError(f"{start} is on no cycle")


def path_to(reached_from, start, end):
    path = [end]
    while path[-1] != start:
        path.append(reached_from[path[-1]])
    return path[::-1]
