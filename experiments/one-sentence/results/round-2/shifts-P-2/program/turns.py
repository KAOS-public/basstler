"""A queue that finds the first job in turn that is short enough."""

import sys
from math import inf


class TurnQueue:
    """Holds turns, which are numbers, the smallest going first.

    It is a binary tree in a list: node 1 is the root and the children of
    node n are 2n and 2n + 1. The leaves stand for all the turns that may
    ever be added, in their order. A leaf holds the length of its job while
    that waits, else infinity, and every other node the least of its
    children. So no search has to look at the waiting jobs one by one.
    """

    def __init__(self, turns):
        """The turns are all that may ever be added, ascending."""
        self._turns = turns
        self._leaves = {turn: at for at, turn in enumerate(turns)}
        self._first_leaf = 1 << (len(turns) - 1).bit_length()
        self._least = [inf] * (2 * self._first_leaf)

    def add(self, turn, length):
        self._set(turn, length)

    def remove(self, turn):
        self._set(turn, inf)

    def is_empty(self):
        return self._least[1] == inf

    def first_fitting(self, room):
        """Return the first waiting turn of a length up to room, or None.

        The room may be infinite.
        """
        # An infinite room must still not take in the empty leaves.
        room = min(room, sys.maxsize)
        if self._least[1] > room:
            return None
        node = 1
        while node < self._first_leaf:
            node *= 2
            if self._least[node] > room:
                node += 1
        return self._turns[node - self._first_leaf]

    def _set(self, turn, length):
        node = self._first_leaf + self._leaves[turn]
        self._least[node] = length
        while node > 1:
            node //= 2
            children = self._least[2 * node:2 * node + 2]
            self._least[node] = min(children)
