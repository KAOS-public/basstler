"""
Hashing the code of a syntax tree so that only a change of the code changes the hash.
"""

from __future__ import annotations

import ast
import hashlib
from collections.abc import Iterable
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
        tokens: list[str] = []
        self.add_tokens(list(self.nodes), tokens)
        written = "\0".join((*tokens, "")).encode(UTF_8, "backslashreplace")
        return hashlib.blake2b(written, digest_size=self.digest_size).hexdigest()

    @classmethod
    def add_tokens(cls, value: object, tokens: list[str]) -> None:
        """
        Add the parts of a value to a list in order: each node's type, then the name and
        content of each field that holds something, the bare strings among statements
        left out.

        :param value: A node, a list of nodes, or a value a node holds.
        :param tokens: The parts so far.
        """
        if isinstance(value, ast.JoinedStr):
            tokens.append(type(value).__name__)
            cls.add_tokens(
                [
                    piece
                    for piece in value.values
                    if not (isinstance(piece, ast.Constant) and piece.value == "")
                ],
                tokens,
            )
        elif isinstance(value, ast.AST):
            tokens.append(type(value).__name__)
            held = vars(value)
            for name in value._fields:
                content = held.get(name)
                if content is None or content == []:
                    continue
                tokens.append(name)
                if isinstance(content, str):
                    tokens.append(f"{type(content).__name__} {content!r}")
                elif isinstance(content, ast.expr_context):
                    tokens.extend((type(content).__name__, ")"))
                else:
                    cls.add_tokens(content, tokens)
            tokens.append(")")
        elif isinstance(value, list):
            for item in value:
                if not (
                    isinstance(item, ast.Expr) and ParsedSource.is_documentation(item)
                ):
                    cls.add_tokens(item, tokens)
            tokens.append("]")
        else:
            tokens.append(f"{type(value).__name__} {value!r}")
