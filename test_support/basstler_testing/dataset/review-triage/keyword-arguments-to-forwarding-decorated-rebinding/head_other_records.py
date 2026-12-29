from __future__ import annotations

from functools import wraps


def recorded(method):
    """
    Wraps *method*, calling it with one argument of the wrapper's own.
    """

    @wraps(method)
    def wrapper(self, *arguments, **options):
        def call(*arguments):
            return method(self, *arguments, **options)

        return call(0)

    return wrapper
