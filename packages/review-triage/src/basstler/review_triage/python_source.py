"""
The parts of a Python file a change to it is judged by: its code, the names its imports
bind, its documentation strings and its comments.
"""

from __future__ import annotations

import ast
import io
import itertools
import keyword
import tokenize
import warnings
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cache, cached_property

from krrood.class_diagrams.collection_kind import CollectionKind
from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum

from basstler.git.commit_range import FileVersions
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
    The module a ``from`` import reads.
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


class AnnotationName(StrEnum):
    """
    The names of the types an annotation reads through, stops at or declares with.
    """

    OPTIONAL = "Optional"
    """
    A value that may also be ``None``.
    """

    ANNOTATED = "Annotated"
    """
    A type followed by metadata that does not change it.
    """

    LITERAL = "Literal"
    """
    A type allowing only the values it lists.
    """

    TUPLE = "tuple"
    """
    The tuple class, whose annotation ``tuple[X, ...]`` declares any number of ``X``.
    """

    TYPING_TUPLE = "Tuple"
    """
    The tuple class as :mod:`typing` names it, read as :attr:`TUPLE` is.
    """

    CLASS_OBJECT = "type"
    """
    The class of every class, whose annotation ``type[X]`` declares the class ``X``
    itself.
    """

    TYPING_CLASS_OBJECT = "Type"
    """
    The class of every class as :mod:`typing` names it, read as :attr:`CLASS_OBJECT`
    is.
    """

    SELF = "Self"
    """
    The class of the instance or class a method is called on.
    """

    TYPE_VARIABLE = "TypeVar"
    """
    The class whose instances are type variables.
    """


class CommentMarker(StrEnum):
    """
    What a comment with a role in a file's layout starts with.
    """

    SECTION_HEADER = "# %%"
    """
    Opens a section of the file.
    """


class SpecialImportName(StrEnum):
    """
    The names an import statement gives a meaning of their own.
    """

    FUTURE_MODULE = "__future__"
    """
    The module whose imports change how the rest of the file is compiled.
    """

    STAR = "*"
    """
    What an import names to bind every public name of a module.
    """


# %% type annotations


class SequenceClass(StrEnum):
    """
    The standard containers iterating, indexing and removing an item of which give
    their one type argument, by the name of their class or typing alias.
    """

    LIST = "list"
    """
    The list class.
    """

    TYPING_LIST = "List"
    """
    The list class as :mod:`typing` names it.
    """

    SET = "set"
    """
    The set class.
    """

    TYPING_SET = "Set"
    """
    The set class as :mod:`typing` names it.
    """

    FROZENSET = "frozenset"
    """
    The frozenset class.
    """

    TYPING_FROZENSET = "FrozenSet"
    """
    The frozenset class as :mod:`typing` names it.
    """

    ABSTRACT_SET = "AbstractSet"
    """
    Any set.
    """

    MUTABLE_SET = "MutableSet"
    """
    Any set that can be changed.
    """

    SEQUENCE = "Sequence"
    """
    Any sequence.
    """

    MUTABLE_SEQUENCE = "MutableSequence"
    """
    Any sequence that can be changed.
    """

    COLLECTION = "Collection"
    """
    Any sized, iterable container.
    """

    ITERABLE = "Iterable"
    """
    Anything that can be iterated over.
    """

    ITERATOR = "Iterator"
    """
    An iterator.
    """

    GENERATOR = "Generator"
    """
    A generator.
    """

    REVERSIBLE = "Reversible"
    """
    Anything that can be iterated over backwards.
    """

    DEQUE = "deque"
    """
    The double-ended queue class.
    """

    TYPING_DEQUE = "Deque"
    """
    The double-ended queue class as :mod:`typing` names it.
    """

    KEYS_VIEW = "KeysView"
    """
    The view of a mapping's keys.
    """

    VALUES_VIEW = "ValuesView"
    """
    The view of a mapping's values.
    """

    TUPLE = AnnotationName.TUPLE
    """
    The tuple class.
    """

    TYPING_TUPLE = AnnotationName.TYPING_TUPLE
    """
    The tuple class as :mod:`typing` names it.
    """


class MappingClass(StrEnum):
    """
    The standard mappings, by the name of their class or typing alias.
    """

    DICTIONARY = "dict"
    """
    The dictionary class.
    """

    TYPING_DICTIONARY = "Dict"
    """
    The dictionary class as :mod:`typing` names it.
    """

    MAPPING = "Mapping"
    """
    Any mapping.
    """

    MUTABLE_MAPPING = "MutableMapping"
    """
    Any mapping that can be changed.
    """

    DEFAULT_DICTIONARY = "defaultdict"
    """
    The dictionary class filling in missing keys.
    """

    TYPING_DEFAULT_DICTIONARY = "DefaultDict"
    """
    The dictionary class filling in missing keys, as :mod:`typing` names it.
    """

    ORDERED_DICTIONARY = "OrderedDict"
    """
    The dictionary class remembering the order of its keys.
    """


class ContainerMethod(StrEnum):
    """
    The methods of standard containers whose result their type arguments declare.
    """

    COPY = "copy"
    """
    Returns a shallow copy of the container.
    """

    POP = "pop"
    """
    Removes an item and returns it.
    """

    POP_LEFT = "popleft"
    """
    Removes the first item of a double-ended queue and returns it.
    """

    GET = "get"
    """
    Returns the value of a key.
    """

    SET_DEFAULT = "setdefault"
    """
    Returns the value of a key, setting it first when missing.
    """

    KEYS = "keys"
    """
    Returns a view of a mapping's keys.
    """

    VALUES = "values"
    """
    Returns a view of a mapping's values.
    """


@dataclass(frozen=True, kw_only=True)
class ContainerShape:
    """
    How a kind of standard container gives the values it holds.
    """

    class_names: frozenset[str]
    """
    The names of the containers' classes and typing aliases, krrood's collections of
    the kind among them.
    """

    type_argument_count: int
    """
    How many type arguments an annotation of such a container declares what it holds
    with.
    """

    item_methods: frozenset[ContainerMethod]
    """
    The methods returning one of the items indexing gives.
    """


class ContainerKind(ContainerShape, DataclassInstanceEnum):
    """
    The kinds of standard container.
    """

    SEQUENCE = ContainerShape(
        class_names=frozenset(SequenceClass)
        | {
            collection_class.__name__
            for collection_class in CollectionKind.ELEMENT_SEQUENCE.value
        },
        type_argument_count=1,
        item_methods=frozenset({ContainerMethod.POP, ContainerMethod.POP_LEFT}),
    )
    """
    Iterating, indexing and removing an item give its one type argument.
    """

    MAPPING = ContainerShape(
        class_names=frozenset(MappingClass)
        | {
            collection_class.__name__
            for collection_class in CollectionKind.MAPPING.value
        },
        type_argument_count=2,
        item_methods=frozenset(
            {ContainerMethod.GET, ContainerMethod.POP, ContainerMethod.SET_DEFAULT}
        ),
    )
    """
    Iterating gives its first type argument, the key; indexing, ``get``, ``pop`` and
    ``setdefault`` give its second, the value.
    """


@dataclass(frozen=True, kw_only=True)
class MappingView:
    """
    A view a method of a mapping returns.
    """

    method: ContainerMethod
    """
    The method of the mapping returning the view.
    """

    view_class: SequenceClass
    """
    The view's class.
    """

    held_argument: int
    """
    The position of the mapping's type argument the view holds.
    """


class MappingViewMethod(MappingView, DataclassInstanceEnum):
    """
    The methods of a mapping returning a view.
    """

    KEYS = MappingView(
        method=ContainerMethod.KEYS, view_class=SequenceClass.KEYS_VIEW, held_argument=0
    )
    """
    The view of the mapping's keys.
    """

    VALUES = MappingView(
        method=ContainerMethod.VALUES,
        view_class=SequenceClass.VALUES_VIEW,
        held_argument=1,
    )
    """
    The view of the mapping's values.
    """


@dataclass(frozen=True, slots=True, kw_only=True)
class AnnotatedType:
    """
    What a type annotation declares a value to be: an instance of one class, holding the
    values its type arguments declare.
    """

    class_name: str
    """
    The name of the class the value is an instance of.
    """

    arguments: tuple[AnnotatedType | None, ...] = ()
    """
    What the type arguments declare, ``None`` for one allowing no single class; a tuple
    of any length has its one item type only.
    """

    @classmethod
    def from_annotation(
        cls, *, annotation: ast.expr, type_variables: frozenset[str] = frozenset()
    ) -> AnnotatedType | None:
        """
        :param annotation: A type annotation.
        :param type_variables: The type variables in scope, which allow no single
            class.
        :return: What it declares, ``None`` aside, ``None`` when it allows no single
            class.
        """
        if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
            sides = [
                side
                for side in (annotation.left, annotation.right)
                if not (isinstance(side, ast.Constant) and side.value is None)
            ]
            if len(sides) != 1:
                return None
            return cls.from_annotation(
                annotation=sides[0], type_variables=type_variables
            )
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            expression = PythonSource.parse_expression(text=annotation.value)
            if expression is None:
                return None
            return cls.from_annotation(
                annotation=expression, type_variables=type_variables
            )
        if isinstance(annotation, (ast.Name, ast.Attribute)):
            name = PythonSource.referenced_name(expression=annotation)
            return (
                None if name is None or name in type_variables else cls(class_name=name)
            )
        if not isinstance(annotation, ast.Subscript):
            return None
        name = PythonSource.referenced_name(expression=annotation.value)
        elements = annotation.slice
        arguments = elements.elts if isinstance(elements, ast.Tuple) else [elements]
        if name in (AnnotationName.OPTIONAL, AnnotationName.ANNOTATED):
            return cls.from_annotation(
                annotation=arguments[0], type_variables=type_variables
            )
        if name is None or name in type_variables or name == AnnotationName.LITERAL:
            return None
        if (
            name in (AnnotationName.TUPLE, AnnotationName.TYPING_TUPLE)
            and len(arguments) == 2
            and isinstance(arguments[1], ast.Constant)
            and arguments[1].value is Ellipsis
        ):
            arguments = arguments[:1]
        return cls(
            class_name=name,
            arguments=tuple(
                cls.from_annotation(annotation=argument, type_variables=type_variables)
                for argument in arguments
            ),
        )

    @property
    def plain_class(self) -> str | None:
        """
        The class name when the annotation gives it no type arguments, ``None``
        otherwise.
        """
        return None if self.arguments else self.class_name

    @property
    def container_kind(self) -> ContainerKind | None:
        """
        How the value gives what it holds, ``None`` when it is no standard container or
        the annotation does not declare what it holds.
        """
        return next(
            (
                kind
                for kind in ContainerKind
                if self.class_name in kind.class_names
                and len(self.arguments) == kind.type_argument_count
            ),
            None,
        )

    @property
    def element(self) -> AnnotatedType | None:
        """
        What iterating over the value gives, ``None`` when not declared.
        """
        if self.container_kind is None:
            return None
        return self.arguments[0]

    @property
    def item(self) -> AnnotatedType | None:
        """
        What indexing the value with one key gives, ``None`` when not declared.
        """
        if self.container_kind is None:
            return None
        return self.arguments[-1]

    def method_result(self, *, method: str) -> AnnotatedType | None:
        """
        :param method: The name of a method of the value.
        :return: What calling it returns, ``None`` when it is no method of a standard
            container returning a declared value.
        """
        kind = self.container_kind
        if kind is None:
            return None
        if method == ContainerMethod.COPY:
            return self
        if method in kind.item_methods:
            return self.item
        view = next((view for view in MappingViewMethod if view.method == method), None)
        if kind is ContainerKind.MAPPING and view is not None:
            return AnnotatedType(
                class_name=view.view_class,
                arguments=(self.arguments[view.held_argument],),
            )
        return None

    def in_base(self, *, renames: RenameMap) -> AnnotatedType:
        """
        :param renames: The renames from the names it is spelled with to the base
            commit's.
        :return: It with every class named as the base commit names it.
        """
        return AnnotatedType(
            class_name=renames.original_identifier(identifier=self.class_name),
            arguments=tuple(
                None if argument is None else argument.in_base(renames=renames)
                for argument in self.arguments
            ),
        )


@dataclass(frozen=True, kw_only=True)
class IdentifierRenamer(ast.NodeVisitor):
    """
    Replaces, in place, every identifier of a syntax tree that a rename map renames.
    """

    renames: RenameMap
    """
    The renames to apply.
    """

    @cached_property
    def identifier_field_names(self) -> frozenset[str]:
        """
        The name of every :class:`IdentifierField`.
        """
        return frozenset(IdentifierField)

    def generic_visit(self, node: ast.AST) -> None:
        """
        Rename the identifiers *node* holds, then visit its children.

        :param node: The node visited.
        """
        for field_name, value in ast.iter_fields(node):
            if field_name not in self.identifier_field_names:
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
    How many names the file reads before it.
    """

    def may_bind(self, *, name: str) -> bool:
        """
        :param name: A name the file may refer to.
        :return: Whether this binds it, as a star import may bind any name.
        """
        return self.bound_name in (name, SpecialImportName.STAR)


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

    @property
    def bound_names(self) -> frozenset[str]:
        """
        Every name the file binds.
        """
        return frozenset(binding.bound_name for binding in self.bindings)

    def without_readings_of(self, *, names: frozenset[str]) -> NameBindings:
        """
        :param names: Names the file reads.
        :return: These bindings, as if the file read those names nowhere.
        """
        return replace(
            self,
            readings=tuple(
                reading for reading in self.readings if reading.name not in names
            ),
        )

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

    def sources_of(self, *, bound_name: str) -> frozenset[str]:
        """
        :param bound_name: A name the file may bind.
        :return: The dotted path of everything an import may bind it to.
        """
        return frozenset(
            binding.source for binding in self.imports_of(bound_name=bound_name)
        )

    def refers_to(self, *, expression: ast.expr, module: str, member: str) -> bool:
        """
        :param expression: A name or an attribute in the file.
        :param module: The module defining the member.
        :param member: The member's name in it.
        :return: Whether the expression refers to that member through these bindings.
        """
        if isinstance(expression, ast.Name):
            return self.sources_of(bound_name=expression.id) == {f"{module}.{member}"}
        return (
            isinstance(expression, ast.Attribute)
            and expression.attr == member
            and isinstance(expression.value, ast.Name)
            and self.sources_of(bound_name=expression.value.id) == {module}
        )

    def rebindings_of(self, *, bound_name: str) -> tuple[NameBinding, ...]:
        """
        :param bound_name: A name the file may bind.
        :return: Every binding that may bind it, in order, none when all of them bind it
            to the same thing; two modules of one package bind the same package.
        """
        bindings = tuple(
            replace(binding, source=binding.bound_path)
            for binding in self.bindings
            if binding.may_bind(name=bound_name)
        )
        if len({binding.bound_path for binding in bindings}) == 1:
            return ()
        return bindings

    def imports_found_by(self, *, reading: NameReading) -> frozenset[NameBinding]:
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

    def disagreeing_names(self, *, other: NameBindings) -> tuple[str, ...]:
        """
        :param other: The bindings of another version of the file, the same but for its
            imports.
        :return: In order, each name that both may import, or that one may import and
            other code binds, unless the same imports bind it, in the same blocks and
            order, in both; and each a reading finds other imports of, one imported
            alike only when no other explains the reading.
        """
        disagreeing: set[str] = set()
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
                or self.rebindings_of(bound_name=bound_name)
                != other.rebindings_of(bound_name=bound_name)
            ):
                disagreeing.add(bound_name)
        read_differently = (self.imports_read - other.imports_read) + (
            other.imports_read - self.imports_read
        )
        read_names = {
            binding.bound_name for found in read_differently for binding in found
        }
        imported_differently = {
            name
            for name in read_names
            if self.imports_of(bound_name=name) != other.imports_of(bound_name=name)
        }
        return tuple(sorted(disagreeing | (imported_differently or read_names)))

    @property
    def imports_read(self) -> Counter[frozenset[NameBinding]]:
        """
        How often the readings that may find an import find each set of imports; code
        reading only names no import binds may change without changing it.
        """
        return Counter(
            found
            for reading in self.readings
            if (found := self.imports_found_by(reading=reading))
        )


# %% where a part of a file is


@dataclass(frozen=True, kw_only=True)
class SourceSpan:
    """
    Where a part of a file starts and ends, by its lines or by its columns.
    """

    lower: int
    """
    Where it starts.
    """

    upper: int
    """
    Where it ends.
    """


@dataclass(frozen=True, kw_only=True)
class ColumnSpan(SourceSpan):
    """
    Columns of a file, counted from zero in UTF-8 bytes: :attr:`lower` is the first
    column on the first line, :attr:`upper` the one after the last on the last line,
    which may be the smaller of the two when those lines differ.
    """


@dataclass(frozen=True, kw_only=True)
class LineSpan(SourceSpan):
    """
    Consecutive lines of a file, counted from one: :attr:`lower` is the first line and
    :attr:`upper` the last, both included.
    """

    @property
    def line_numbers(self) -> range:
        """
        The number of each line.
        """
        return range(self.lower, self.upper + 1)


# %% where a docstring stands


@dataclass(frozen=True, kw_only=True)
class EnclosingBlock:
    """
    A block of statements that a statement of the block around it holds.
    """

    statement_index: int
    """
    The index of that statement among the code statements around it.
    """

    field_name: str
    """
    The field of the statement holding the block, such as ``body``.
    """


@dataclass(frozen=True, kw_only=True)
class DocstringPlace:
    """
    Where a docstring stands, by the code statements around it, so that two versions
    whose code matches agree on it.
    """

    enclosing_blocks: tuple[EnclosingBlock, ...]
    """
    The blocks holding the docstring, outermost first, the module's body left out.
    """

    preceding_statements: int
    """
    How many code statements of its block come before it.
    """

    preceding_docstrings: int
    """
    How many docstrings stand between the last of them and it.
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
        return self.parse()

    def parse(self) -> ast.Module:
        """
        :return: A new syntax tree of the file, without the warnings Python gives about
            the code it parses.
        :raises SyntaxError: If the file is not valid Python.
        """
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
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
        :return: A new syntax tree of the file with every identifier the renames
            rename replaced.
        :raises SyntaxError: If the file is not valid Python.
        """
        tree = self.parse()
        if renames.renames:
            IdentifierRenamer(renames=renames).visit(tree)
        return tree

    def code_tree(self, *, renames: RenameMap) -> ast.Module:
        """
        :param renames: The renames to apply first.
        :return: The file's syntax tree without its imports, other than those whose
            place matters, and with every documentation string emptied; not to be
            modified, as it is kept for the next call.
        """
        if renames in self.code_trees:
            return self.code_trees[renames]
        tree = self.renamed_tree(renames=renames)
        self.strip_to_code(tree=tree)
        self.code_trees[renames] = tree
        return tree

    @staticmethod
    def strip_to_code(*, tree: ast.Module) -> None:
        """
        Remove, in place, the imports of a file other than those whose place matters,
        and empty every documentation string.

        :param tree: The file's syntax tree.
        """
        fixed_nodes = PythonSource.nodes_whose_place_matters(tree=tree)
        for node in list(ast.walk(tree)):
            for field_name, value in ast.iter_fields(node):
                if isinstance(value, list) and all(
                    isinstance(item, ast.stmt) for item in value
                ):
                    statements = PythonSource.code_statements(
                        statements=value, fixed_nodes=fixed_nodes
                    )
                    setattr(node, field_name, list(statements))

    def code(self, *, renames: RenameMap) -> str:
        """
        :param renames: The renames to apply first.
        :return: :meth:`code_tree`, dumped as text.
        """
        return ast.dump(self.code_tree(renames=renames))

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
                            and below.module == SpecialImportName.FUTURE_MODULE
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
        :return: Its other statements but imports, each documentation string emptied in
            its place.
        """
        for statement in statements:
            if statement not in fixed_nodes and isinstance(
                statement, (ast.Import, ast.ImportFrom)
            ):
                continue
            if PythonSource.is_documentation(statement=statement):
                emptied = ast.copy_location(ast.Constant(""), statement.value)
                yield ast.copy_location(ast.Expr(emptied), statement)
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
        written = dict(zip(ast.walk(tree), ast.walk(self.tree), strict=True))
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
                for binding in self.bindings_of(
                    node=node, written_node=written[node], renames=renames
                )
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

    def bindings_of(
        self, *, node: ast.AST, written_node: ast.AST, renames: RenameMap
    ) -> Iterator[NameBinding]:
        """
        :param node: One node of the file's syntax tree, the renames applied.
        :param written_node: The same node as the file spells it.
        :param renames: The renames to apply to what an import binds, read from
            *written_node*: a renamed definition may live in another module.
        :return: The names it binds itself, its children left aside.
        """
        renamed = renames.renamed_identifier
        match written_node:
            case ast.ImportFrom(module=module) if (
                module == SpecialImportName.FUTURE_MODULE
            ):
                return
            case ast.ImportFrom(names=aliases):
                module = self.imported_module(node=written_node)
                for alias in aliases:
                    source = renamed(identifier=f"{module}.{alias.name}")
                    yield NameBinding(
                        bound_name=renamed(identifier=alias.asname or alias.name),
                        source=source,
                        bound_path=source,
                    )
                return
            case ast.Import(names=aliases):
                for alias in aliases:
                    top_package = renamed(identifier=alias.name.split(".")[0])
                    source = renamed(identifier=alias.name)
                    yield NameBinding(
                        bound_name=(
                            renamed(identifier=alias.asname)
                            if alias.asname
                            else top_package
                        ),
                        source=source,
                        bound_path=source if alias.asname else top_package,
                    )
                return
        match node:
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

    def referenced_names(self, *, renames: RenameMap) -> frozenset[str]:
        """
        :param renames: The renames to apply first.
        :return: The bare names the file's code, imports aside, refers to.
        """
        return frozenset(
            node.id
            for node in ast.walk(self.code_tree(renames=renames))
            if isinstance(node, ast.Name)
        )

    @cached_property
    def decorator_only_names(self) -> frozenset[str]:
        """
        The bare names the file's code refers to only as whole decorators.
        """
        tree = self.code_tree(renames=RenameMap())
        decorators = {
            decorator
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            for decorator in node.decorator_list
        }
        names = [node for node in ast.walk(tree) if isinstance(node, ast.Name)]
        read_elsewhere = {node.id for node in names if node not in decorators}
        return frozenset(node.id for node in names) - read_elsewhere

    @cached_property
    def name_bindings_as_written(self) -> NameBindings:
        """
        :meth:`name_bindings` with no renames applied.
        """
        return self.name_bindings(renames=RenameMap())

    @cached_property
    def import_statements(self) -> str:
        """
        The file's import statements, those of ``__future__`` included, dumped as text
        in the order they occur.
        """
        return "\n".join(
            ast.dump(node)
            for node in self.nodes_in_order(tree=self.tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
        )

    @cached_property
    def documentation(self) -> tuple[str, ...]:
        """
        The file's documentation strings, in the order they occur.
        """
        return tuple(
            statement.value.value for statement in self.documentation_statements
        )

    @cached_property
    def documentation_statements(self) -> tuple[ast.Expr, ...]:
        """
        The statements holding :attr:`documentation`, in the same order.
        """
        return tuple(
            node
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
        The file without the documentation string at the top, itself when it has none or
        shares its lines with other code.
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
        return self.empty_lines(spans=(span,))

    @cached_property
    def comments(self) -> str:
        """
        The text of the file's comments, one per line, in the order they occur.
        """
        return "\n".join(
            token.string.removeprefix("#") for token in self.comment_tokens
        )

    @cached_property
    def comment_tokens(self) -> tuple[tokenize.TokenInfo, ...]:
        """
        The file's comments, in the order they occur.
        """
        return tuple(
            token
            for token in tokenize.generate_tokens(io.StringIO(self.text).readline)
            if token.type == tokenize.COMMENT
        )

    def changed_comment_line(self, *, earlier: PythonSource) -> int:
        """
        :param earlier: An earlier version of the file.
        :return: The line of this version's first comment that reads otherwise than the
            earlier version's comment in its place, else of its last comment, else 1.
        """
        unmatched = itertools.dropwhile(
            lambda pair: pair[1] is not None and pair[0].string == pair[1].string,
            zip(
                self.comment_tokens,
                itertools.chain(earlier.comment_tokens, itertools.repeat(None)),
                strict=False,
            ),
        )
        first_unmatched = next((token for token, _ in unmatched), None)
        if first_unmatched is not None:
            return first_unmatched.start[0]
        return self.comment_tokens[-1].start[0] if self.comment_tokens else 1

    def import_line(self, *, bound_name: str) -> int:
        """
        :param bound_name: A name an import of either version of the file binds.
        :return: The line of this version's first import statement binding it, else of
            its first import statement, else 1.
        """
        statements = [
            node
            for node in self.nodes_in_order(tree=self.tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
        ]
        binding = (
            statement
            for statement in statements
            if any(
                found.bound_name == bound_name
                for found in self.bindings_of(
                    node=statement, written_node=statement, renames=RenameMap()
                )
            )
        )
        found = next(binding, next(iter(statements), None))
        return 1 if found is None else found.lineno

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
    def referenced_name(*, expression: ast.expr) -> str | None:
        """
        :param expression: An expression naming something, such as a decorator, a base
            class or an annotation.
        :return: The last name it refers to, ignoring subscripts and calls, ``None``
            when it is no reference.
        """
        if isinstance(expression, ast.Name):
            return expression.id
        if isinstance(expression, ast.Attribute):
            return expression.attr
        if isinstance(expression, ast.Subscript):
            return PythonSource.referenced_name(expression=expression.value)
        if isinstance(expression, ast.Call):
            return PythonSource.referenced_name(expression=expression.func)
        if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
            annotation = PythonSource.parse_expression(text=expression.value)
            if annotation is None:
                return None
            return PythonSource.referenced_name(expression=annotation)
        return None

    @staticmethod
    def parse_expression(*, text: str) -> ast.expr | None:
        """
        :param text: The text of a string annotation.
        :return: The one expression it holds, ``None`` when it holds anything else.
        """
        source = PythonSource.from_text(text=text)
        if not source.parses:
            return None
        match source.tree.body:
            case [ast.Expr(value=expression)]:
                return expression
        return None

    @staticmethod
    def annotated_parameters(
        *, function: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> dict[str, str]:
        """
        :param function: A function definition.
        :return: The class each parameter is annotated with, for the parameters the
            function's body never assigns to or deletes.
        """
        arguments = function.args
        parameters = [
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
        ]
        assigned = {
            node.id
            for statement in function.body
            for node in ast.walk(statement)
            if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load)
        }
        return {
            parameter.arg: annotated
            for parameter in parameters
            if parameter.annotation is not None
            and parameter.arg not in assigned
            and (
                declared := AnnotatedType.from_annotation(
                    annotation=parameter.annotation
                )
            )
            and (annotated := declared.plain_class)
        }

    @staticmethod
    def is_identifier(*, token: tokenize.TokenInfo) -> bool:
        """
        :param token: A token of a Python file.
        :return: Whether it is a name that is not a keyword.
        """
        return token.type == tokenize.NAME and not keyword.iskeyword(token.string)

    @staticmethod
    def first_line_of(*, statement: ast.stmt) -> int:
        """
        :param statement: A statement.
        :return: Its first line, its decorators included.
        """
        decorators = (
            statement.decorator_list
            if isinstance(
                statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
            )
            else []
        )
        return min([statement.lineno, *(node.lineno for node in decorators)])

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
        first = self.first_line_of(statement=statement)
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

    @cached_property
    def placed_docstrings(self) -> dict[DocstringPlace, ast.Expr]:
        """
        The statements holding the docstrings of the file's functions, classes and
        fields, by where they stand; the module's own is left out.
        """
        return {
            place: statement
            for place, statement in self.docstrings_in(
                block=self.tree.body, enclosing_blocks=()
            )
            if statement is not self.tree.body[0]
        }

    @classmethod
    def docstrings_in(
        cls, *, block: list[ast.stmt], enclosing_blocks: tuple[EnclosingBlock, ...]
    ) -> Iterator[tuple[DocstringPlace, ast.Expr]]:
        """
        :param block: A block of statements.
        :param enclosing_blocks: The blocks down to and including it.
        :return: The docstrings in it and in the blocks its statements hold, each with
            its place.
        """
        code_statements = 0
        docstrings = 0
        for statement in block:
            if isinstance(statement, (ast.Import, ast.ImportFrom)):
                continue
            if cls.is_documentation(statement=statement):
                place = DocstringPlace(
                    enclosing_blocks=enclosing_blocks,
                    preceding_statements=code_statements,
                    preceding_docstrings=docstrings,
                )
                yield place, statement
                docstrings += 1
                continue
            for field_name, value in ast.iter_fields(statement):
                if isinstance(value, list) and any(
                    isinstance(item, ast.stmt) for item in value
                ):
                    held = EnclosingBlock(
                        statement_index=code_statements, field_name=field_name
                    )
                    yield from cls.docstrings_in(
                        block=value, enclosing_blocks=(*enclosing_blocks, held)
                    )
            code_statements += 1
            docstrings = 0

    def without_docstrings_missing_from(self, *, other: PythonSource) -> PythonSource:
        """
        :param other: The other version of the file.
        :return: The file, its line numbers kept, without the docstrings of functions,
            classes and fields that *other* has none in the place of; itself when one
            shares a line with something else or the rest does not parse.
        """
        missing = [
            statement
            for place, statement in self.placed_docstrings.items()
            if place not in other.placed_docstrings
        ]
        if not missing or not all(
            self.stands_alone(statement=statement) for statement in missing
        ):
            return self
        remaining = self.empty_lines(
            spans=tuple(
                LineSpan(lower=statement.lineno, upper=statement.end_lineno)
                for statement in missing
            )
        )
        return remaining if remaining.parses else self

    def stands_alone(self, *, statement: ast.stmt) -> bool:
        """
        :param statement: A statement of the file.
        :return: Whether nothing else, such as a comment, shares its first or last line.
        """
        lines = self.text.splitlines()
        before = lines[statement.lineno - 1].encode()[: statement.col_offset]
        after = lines[statement.end_lineno - 1].encode()[statement.end_col_offset :]
        return not before.strip() and not after.strip()

    def empty_lines(self, *, spans: tuple[LineSpan, ...]) -> PythonSource:
        """
        :param spans: Lines of the file.
        :return: The file with those lines emptied, every other line keeping its number.
        """
        emptied = {line for span in spans for line in span.line_numbers}
        lines = [
            "" if number in emptied else text
            for number, text in enumerate(self.text.splitlines(), start=1)
        ]
        return PythonSource.from_text(
            text="\n".join(lines) + "\n", package=self.package
        )

    def without(self, *, spans: tuple[LineSpan, ...]) -> PythonSource:
        """
        :param spans: Lines of the file.
        :return: The file with those lines left out.
        """
        removed = {line for span in spans for line in span.line_numbers}
        kept = [
            text
            for number, text in enumerate(self.text.splitlines(), start=1)
            if number not in removed
        ]
        return PythonSource.from_text(text="\n".join(kept) + "\n", package=self.package)
