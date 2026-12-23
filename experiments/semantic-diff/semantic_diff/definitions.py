"""
The functions and classes of one file, each with an address that names it.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from basstler.code_catalogue.python_source import ParsedSource

from semantic_diff.source_file import (
    DEFINITION_NODES,
    FUNCTION_NODES,
    DefinitionNode,
    SourceFile,
    code_tokens,
)

MODULE_ADDRESS = ""
"""
The address of the code of a file outside every function and class.
"""

OCCURRENCE_SIGN = "@"
"""
What stands between a name defined again in the same place and its number.
"""


@dataclass(frozen=True)
class Definition:
    """
    A function or class of a file.
    """

    address: str
    """
    The names leading to it, joined by dots, such as ``Heater.warm``; the second one of a
    name in the same place ends in ``@2``.
    """

    node: DefinitionNode
    """
    Its syntax tree node.
    """

    owner: Definition | None
    """
    The function or class directly holding it.
    """

    block: list[ast.stmt]
    """
    The statements it stands among.
    """

    @property
    def name(self) -> str:
        """
        The name it is defined by.
        """
        return self.node.name

    @property
    def owner_address(self) -> str:
        """
        The address of what directly holds it.
        """
        return self.owner.address if self.owner else MODULE_ADDRESS

    @property
    def is_function(self) -> bool:
        """
        Whether it is a function or method.
        """
        return isinstance(self.node, FUNCTION_NODES)

    @property
    def is_method(self) -> bool:
        """
        Whether a class body directly holds it.
        """
        return (
            self.is_function
            and self.owner is not None
            and not self.owner.is_function
        )

    @property
    def index(self) -> int:
        """
        Its place among :attr:`block`.
        """
        return next(
            number for number, one in enumerate(self.block) if one is self.node
        )


@dataclass(frozen=True)
class AddressedDefinitions:
    """
    Every function and class of a file that parses.
    """

    source: SourceFile
    """
    The file.
    """

    @cached_property
    def by_address(self) -> dict[str, Definition]:
        """
        Each definition by its address, those holding others first.
        """
        found: dict[str, Definition] = {}
        for definition in self.definitions_in(self.source.tree.body, None, {}):
            found[definition.address] = definition
        return found

    def definitions_in(
        self,
        block: list[ast.stmt],
        owner: Definition | None,
        counts: dict[str, int],
    ) -> Iterator[Definition]:
        """
        :param block: Some statements.
        :param owner: The definition holding them.
        :param counts: How often each name was defined by the owner so far.
        :return: The definitions among them, at any depth.
        """
        for statement in block:
            if not isinstance(statement, DEFINITION_NODES):
                for inner in self.inner_blocks(statement):
                    yield from self.definitions_in(inner, owner, counts)
                continue
            counts[statement.name] = counts.get(statement.name, 0) + 1
            address = f"{owner.address}.{statement.name}" if owner else statement.name
            if counts[statement.name] > 1:
                address = f"{address}{OCCURRENCE_SIGN}{counts[statement.name]}"
            definition = Definition(address, statement, owner, block)
            yield definition
            yield from self.definitions_in(statement.body, definition, {})

    @staticmethod
    def inner_blocks(statement: ast.stmt) -> Iterator[list[ast.stmt]]:
        """
        :param statement: A statement that is no definition.
        :return: The blocks of statements it holds directly.
        """
        for _, value in ast.iter_fields(statement):
            if not (isinstance(value, list) and value):
                continue
            if isinstance(value[0], ast.stmt):
                yield value
            elif isinstance(value[0], ast.ExceptHandler | ast.match_case):
                for clause in value:
                    yield clause.body

    @cached_property
    def address_by_node(self) -> dict[int, str]:
        """
        The address of each definition, by the identity of its node.
        """
        return {id(one.node): address for address, one in self.by_address.items()}

    @cached_property
    def innermost_by_node(self) -> dict[int, str]:
        """
        For the identity of every node, the address of the innermost definition holding
        it; a definition's own node, decorators and header belong to itself.
        """
        found: dict[int, str] = {}
        pending: list[tuple[ast.AST, str]] = [(self.source.tree, MODULE_ADDRESS)]
        while pending:
            node, address = pending.pop()
            address = self.address_by_node.get(id(node), address)
            found[id(node)] = address
            pending.extend((child, address) for child in ast.iter_child_nodes(node))
        return found

    def node_at(self, address: str) -> DefinitionNode | ast.Module | None:
        """
        :param address: An address.
        :return: The definition's node, the module for :data:`MODULE_ADDRESS`, ``None``
            when the file has none there.
        """
        if address == MODULE_ADDRESS:
            return self.source.tree
        definition = self.by_address.get(address)
        return definition.node if definition else None

    def body_tokens(self, definition: Definition) -> list[str]:
        """
        :param definition: A definition of the file.
        :return: The words and signs of its code, without its own name, its
            documentation and comments.
        """
        node = definition.node
        pieces: list[str] = [self.source.written(one) for one in node.decorator_list]
        if isinstance(node, FUNCTION_NODES):
            pieces.append(ast.unparse(node.args))
        else:
            pieces += [self.source.written(base) for base in node.bases]
        body = list(node.body)
        if body and ParsedSource.is_documentation(body[0]):
            body = body[1:]
        for statement in body:
            pieces.append(
                "\n".join(
                    self.source.line(number)
                    for number in range(
                        self.source.first_line_of(statement), statement.end_lineno + 1
                    )
                    if not self.source.line(number).lstrip().startswith("#")
                )
            )
        return code_tokens("\n".join(pieces))
