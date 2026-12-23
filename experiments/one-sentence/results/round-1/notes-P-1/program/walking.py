"""Walks through recipes that lead to one another, however deep they go."""


def walk(root, lines_of, seen):
    """Yield (node, line) for the lines of all nodes reached from the root.

    lines_of returns the (line, target) pairs of a node; the target is the node
    that the line leads to, or None. A target is walked through right after its
    line. After the lines of a node comes (node, None). Nodes whose id is in seen
    are left out, and those that are walked through are added to it.
    """
    # Not recursive: Python limits how deep that can go.
    stack = []
    _enter(stack, root, lines_of, seen)
    while stack:
        node, pairs = stack[-1]
        line, target = next(pairs, (None, None))
        yield node, line
        if line is None:
            stack.pop()
        elif target is not None:
            _enter(stack, target, lines_of, seen)


def _enter(stack, node, lines_of, seen):
    if id(node) not in seen:
        seen.add(id(node))
        stack.append((node, iter(lines_of(node))))
