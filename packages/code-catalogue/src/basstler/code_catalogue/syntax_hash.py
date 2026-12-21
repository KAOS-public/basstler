"""
Hashing the code of a syntax tree so that only a change of the code changes the hash.
"""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from basstler.code_catalogue.python_source import ParsedSource
from basstler.text_file import UTF_8


@dataclass(frozen=True)
class NormalisedCode:
    """
    Nodes of a syntax tree without their formatting, comments and documentation, spelled
    the same whichever Python version parsed them.
    """

    nodes: tuple[ast.AST, ...]
    """
    The nodes, in order.
    """

    digest_size: int = 16
    """
    How many bytes the hash holds.
    """

    @classmethod
    def from_nodes(cls, nodes: Iterable[ast.AST]) -> NormalisedCode:
        """
        :param nodes: Statements or other nodes of a file.
        :return: Their code.
        """
        return cls(tuple(nodes))

    @property
    def hash(self) -> str:
        """
        The hash, in hexadecimal.
        """
        digest = hashlib.blake2b(digest_size=self.digest_size)
        for token in self.tokens(list(self.nodes)):
            digest.update(token.encode(UTF_8, "backslashreplace"))
            digest.update(b"\0")
        return digest.hexdigest()

    @classmethod
    def tokens(cls, value: object) -> Iterator[str]:
        """
        :param value: A node, a list of nodes, or a value a node holds.
        :return: Its parts in order: each node's type, then the name and content of each
            field that holds something, the bare strings among statements left out.
        """
        if isinstance(value, ast.JoinedStr):
            yield type(value).__name__
            yield from cls.tokens(
                [
                    piece
                    for piece in value.values
                    if not (isinstance(piece, ast.Constant) and piece.value == "")
                ]
            )
            return
        if isinstance(value, ast.AST):
            yield type(value).__name__
            for name, content in ast.iter_fields(value):
                if content is None or content == []:
                    continue
                yield name
                yield from cls.tokens(content)
            yield ")"
            return
        if isinstance(value, list):
            for item in value:
                if not (
                    isinstance(item, ast.stmt) and ParsedSource.is_documentation(item)
                ):
                    yield from cls.tokens(item)
            yield "]"
            return
        yield f"{type(value).__name__} {value!r}"
