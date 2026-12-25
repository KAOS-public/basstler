"""Finding jobs that wait for each other in a circle.

A graph maps each name to the names it depends on, in the order of its line;
its keys stand in the order of the text.
"""


def shortest_circle(graph):
    """Return the circle to report, or None if there is none.

    It leads from the first name that depends on itself back to that name, as
    shortly as possible. Of equally short ways, the one that takes the earlier
    dependency where they first differ is returned.
    """
    start = first_in_a_circle(graph)
    return None if start is None else shortest_way_back(graph, start)


def first_in_a_circle(graph):
    """Return the first name that depends on itself, or None."""
    circular = set()
    for group in mutual_groups(graph):
        if len(group) > 1 or group[0] in graph[group[0]]:
            circular.update(group)
    return next((name for name in graph if name in circular), None)


def mutual_groups(graph):
    """Yield the groups of names that all depend on each other (Kosaraju)."""
    dependents = reversed_graph(graph)
    seen = set()
    for name in reversed(finishing_order(graph)):
        if name not in seen:
            yield list(walk(dependents, name, seen))


def reversed_graph(graph):
    dependents = {name: [] for name in graph}
    for name, dependencies in graph.items():
        for dependency in dependencies:
            dependents[dependency].append(name)
    return dependents


def finishing_order(graph):
    """Return all names in the order in which depth-first walks leave them."""
    seen = set()
    order = []
    for name in graph:
        if name not in seen:
            order.extend(walk(graph, name, seen))
    return order


def walk(graph, root, seen):
    """Walk depth first from root through the names not seen before.

    Yields each name on leaving it and adds it to seen. It does not recurse,
    so that long chains are no problem.
    """
    seen.add(root)
    path = [(root, iter(graph[root]))]
    while path:
        name, ahead = path[-1]
        step = next((other for other in ahead if other not in seen), None)
        if step is None:
            path.pop()
            yield name
        else:
            seen.add(step)
            path.append((step, iter(graph[step])))


def shortest_way_back(graph, start):
    """Return the way from start to itself; start must be in a circle.

    The search is breadth first and takes dependencies from left to right, so
    the first way found is the one to report.
    """
    came_from = {start: None}
    queue = [start]
    for name in queue:  # the queue grows while it is read
        for dependency in graph[name]:
            if dependency == start:
                return [*way_to(came_from, name), start]
            if dependency not in came_from:
                came_from[dependency] = name
                queue.append(dependency)


def way_to(came_from, name):
    way = []
    while name is not None:
        way.append(name)
        name = came_from[name]
    return way[::-1]
