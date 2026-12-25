"""
A module exporting a class by name in ``__all__``, beside a string that only equals it.
"""

from __future__ import annotations

__all__: list[str] = ["PythonSerializer", "SerializerKind"]
__all__ += ("PythonSerializer",)

LABEL = "Serializer"


class PythonSerializer: ...


class SerializerKind: ...
