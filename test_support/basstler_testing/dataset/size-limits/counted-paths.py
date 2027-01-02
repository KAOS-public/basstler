"""
Pairs of functions at and one path over the limit, each pair for what it counts.
"""

from __future__ import annotations


def at_limit_with_branches(size: int) -> int:
    if size < 1:
        size += 1
    elif size < 2:
        size += 2
    for _ in range(size):
        size += 1
    while size > 9:
        size -= 1
    return size


def over_limit_with_branches(size: int) -> int:  # violation
    if size < 1:
        size += 1
    elif size < 2:
        size += 2
    for _ in range(size):
        size += 1
    while size > 9:
        size -= 1
    if size < 3:
        size += 3
    return size


def at_limit_with_else_of_try(size: str) -> int:
    try:
        count = int(size)
    except TypeError:
        count = 0
    except ValueError:
        count = 1
    else:
        count = 2
    if count:
        count += 1
    return count


def over_limit_with_else_of_try(size: str) -> int:  # violation
    try:
        count = int(size)
    except TypeError:
        count = 0
    except ValueError:
        count = 1
    else:
        count = 2
    if count:
        count += 1
    if count > 1:
        count += 2
    return count


def at_limit_with_last_case_matching_everything(size: int) -> str:
    match size:
        case 0:
            return "none"
        case 1:
            return "small"
        case 2:
            return "medium"
        case 3:
            return "large"
        case _:
            return "huge"


def over_limit_with_last_case_matching_some(size: int) -> str:  # violation
    match size:
        case 0:
            return "none"
        case 1:
            return "small"
        case 2:
            return "medium"
        case 3:
            return "large"
        case 4:
            return "huge"


def at_limit_with_inner_function(size: int) -> int:
    def grow(step: int) -> int:
        if step < 1:
            return size
        return size + step

    if size < 1:
        return grow(1)
    if size < 2:
        return grow(2)
    return grow(3)


def over_limit_with_inner_function(size: int) -> int:  # violation
    def grow(step: int) -> int:
        if step < 1:
            return size
        return size + step

    if size < 1:
        return grow(1)
    if size < 2:
        return grow(2)
    if size < 3:
        return grow(3)
    return grow(4)


def at_limit_with_class_of_four_methods() -> type:
    class Shelf:
        def add(self) -> None: ...

        def remove(self) -> None: ...

        def sort(self) -> None: ...

        def clear(self) -> None: ...

    return Shelf


def over_limit_with_class_of_five_methods() -> type:  # violation
    class Shelf:
        def add(self) -> None: ...

        def remove(self) -> None: ...

        def sort(self) -> None: ...

        def clear(self) -> None: ...

        def count(self) -> None: ...

    return Shelf


def at_limit_with_what_is_not_counted(sizes: list[int]) -> int:
    count = sum(size for size in sizes if size) if sizes else 0
    with open("sizes") as file:
        assert file or sizes and count
    try:
        count += 1
    finally:
        count += 2
    for _ in sizes:
        count += 3
    else:
        count += 4
    if count < 1:
        count += 5
    else:
        count += 6
    if count < 2:
        count += 7
    if count < 3:
        count += 8
    return count
