"""
Classes whose subclasses each bind a generic base's parameter to the type they handle.
"""

from __future__ import annotations

from typing import Any, get_args, get_origin


class TypeBinding:
    """
    A class whose subclasses each bind a generic base's parameter to the type they
    handle.
    """

    @classmethod
    def bound_type_argument(cls, generic_base: type) -> type[Any]:
        """
        :param generic_base: The generic class whose parameter is bound.
        :return: The type this class binds it to, directly or through a base.
        :raises TypeError: If this class leaves the parameter unbound.
        """
        for klass in cls.__mro__:
            for base in klass.__dict__.get("__orig_bases__", ()):
                origin = get_origin(base)
                if isinstance(origin, type) and issubclass(origin, generic_base):
                    (argument,) = get_args(base)
                    if isinstance(argument, type):
                        return argument
        raise TypeError(f"{cls.__name__} binds no type to {generic_base.__name__}")
