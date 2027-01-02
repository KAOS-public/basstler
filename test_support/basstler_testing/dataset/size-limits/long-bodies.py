"""
Functions whose bodies are at and over the limit of lines.
"""

from __future__ import annotations


def documented_at_the_limit(size: int) -> int:
    """
    Add the numbers up to nineteen.

    Its docstring would bring the function over the limit.
    """
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    size += 18
    size += 19
    return size


def over_the_limit(size: int) -> int:  # violation
    """
    Add the numbers up to twenty.
    """
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    size += 18
    size += 19
    size += 20
    return size


class Counter:
    """
    Counts on from a size.
    """

    def at_the_limit_with_comments(self, *, size: int) -> int:
        size += 1
        size += 2
        size += 3
        size += 4
        size += 5
        size += 6
        size += 7
        size += 8
        size += 9
        # The comment and the blank line do not count.

        size += 10
        size += 11
        size += 12
        size += 13
        size += 14
        size += 15
        size += 16
        size += 17
        size += 18
        size += 19
        return size


def over_by_a_decorator(size: int) -> int:  # violation
    @staticmethod
    def inner() -> int:
        return size

    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    return size


def at_the_limit_by_an_inner_docstring(size: int) -> int:
    def inner() -> int:
        """
        Give the size back.
        """
        return size

    size += 0
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    return size


def over_by_a_wrapped_call(size: int) -> int:  # violation
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    return max(
        size,
        0,
    )


def over_by_a_text(size: int) -> str:  # violation
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    return f"""{size}

    # The blank line above and this one are part of the text.
    """


def over_by_blank_lines_of_a_text(size: int) -> str:  # violation
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    size += 18
    return f"""{size}

{size}"""


async def over_the_limit_while_waiting(size: int) -> int:  # violation
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    size += 18
    size += 19
    size += 20
    return size


def over_the_limit_with_a_wrapped_signature(  # violation
    size: int,
) -> int:
    size += 1
    size += 2
    size += 3
    size += 4
    size += 5
    size += 6
    size += 7
    size += 8
    size += 9
    size += 10
    size += 11
    size += 12
    size += 13
    size += 14
    size += 15
    size += 16
    size += 17
    size += 18
    size += 19
    size += 20
    return size
