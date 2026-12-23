"""
The parts of a Python file a change to it is judged by: its code, the names its imports
bind, its documentation strings and its comments.
"""

from __future__ import annotations

import ast
import copy
import io
import keyword
import tokenize
from bisect import bisect_left
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cache, cached_property
from krrood.bounds import Bounds

from basstler.git.commit_range import FileVersions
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


class CommentMarker(StrEnum):
    """
    What a comment with a role in a file's layout starts with.
    """

    SECTION_HEADER = "# %%"
    """
    Opens a section of the file.
    """


FUTURE_MODULE = "__future__"
"""
The module whose imports change how the rest of the file is compiled.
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


# %% one import binding


@dataclass(frozen=True, kw_only=True)
class ImportBinding:
    """
    A name an import statement binds, and what it binds it to.
    """

    bound_name: str
    """
    The name the rest of the file refers to.
    """

    source: str
    """
    The dotted path of the module or module member the name is bound to.
    """


@dataclass(frozen=True, kw_only=True)
class ImportBindings:
    """
    Every name a file's import statements bind.
    """

    bindings: frozenset[ImportBinding]
    """
    The bindings, wherever in the file their import statement is.
    """

    def sources_of(self, *, bound_name: str) -> frozenset[str]:
        """
        :param bound_name: A name the imports may bind.
        :return: Everything the imports bind it to.
        """
        return frozenset(
            binding.source
            for binding in self.bindings
            if binding.bound_name == bound_name
        )

    def agrees_with(self, *, other: ImportBindings) -> bool:
        """
        :param other: The bindings of another version of the file.
        :return: Whether every name both bind is bound to the same sources by both.
        """
        bound_names = {binding.bound_name for binding in self.bindings}
        return all(
            self.sources_of(bound_name=binding.bound_name)
            == other.sources_of(bound_name=binding.bound_name)
            for binding in other.bindings
            if binding.bound_name in bound_names
        )


# %% a run of lines


@dataclass(kw_only=True)
class LineSpan(Bounds[int]):
    """
    Consecutive lines of a file, counted from one: :attr:`lower` is the first line and
    :attr:`upper` the last, both included.
    """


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

    package: tuple[str, ...] = ()
    """
    The names of the directories holding the file, from the repository's root; empty
    when unknown, which leaves relative imports unresolved.
    """

    code_trees: dict[RenameMap, ast.Module] = field(
        default_factory=dict, compare=False, repr=False
    )
    """
    :meth:`code_tree` under each renames asked for so far.
    """

    @classmethod
    @cache
    def from_text(cls, *, text: str, package: tuple[str, ...] = ()) -> PythonSource:
        """
        :param text: The file's content.
        :param package: As :attr:`package`.
        :return: The one source of that text in that package for the whole process,
            so each part of it is read once however often it is asked for.
        """
        return cls(text=text, package=package)

    @cached_property
    def tree(self) -> ast.Module:
        """
        The file's syntax tree.

        :raises SyntaxError: If the file is not valid Python.
        """
        return ast.parse(self.text)

    @staticmethod
    def every_version_parses(*, change: FileVersions) -> bool:
        """
        :param change: A changed file.
        :return: Whether each version of it that exists is valid Python.
        """
        return all(
            PythonSource.from_text(text=text).parses
            for text in (change.base_text, change.head_text)
            if text is not None
        )

    @cached_property
    def parses(self) -> bool:
        """
        Whether the text is valid Python.
        """
        try:
            return isinstance(self.tree, ast.Module)
        except SyntaxError:
            return False

    def renamed_tree(self, *, renames: RenameMap) -> ast.Module:
        """
        :param renames: The renames to apply.
        :return: A copy of :attr:`tree` with every identifier the renames rename
            replaced.
        """
        tree = copy.deepcopy(self.tree)
        IdentifierRenamer(renames=renames).visit(tree)
        return tree

    def code_tree(self, *, renames: RenameMap) -> ast.Module:
        """
        :param renames: The renames to apply first.
        :return: The file's syntax tree without its imports, other than those of
            ``__future__``, and with every documentation string emptied; not to be
            modified, as it is kept for the next call.
        """
        if renames in self.code_trees:
            return self.code_trees[renames]
        tree = self.renamed_tree(renames=renames)
        for node in list(ast.walk(tree)):
            for field_name, value in ast.iter_fields(node):
                if isinstance(value, list) and all(
                    isinstance(item, ast.stmt) for item in value
                ):
                    setattr(
                        node, field_name, list(self.code_statements(statements=value))
                    )
        self.code_trees[renames] = tree
        return tree

    def code(self, *, renames: RenameMap) -> str:
        """
        :param renames: The renames to apply first.
        :return: :meth:`code_tree`, dumped as text.
        """
        return ast.dump(self.code_tree(renames=renames))

    @staticmethod
    def code_statements(*, statements: list[ast.stmt]) -> Iterator[ast.stmt]:
        """
        :param statements: A block of statements.
        :return: Its statements other than imports, each documentation string emptied.
        """
        for statement in statements:
            if isinstance(statement, ast.Import) or (
                isinstance(statement, ast.ImportFrom)
                and statement.module != FUTURE_MODULE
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

    def imports(self, *, renames: RenameMap) -> ImportBindings:
        """
        :param renames: The renames to apply first.
        :return: The names the file's imports bind, other than those of ``__future__``.
        """
        renamed = renames.renamed_identifier
        bindings: set[ImportBinding] = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                bindings |= {
                    ImportBinding(
                        bound_name=renamed(
                            identifier=alias.asname or alias.name.split(".")[0]
                        ),
                        source=renamed(identifier=alias.name),
                    )
                    for alias in node.names
                }
            elif isinstance(node, ast.ImportFrom) and node.module != FUTURE_MODULE:
                module = self.imported_module(node=node)
                bindings |= {
                    ImportBinding(
                        bound_name=renamed(identifier=alias.asname or alias.name),
                        source=renamed(identifier=f"{module}.{alias.name}"),
                    )
                    for alias in node.names
                }
        return ImportBindings(bindings=frozenset(bindings))

    def imported_module(self, *, node: ast.ImportFrom) -> str:
        """
        :param node: A ``from`` import of the file.
        :return: The dotted path of the module it imports from, resolved against
            :attr:`package` when it is relative and reaches no higher than its root.
        """
        relative = "." * node.level + (node.module or "")
        parents = node.level - 1
        if node.level == 0 or not self.package or parents > len(self.package):
            return relative
        components = list(self.package[: len(self.package) - parents])
        if node.module:
            components.append(node.module)
        return ".".join(components)

    @cached_property
    def defined_names(self) -> frozenset[str]:
        """
        The names the file's top-level functions, classes and assignments define.
        """
        return frozenset().union(
            *(
                self.names_defined_by(statement=statement)
                for statement in self.tree.body
            )
        )

    @staticmethod
    def names_defined_by(*, statement: ast.stmt) -> frozenset[str]:
        """
        :param statement: A statement.
        :return: The names it defines as a function, a class or an assignment.
        """
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            return frozenset({statement.name})
        if not isinstance(statement, ast.Assign | ast.AnnAssign | ast.AugAssign):
            return frozenset()
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
        )
        return frozenset(
            node.id
            for target in targets
            for node in ast.walk(target)
            if isinstance(node, ast.Name)
        )

    @cached_property
    def import_bindings(self) -> ImportBindings:
        """
        The names the file's imports bind, as the file spells them.
        """
        return self.imports(renames=RenameMap())

    @cached_property
    def import_statements(self) -> str:
        """
        The file's import statements, other than those of ``__future__``, dumped as text
        in the order they occur.
        """
        return "\n".join(
            ast.dump(node)
            for node in ast.walk(self.tree)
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
    def module_documentation(self) -> str | None:
        """
        The documentation string at the top of the file, ``None`` when it has none.
        """
        return ast.get_docstring(self.tree, clean=False)

    @cached_property
    def without_module_documentation(self) -> PythonSource:
        """
        The file without the documentation string at the top, itself when it has none
        or shares its lines with other code.
        """
        first = next(iter(self.tree.body), None)
        if first is None or not self.is_documentation(statement=first):
            return self
        span = LineSpan(lower=first.lineno, upper=first.end_lineno)
        shares_lines = any(
            statement.lineno <= span.upper for statement in self.tree.body[1:2]
        )
        if shares_lines:
            return self
        return self.without(spans=(span,))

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

    def tokens_on_lines(
        self, *, first: int, end: int
    ) -> tuple[tokenize.TokenInfo, ...]:
        """
        :param first: The number of the first line, counted from one.
        :param end: The number of the line after the last.
        :return: The :attr:`significant_tokens` starting on those lines.
        """
        return self.significant_tokens[
            bisect_left(self.significant_token_lines, first) : bisect_left(
                self.significant_token_lines, end
            )
        ]

    @cached_property
    def significant_token_lines(self) -> tuple[int, ...]:
        """
        The line each of :attr:`significant_tokens` starts on, in the same order, which
        never decreases.
        """
        return tuple(token.start[0] for token in self.significant_tokens)

    @staticmethod
    def is_identifier(*, token: tokenize.TokenInfo) -> bool:
        """
        :param token: A token of a Python file.
        :return: Whether it is a name that is not a keyword.
        """
        return token.type == tokenize.NAME and not keyword.iskeyword(token.string)

    def definition_span(self, *, name: str) -> LineSpan:
        """
        :param name: A name a top-level statement of the file defines.
        :return: The lines of that statement, its decorators and, for an assignment,
            the docstring right below it included.
        """
        body = self.tree.body
        index, statement = next(
            (index, statement)
            for index, statement in enumerate(body)
            if name in self.names_defined_by(statement=statement)
        )
        decorators = (
            statement.decorator_list
            if isinstance(
                statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            )
            else []
        )
        first = min([statement.lineno, *(node.lineno for node in decorators)])
        last = statement
        if (
            isinstance(statement, ast.Assign | ast.AnnAssign)
            and index + 1 < len(body)
            and self.is_documentation(statement=body[index + 1])
        ):
            last = body[index + 1]
        return LineSpan(lower=first, upper=last.end_lineno or last.lineno)

    @cached_property
    def lines(self) -> tuple[str, ...]:
        """
        The file's lines, without their line ends.
        """
        return tuple(self.text.splitlines())

    def header_above(self, *, span: LineSpan) -> LineSpan | None:
        """
        :param span: Lines of the file.
        :return: The section header opening right above them, past blank lines,
            ``None`` when there is none.
        """
        header = span.lower - 1
        while header > 0 and not self.lines[header - 1].strip():
            header -= 1
        if header == 0 or not self.lines[header - 1].startswith(
            CommentMarker.SECTION_HEADER
        ):
            return None
        return LineSpan(lower=header, upper=header)

    def lines_of(self, *, span: LineSpan) -> str:
        """
        :param span: Lines of the file.
        :return: Their text.
        """
        return "\n".join(self.text.splitlines()[span.lower - 1 : span.upper]) + "\n"

    @cached_property
    def non_blank_lines(self) -> tuple[str, ...]:
        """
        The file's lines that hold more than whitespace.
        """
        return tuple(line for line in self.text.splitlines() if line.strip())

    def without(self, *, spans: tuple[LineSpan, ...]) -> PythonSource:
        """
        :param spans: Lines of the file.
        :return: The file with those lines left out.
        """
        removed = {line for span in spans for line in range(span.lower, span.upper + 1)}
        kept = [
            text
            for number, text in enumerate(self.text.splitlines(), start=1)
            if number not in removed
        ]
        return PythonSource(text="\n".join(kept) + "\n", package=self.package)
