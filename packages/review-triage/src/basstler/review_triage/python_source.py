"""
The parts of a Python file a change to it is judged by: its code, the names its imports
bind, its documentation strings and its comments.
"""

from __future__ import annotations

import ast
import copy
import io
import itertools
import keyword
import tokenize
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import cached_property

from basstler.regular_expression import CharacterClass
from basstler.review_triage.renames import RenameMap

# %% names in the syntax tree


class IdentifierField(StrEnum):
    """
    The fields of a syntax tree node that hold an identifier, or a list of them,
    wherever the node type has such a field.
    """

    IDENTIFIER = "id"
    """
    The name a :class:`ast.Name` refers to.
    """

    ATTRIBUTE = "attr"
    """
    The attribute an :class:`ast.Attribute` reads.
    """

    NAME = "name"
    """
    The name a definition or a pattern binds, or the name an import alias imports.
    """

    ARGUMENT = "arg"
    """
    The name of a parameter or of a keyword argument.
    """

    ALIAS = "asname"
    """
    The name an import binds its module or member to.
    """

    MODULE = "module"
    """
    The module an ``import ... from`` reads.
    """

    NAMES = "names"
    """
    The names a ``global`` or ``nonlocal`` statement declares.
    """

    REST = "rest"
    """
    The name a mapping pattern binds the remaining keys to.
    """

    KEYWORD_ATTRIBUTES = "kwd_attrs"
    """
    The attributes a class pattern matches by keyword.
    """


FUTURE_MODULE = "__future__"
"""
The module whose imports change how the rest of the file is compiled.
"""


STAR = "*"
"""
What an import names to bind every public name of a module.
"""


@dataclass(frozen=True, kw_only=True)
class IdentifierRenamer(ast.NodeVisitor):
    """
    Replaces, in place, every identifier of a syntax tree that a rename map renames.
    """

    renames: RenameMap
    """
    The renames to apply.
    """

    def generic_visit(self, node: ast.AST) -> None:
        """
        Rename the identifiers *node* holds, then visit its children.

        :param node: The node visited.
        """
        for field_name, value in ast.iter_fields(node):
            if field_name not in IdentifierField:
                continue
            if isinstance(value, str):
                setattr(
                    node, field_name, self.renames.renamed_identifier(identifier=value)
                )
            elif isinstance(value, list) and all(
                isinstance(item, str) for item in value
            ):
                setattr(
                    node,
                    field_name,
                    [
                        self.renames.renamed_identifier(identifier=item)
                        for item in value
                    ],
                )
        super().generic_visit(node)


# %% the names a file binds and reads


@dataclass(frozen=True, kw_only=True)
class NameBinding:
    """
    A name a file binds, and what an import statement binds it to.
    """

    bound_name: str
    """
    The name the rest of the file refers to.
    """

    source: str | None = None
    """
    The dotted path of the module or module member an import statement imports, ``None``
    for a name bound by other code.
    """

    bound_path: str | None = None
    """
    The dotted path of what the name is bound to: :attr:`source`, or its top package
    when a module is imported without an alias.
    """

    block_number: int = 0
    """
    Which of the file's blocks of statements an import statement stands in.
    """

    readings_above: int = 0
    """
    How many names the file reads before an import statement.
    """

    def may_bind(self, *, name: str) -> bool:
        """
        :param name: A name the file may refer to.
        :return: Whether this binds it, as a star import may bind any name.
        """
        return self.bound_name in (name, STAR)


@dataclass(frozen=True, kw_only=True)
class NameReading:
    """
    A place in a file that reads a name.
    """

    name: str
    """
    The name read.
    """

    bindings_above: int
    """
    How many names the file binds before it.
    """


@dataclass(frozen=True, kw_only=True)
class NameBindings:
    """
    Every name a file binds, by its import statements and by its other code, and every
    name it reads.
    """

    bindings: tuple[NameBinding, ...]
    """
    The bindings, in the order they occur in the file.
    """

    readings: tuple[NameReading, ...]
    """
    The readings, in the order they occur in the file.
    """

    def imports_of(self, *, bound_name: str) -> frozenset[NameBinding]:
        """
        :param bound_name: A name the file may bind.
        :return: The imports that may bind it, how much is read above each left out.
        """
        return frozenset(
            replace(binding, readings_above=0)
            for binding in self.bindings
            if binding.source is not None and binding.may_bind(name=bound_name)
        )

    def successive_paths_of(self, *, bound_name: str) -> list[str | None]:
        """
        :param bound_name: A name the file may bind.
        :return: What it may be bound to, one after the other: imports of the same thing
            next to each other once, and ``None`` for each binding by other code.
        """
        bound_paths = [
            binding.bound_path
            for binding in self.bindings
            if binding.may_bind(name=bound_name)
        ]
        return [
            bound_path
            for bound_path_above, bound_path in itertools.pairwise([None, *bound_paths])
            if bound_path is None or bound_path != bound_path_above
        ]

    def imports_found_by(self, reading: NameReading) -> frozenset[NameBinding]:
        """
        :param reading: One of :attr:`readings`.
        :return: The imports that may bind its name; where one stands counts only below
            the reading, which finds it when it is in a function called later.
        """
        return frozenset(
            replace(binding, readings_above=0)
            if number < reading.bindings_above
            else binding
            for number, binding in enumerate(self.bindings)
            if binding.source is not None and binding.may_bind(name=reading.name)
        )

    def agrees_with(self, *, other: NameBindings) -> bool:
        """
        :param other: The bindings of another version of the file, the same but for its
            imports.
        :return: Whether every name that both may import, or that one may import and
            other code binds, is bound by the same imports, in the same blocks and
            order, in both, and every reading finds the same imports.
        """
        bindings = (*self.bindings, *other.bindings)
        bound_names = {binding.bound_name for binding in bindings}
        names_bound_by_code = {
            binding.bound_name for binding in bindings if binding.source is None
        }
        for bound_name in bound_names:
            imports = self.imports_of(bound_name=bound_name)
            other_imports = other.imports_of(bound_name=bound_name)
            may_clash = (imports and other_imports) or (
                (imports or other_imports) and bound_name in names_bound_by_code
            )
            if may_clash and (
                imports != other_imports
                or self.successive_paths_of(bound_name=bound_name)
                != other.successive_paths_of(bound_name=bound_name)
            ):
                return False
        return Counter(map(self.imports_found_by, self.readings)) == Counter(
            map(other.imports_found_by, other.readings)
        )


# %% the file's parts


@dataclass(frozen=True, kw_only=True)
class PythonSource:
    """
    One version of a Python file, split into the parts a change to it is judged by.
    """

    text: str
    """
    The file's content.
    """

    @cached_property
    def tree(self) -> ast.Module:
        """
        The file's syntax tree.

        :raises SyntaxError: If the file is not valid Python.
        """
        return ast.parse(self.text)

    def renamed_tree(self, *, renames: RenameMap) -> ast.Module:
        """
        :param renames: The renames to apply.
        :return: A copy of :attr:`tree` with every identifier the renames rename
            replaced.
        """
        tree = copy.deepcopy(self.tree)
        IdentifierRenamer(renames=renames).visit(tree)
        return tree

    def code(self, *, renames: RenameMap) -> str:
        """
        :param renames: The renames to apply first.
        :return: The file's syntax tree without its imports, other than those of
            ``__future__`` and those whose place matters, and with every documentation
            string emptied, dumped as text.
        """
        tree = self.renamed_tree(renames=renames)
        fixed_nodes = self.nodes_whose_place_matters(tree=tree)
        for node in list(ast.walk(tree)):
            for field_name, value in ast.iter_fields(node):
                if isinstance(value, list) and all(
                    isinstance(item, ast.stmt) for item in value
                ):
                    statements = self.code_statements(
                        statements=value, fixed_nodes=fixed_nodes
                    )
                    setattr(node, field_name, list(statements))
        return ast.dump(tree)

    @staticmethod
    def nodes_whose_place_matters(*, tree: ast.Module) -> set[ast.AST]:
        """
        :param tree: The syntax tree of a file.
        :return: Its nodes that exception handlers or a context manager guard, or that
            stand right above a documentation string or ``__future__`` import.
        """
        found: set[ast.AST] = set()
        for node in ast.walk(tree):
            match node:
                case (
                    ast.Try(handlers=[_, *_])
                    | ast.TryStar()
                    | ast.With()
                    | ast.AsyncWith()
                ):
                    for statement in node.body:
                        found.update(ast.walk(statement))
                case (
                    ast.Module()
                    | ast.ClassDef()
                    | ast.FunctionDef()
                    | ast.AsyncFunctionDef()
                ):
                    found.update(
                        above
                        for above, below in itertools.pairwise(node.body)
                        if PythonSource.is_documentation(statement=below)
                        or (
                            isinstance(below, ast.ImportFrom)
                            and below.module == FUTURE_MODULE
                        )
                    )
        return found

    @staticmethod
    def code_statements(
        *, statements: list[ast.stmt], fixed_nodes: set[ast.AST]
    ) -> Iterator[ast.stmt]:
        """
        :param statements: A block of statements.
        :param fixed_nodes: The nodes to keep even when they are imports.
        :return: Its other statements but imports, each documentation string emptied.
        """
        for statement in statements:
            if statement not in fixed_nodes and (
                isinstance(statement, ast.Import)
                or (
                    isinstance(statement, ast.ImportFrom)
                    and statement.module != FUTURE_MODULE
                )
            ):
                continue
            if PythonSource.is_documentation(statement=statement):
                yield ast.Expr(ast.Constant(""))
                continue
            yield statement

    @staticmethod
    def is_documentation(*, statement: ast.stmt) -> bool:
        """
        :param statement: A statement.
        :return: Whether it is a bare string, which documents what precedes or holds it.
        """
        return (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )

    def name_bindings(self, *, renames: RenameMap) -> NameBindings:
        """
        :param renames: The renames to apply first.
        :return: The names the file binds, other than by imports of ``__future__``, and
            those it reads outside its documentation.
        """
        tree = self.renamed_tree(renames=renames)
        block_numbers = self.block_numbers(tree=tree)
        for statement in block_numbers:
            if self.is_documentation(statement=statement):
                statement.value.value = ""
        bindings: list[NameBinding] = []
        readings: list[NameReading] = []
        for node in self.nodes_in_order(tree=tree):
            bindings.extend(
                replace(
                    binding,
                    block_number=block_numbers.get(node, 0),
                    readings_above=len(readings),
                )
                for binding in self.bindings_of(node=node)
            )
            readings.extend(
                NameReading(name=name, bindings_above=len(bindings))
                for name in self.names_read_by(node=node)
            )
        return NameBindings(bindings=tuple(bindings), readings=tuple(readings))

    @staticmethod
    def block_numbers(*, tree: ast.Module) -> dict[ast.stmt, int]:
        """
        :param tree: The syntax tree of a file.
        :return: The number of each statement's block, whatever the file imports.
        """
        blocks = (
            value
            for node in ast.walk(tree)
            if not isinstance(node, (ast.Import, ast.ImportFrom))
            for _, value in ast.iter_fields(node)
            if isinstance(value, list)
        )
        return {
            statement: number
            for number, block in enumerate(blocks)
            for statement in block
            if isinstance(statement, ast.stmt)
        }

    @staticmethod
    def names_read_by(*, node: ast.AST) -> list[str]:
        """
        :param node: One node of the file's syntax tree.
        :return: The names it reads itself, its children left aside: every word of a
            text, as it may be an annotation or an exported name, and each name an
            import gives on by binding it as itself.
        """
        match node:
            case ast.Name(id=name, ctx=ast.Load() | ast.Del()):
                return [name]
            case ast.AugAssign(target=ast.Name(id=name)):
                return [name]
            case ast.Import(names=aliases) | ast.ImportFrom(names=aliases):
                return [alias.name for alias in aliases if alias.asname == alias.name]
            case ast.Constant(value=str(text)):
                words = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
                return words.findall(text)
        return []

    @staticmethod
    def bindings_of(*, node: ast.AST) -> Iterator[NameBinding]:
        """
        :param node: One node of the file's syntax tree.
        :return: The names it binds itself, its children left aside.
        """
        match node:
            case ast.ImportFrom(module=module) if module == FUTURE_MODULE:
                return
            case ast.ImportFrom(module=module, names=aliases, level=level):
                for alias in aliases:
                    source = f"{'.' * level}{module or ''}.{alias.name}"
                    yield NameBinding(
                        bound_name=alias.asname or alias.name,
                        source=source,
                        bound_path=source,
                    )
            case ast.Import(names=aliases):
                for alias in aliases:
                    top_package = alias.name.split(".")[0]
                    yield NameBinding(
                        bound_name=alias.asname or top_package,
                        source=alias.name,
                        bound_path=alias.name if alias.asname else top_package,
                    )
            case (
                ast.Name(id=name, ctx=ast.Store() | ast.Del())
                | ast.FunctionDef(name=name)
                | ast.AsyncFunctionDef(name=name)
                | ast.ClassDef(name=name)
                | ast.ExceptHandler(name=str(name))
                | ast.MatchAs(name=str(name))
                | ast.MatchStar(name=str(name))
                | ast.MatchMapping(rest=str(name))
            ):
                yield NameBinding(bound_name=name)

    @staticmethod
    def nodes_in_order(*, tree: ast.Module) -> list[ast.stmt | ast.expr]:
        """
        :param tree: The syntax tree of a file.
        :return: Its nodes that have a position, in the order they occur in the file.
        """
        return sorted(
            (
                node
                for node in ast.walk(tree)
                if isinstance(
                    node, (ast.stmt, ast.expr, ast.excepthandler, ast.pattern)
                )
            ),
            key=lambda node: (node.lineno, node.col_offset),
        )

    @cached_property
    def import_statements(self) -> str:
        """
        The file's import statements, other than those of ``__future__``, dumped as text
        in the order they occur.
        """
        return "\n".join(
            ast.dump(node)
            for node in self.nodes_in_order(tree=self.tree)
            if isinstance(node, ast.Import)
            or (isinstance(node, ast.ImportFrom) and node.module != FUTURE_MODULE)
        )

    @cached_property
    def documentation(self) -> tuple[str, ...]:
        """
        The file's documentation strings, in the order they occur.
        """
        return tuple(
            node.value.value
            for node in ast.walk(self.tree)
            if isinstance(node, ast.stmt) and self.is_documentation(statement=node)
        )

    @cached_property
    def comments(self) -> str:
        """
        The text of the file's comments, one per line, in the order they occur.
        """
        return "\n".join(
            token.string.removeprefix("#")
            for token in tokenize.generate_tokens(io.StringIO(self.text).readline)
            if token.type == tokenize.COMMENT
        )

    @cached_property
    def significant_tokens(self) -> tuple[tokenize.TokenInfo, ...]:
        """
        The file's tokens that carry meaning - names, operators, numbers and strings -
        in order.
        """
        return tuple(
            token
            for token in tokenize.generate_tokens(io.StringIO(self.text).readline)
            if token.type
            in (tokenize.NAME, tokenize.OP, tokenize.NUMBER, tokenize.STRING)
        )

    @staticmethod
    def is_identifier(*, token: tokenize.TokenInfo) -> bool:
        """
        :param token: A token of a Python file.
        :return: Whether it is a name that is not a keyword.
        """
        return token.type == tokenize.NAME and not keyword.iskeyword(token.string)
