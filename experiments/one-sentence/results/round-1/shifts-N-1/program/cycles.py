"""Jobs that wait for each other in a circle.

A graph here is a dict from each job name, in the order of the text, to the
names it depends on, in the order of its line. No function recurses, so that
chains of any length can be followed. `chain.py` uses `finishing_order` and
`reverse` too.
"""


def finishing_order(graph):
    """All names, each listed when a depth first search is done with it."""
    order = []
    seen = set()
    for root in graph:
        if root in seen:
            continue
        seen.add(root)
        path = [(root, iter(graph[root]))]
        while path:
            name, untried = path[-1]
            need = next((word for word in untried if word not in seen), None)
            if need is None:
                path.pop()
                order.append(name)
            else:
                seen.add(need)
                path.append((need, iter(graph[need])))
    return order


def reverse(graph):
    """From each name to the names that depend on it."""
    dependents = {name: [] for name in graph}
    for name, needs in graph.items():
        for need in needs:
            dependents[need].append(name)
    return dependents


def collect_unassigned(graph, root, group_of):
    """Put into the group of `root` all it reaches that has no group yet."""
    group_of[root] = root
    open_names = [root]
    while open_names:
        for name in graph[open_names.pop()]:
            if name not in group_of:
                group_of[name] = root
                open_names.append(name)


def mutual_groups(graph):
    """Give the same group to names that depend on each other, and only those.

    This is Kosaraju's search for strongly connected components.
    """
    dependents = reverse(graph)
    group_of = {}
    for name in reversed(finishing_order(graph)):
        if name not in group_of:
            collect_unassigned(dependents, name, group_of)
    return group_of


def first_in_a_circle(graph):
    """The first name that depends on itself, or None if no name does."""
    group_of = mutual_groups(graph)
    sizes = {}
    for group in group_of.values():
        sizes[group] = sizes.get(group, 0) + 1
    for name, needs in graph.items():
        if sizes[group_of[name]] > 1 or name in needs:
            return name
    return None


def path_back(came_from, start, last):
    """The circle from `start` through `last` to `start` again."""
    backwards = [start]
    while last != start:
        backwards.append(last)
        last = came_from[last]
    backwards.append(start)
    return backwards[::-1]


def shortest_circle(graph, start):
    """The shortest circle through `start`, which must be in one.

    Names are searched breadth first, dependencies from left to right. So of
    several shortest circles the one going further left first is found.
    """
    came_from = {}
    queue = [start]
    for name in queue:  # the queue grows while it is read
        for need in graph[name]:
            if need == start:
                return path_back(came_from, start, name)
            if need not in came_from:
                came_from[need] = name
                queue.append(need)
    raise ValueError(f"{start} is in no circle")


def find_cycle(graph):
    """The circle to report, as a list of names, or None if there is none."""
    start = first_in_a_circle(graph)
    return None if start is None else shortest_circle(graph, start)
