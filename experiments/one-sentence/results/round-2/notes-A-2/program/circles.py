"""Circles: which nodes of a directed graph lead to each other.

A graph is a dict from each node to the list of the nodes it leads to. Nothing
here calls itself, so that a path may be of any length.
"""


def find_components(graph):
    """Return a dict from each node to a node that stands for its component.

    Two nodes are in the same component if each of them leads to the other,
    directly or through other nodes. So an edge lies on a circle if, and only
    if, both its ends are in the same component.
    """
    # Kosaraju's algorithm.
    backwards = _reverse(graph)
    components = {}
    for root in reversed(_finishing_order(graph)):
        _fill_component(backwards, root, components)
    return components


def _finishing_order(graph):
    """Return the nodes in the order in which a depth-first search leaves them."""
    order, seen = [], set()
    # Each entry is a node and whether all that follows it has been searched.
    stack = [(node, False) for node in graph]
    while stack:
        node, finished = stack.pop()
        if finished:
            order.append(node)
        elif node not in seen:
            seen.add(node)
            stack.append((node, True))
            stack.extend((following, False) for following in graph[node])
    return order


def _reverse(graph):
    backwards = {node: [] for node in graph}
    for node, following in graph.items():
        for each in following:
            backwards[each].append(node)
    return backwards


def _fill_component(backwards, root, components):
    """Put all nodes without a component that lead to the root into its one."""
    stack = [root]
    while stack:
        node = stack.pop()
        if node not in components:
            components[node] = root
            stack.extend(backwards[node])
