"""Things that are numbered when they are made and live until they are ended."""


class Numbered:
    """The things that have not ended, numbered 1, 2, 3, ... in the order in which they were added."""

    def __init__(self):
        self.live = {}  # per number the thing
        self.last_number = 0

    def add(self, thing):
        self.last_number += 1
        self.live[self.last_number] = thing
        return self.last_number

    def has(self, number):
        # type() first: true and 1.0 would find the number 1, and a list cannot be looked up at all
        return type(number) is int and number in self.live

    def get(self, number):
        return self.live[number]

    def end(self, number):
        del self.live[number]
