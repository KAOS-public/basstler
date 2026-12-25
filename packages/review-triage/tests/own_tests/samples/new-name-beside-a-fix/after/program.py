from __future__ import annotations


def total(numbers):
    return sum(numbers)


def first(numbers):
    return numbers[0] if numbers else None


def refuse_negative(number):
    if number < 0:
        raise ValueError(number)
    return number


def largest(numbers):
    return max(numbers)
