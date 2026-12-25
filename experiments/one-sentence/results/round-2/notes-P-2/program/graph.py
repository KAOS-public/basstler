"""Walks through directed graphs.

They keep their own stack, so that no chain is too long for them.
"""


def post_order(starts, successors):
    """Return every node that can be reached from the starts, each once.

    A node comes after all nodes that it leads to, unless they lie on a circle
    with it. The function successors returns where a node leads directly.
    """
    seen = set()
    order = []
    # Each entry is a node and whether all that it leads to has been handled.
    stack = [(start, False) for start in reversed(starts)]
    while stack:
        node, handled = stack.pop()
        if handled:
            order.append(node)
        elif node not in seen:
            seen.add(node)
            stack.append((node, True))
            stack.extend((n, False) for n in reversed(successors(node)))
    return order


def circle_groups(graph):
    """Map each node to a mark of the nodes that share a circle with it.

    The graph maps every node to the nodes that it leads to directly. Two
    different nodes have the same mark exactly if each leads to the other.
    """
    sources = {node: [] for node in graph}
    for node, targets in graph.items():
        for target in targets:
            sources[target].append(node)
    marks = {}
    for root in reversed(post_order(list(graph), graph.__getitem__)):
        # What leads to the root and is not marked yet shares its circles.
        stack = [root]
        while stack:
            node = stack.pop()
            if node not in marks:
                marks[node] = root
                stack.extend(sources[node])
    return marks
