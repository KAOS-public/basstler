"""
A module exporting a class by name in ``__all__``, beside a string that only equals it.
"""

from __future__ import annotations

__all__: list[str] = ["Serializer", "SerializerKind"]
__all__ += ("Serializer",)

LABEL = "Serializer"


class Serializer: ...


class SerializerKind: ...
