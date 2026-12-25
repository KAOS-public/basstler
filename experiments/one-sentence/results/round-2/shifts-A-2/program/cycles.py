"""Finding jobs that wait for each other in a circle.

A graph maps each name, in the order of the text, to the names of its
dependencies, in the order of its line. Nothing here recurses, so chains
of any length can be followed.
"""

from collections import deque


def names_by_finishing(graph):
    """Return all names in the order a depth-first search finishes them."""
    seen = set()
    finished = []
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
                finished.append(name)
            else:
                seen.add(step)
                path.append((step, iter(graph[step])))
    return finished


def reverse(graph):
    dependents = {name: [] for name in graph}
    for name, dependencies in graph.items():
        for dependency in dependencies:
            dependents[dependency].append(name)
    return dependents


def collect_unseen(graph, root, seen):
    """Return the unseen names reachable from root, and mark them as seen."""
    seen.add(root)
    found = [root]
    for name in found:  # grows while it is walked
        for other in graph[name]:
            if other not in seen:
                seen.add(other)
                found.append(other)
    return found


def circular_names(graph):
    """Return the names that depend on themselves, directly or not.

    These are the members of the strongly connected components (found as
    Kosaraju does) that have several names or one that depends on itself.
    """
    dependents = reverse(graph)
    seen = set()
    circular = set()
    for root in reversed(names_by_finishing(graph)):
        if root in seen:
            continue
        component = collect_unseen(dependents, root, seen)
        if len(component) > 1 or root in graph[root]:
            circular.update(component)
    return circular


def path_from_start(previous, name):
    path = []
    while name is not None:
        path.append(name)
        name = previous[name]
    return path[::-1]


def shortest_circle(graph, start):
    """Return the shortest circle through start, which must be on one.

    The search is breadth first and tries dependencies from left to right,
    so of equally short circles the leftmost is met first.
    """
    previous = {start: None}
    waiting = deque([start])
    while waiting:
        name = waiting.popleft()
        for dependency in graph[name]:
            if dependency == start:
                return path_from_start(previous, name) + [start]
            if dependency not in previous:
                previous[dependency] = name
                waiting.append(dependency)
    raise ValueError(f"{start} is on no circle")


def find_cycle(graph):
    """Return the circle to report, or None if there is none."""
    circular = circular_names(graph)
    for name in graph:
        if name in circular:
            return shortest_circle(graph, name)
    return None
