"""
What basstler knows of the standard library, read from ``library.toml``.
"""

from __future__ import annotations

import ast
import builtins
import collections
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache, cached_property

from basstler.code_catalogue.effects.values import (
    InstanceShape,
    Shapes,
    UnknownShape,
    WorldPart,
)
from basstler.code_catalogue.effects.certainty import OpenReason
from basstler.code_catalogue.locations import CodeCatalogueFile
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.resolution import BUILTINS
from basstler.json_model import ValidatedJSONModel
from basstler.text_file import TextFile

# %% the file's records


class LibraryRecord(ValidatedJSONModel):
    """
    What several names of the library have in common.
    """

    names: tuple[str, ...]
    """
    The names described, dotted paths unless :attr:`owner` holds them.
    """

    owner: str | None = None
    """
    The dotted path of the module or class defining every name.
    """

    @property
    def paths(self) -> tuple[str, ...]:
        """
        The dotted path of each name described.
        """
        return tuple(
            name if self.owner is None else f"{self.owner}.{name}"
            for name in self.names
        )


class LibraryClass(LibraryRecord):
    """
    Classes of the library.
    """

    bases: tuple[str, ...] = ()
    """
    Their bases, where the description covers what they inherit.
    """

    is_immutable: bool = False
    """
    Whether nothing can change an instance.
    """

    is_recognized_by_methods: bool = False
    """
    Whether :func:`isinstance` takes any object with the right methods for an instance.
    """

    held: str | None = None
    """
    What iterating over an instance gives: its ``element`` or ``key``; ``None`` where
    that is not described.
    """

    calls_own: tuple[str, ...] = ()
    """
    Methods that the others call on the instance, so that they run a subclass's own.
    """

    stands_for: str | None = None
    """
    The documented class a name this description makes up stands for.
    """


class LibraryResult(LibraryRecord):
    """
    What reading a name of the library, or calling it, gives and touches.
    """

    returns: str | None = None
    """
    The type of what it gives, spelled with dotted paths; ``None`` when it is described
    by another key or unknown.
    """

    returns_receiver_copy: bool = False
    """
    Whether it gives another instance of the class it is read from.
    """

    reads_world: tuple[WorldPart, ...] = ()
    """
    The parts of the outside world it reads.
    """


class LibraryValue(LibraryResult):
    """
    Values of the library that are no functions, and properties of its classes.
    """

    belongs_to: WorldPart | None = None
    """
    The part of the outside world the object is, ``None`` for one that is none.
    """


class OperatorRun(ValidatedJSONModel):
    """
    A special method a function of the library runs on some of its arguments.
    """

    arguments: tuple[str, ...]
    """
    The arguments, named as :class:`LibraryFunction` does.
    """

    methods: tuple[str, ...]
    """
    The method, then those run instead when a class does not have it. A last
    ``__iter__`` stands for iterating over the argument.
    """

    may_be_skipped: bool = False
    """
    Whether some calls that raise nothing do not run it.
    """

    catches: str | None = None
    """
    The dotted path of the exceptions of the method that go no further.
    """


class LibraryFunction(LibraryResult):
    """
    Functions and methods of the library.

    An argument is named by its position, its keyword, ``receiver``, ``*`` for all,
    ``only`` for a single positional one, or ``several`` for more than one.
    """

    returns_itself: bool = False
    """
    Whether it is a class, and calling it makes an instance.
    """

    is_shared: bool = False
    """
    Whether what it gives is an object that others hold too.
    """

    returns_argument: tuple[str, ...] = ()
    """
    The arguments it may give back.
    """

    returns_element_of: tuple[str, ...] = ()
    """
    The arguments one of whose elements it may give.
    """

    returns_value_of: tuple[str, ...] = ()
    """
    The mappings one of whose values it may give.
    """

    keeps_elements_of: tuple[str, ...] = ()
    """
    The arguments whose elements the result holds.
    """

    keeps_values_of: tuple[str, ...] = ()
    """
    The mappings whose values the result holds.
    """

    gives_answers: bool = False
    """
    Whether the result holds what the functions it calls give, not what it iterates over.
    """

    leading_tuple_types: tuple[str, ...] | None = None
    """
    The types each tuple the result holds starts with, before an item of each argument
    iterated over; ``None`` when it does not hold such tuples.
    """

    keeps_items_of: tuple[str, ...] = ()
    """
    The mappings whose pairs of key and value the result holds.
    """

    changes: tuple[str, ...] = ()
    """
    The arguments it changes.
    """

    changes_world: tuple[WorldPart, ...] = ()
    """
    The parts of the outside world it changes.
    """

    writes_to: tuple[str, ...] = ()
    """
    The arguments it writes text to in place of the outside world, unless they are
    ``None``.
    """

    flushes_with: tuple[str, ...] = ()
    """
    The arguments that may make it also flush those of :attr:`writes_to`.
    """

    operators: tuple[OperatorRun, ...] = ()
    """
    The special methods it runs on its arguments.
    """

    element_operators: tuple[tuple[str, ...], ...] = ()
    """
    The special methods it runs on what its receiver and its arguments hold, each with
    those run instead when a class does not have it.
    """

    keys: tuple[str, ...] = ()
    """
    The arguments it looks for by their hash and by comparing them.
    """

    leaves_alone: tuple[str, ...] = ()
    """
    The arguments it only keeps or gives back, running none of their code.
    """

    writes: tuple[str, ...] = ()
    """
    The arguments it writes into the message of an exception.
    """

    iterates: tuple[str, ...] = ()
    """
    The arguments it iterates over, then or once the result is iterated over.
    """

    collects: tuple[str, ...] = ()
    """
    The arguments it makes a list of by way of their iterator.
    """

    reverses: tuple[str, ...] = ()
    """
    The arguments it iterates over from their end.
    """

    spreads: tuple[str, ...] = ()
    """
    The arguments it reads every key and value of.
    """

    may_leave_elements: bool = False
    """
    Whether it may return before it has reached the last element of :attr:`iterates`.
    """

    advances: tuple[str, ...] = ()
    """
    The arguments it asks for their next element.
    """

    calls: tuple[str, ...] = ()
    """
    The arguments it calls, with elements of the others.
    """

    starts_from: tuple[str, ...] = ()
    """
    The arguments it passes on to what it calls, as they are.
    """

    repeats_with_answer: bool = False
    """
    Whether it passes a function it calls what that function gave before.
    """

    calls_elsewhere: tuple[str, ...] = ()
    """
    The dotted paths of methods it may run on instances it was not given.
    """

    calls_with_receiver: tuple[str, ...] = ()
    """
    The arguments it calls with elements of its receiver.
    """

    raises: tuple[str, ...] = ()
    """
    The exceptions it raises for some values, builtin ones without their module.
    """

    raises_only_with: tuple[str, ...] = ()
    """
    The arguments without any of which it raises nothing; none when it may always raise.
    """

    silenced_by: tuple[str, ...] = ()
    """
    The arguments that, written as ``True``, keep it from raising those exceptions.
    """

    ends_program: bool = False
    """
    Whether the program ends there, so that nothing after it is reached.
    """

    always_raises: str | None = None
    """
    The exception every call ends in.
    """

    @cached_property
    def followed_arguments(self) -> frozenset[str]:
        """
        The arguments of which it is known what the function does with them.
        """
        named = (
            *(operator.arguments for operator in self.operators),
            self.calls,
            self.calls_with_receiver,
            self.keys,
            self.iterates,
            self.collects,
            self.reverses,
            self.spreads,
            self.advances,
            self.leaves_alone,
        )
        return frozenset().union(*named)

    @property
    def gives_iterator(self) -> bool:
        """
        Whether it iterates over its arguments only while its result is iterated over.
        """
        return (self.returns or "").startswith(ITERATOR)

    @property
    def only_computes(self) -> bool:
        """
        Whether calling it does nothing but give a result of a known type.
        """
        gives = self.returns is not None or self.returns_receiver_copy
        return gives and not (
            self.changes
            or self.reads_world
            or self.changes_world
            or self.raises
            or self.always_raises
            or self.ends_program
            or self.calls
            or self.operators
            or self.iterates
            or self.collects
            or self.reverses
            or self.spreads
            or self.advances
        )


class LibraryDescription(ValidatedJSONModel):
    """
    The whole file.
    """

    classes: tuple[LibraryClass, ...]
    """
    The classes described.
    """

    values: tuple[LibraryValue, ...]
    """
    The values described.
    """

    functions: tuple[LibraryFunction, ...]
    """
    The functions described.
    """


# %% looking names up


EXCEPTION_BASES = {
    f"{BUILTINS}.{name}": tuple(
        f"{BUILTINS}.{base.__name__}" for base in value.__bases__
    )
    for name, value in vars(builtins).items()
    if isinstance(value, type) and issubclass(value, BaseException)
}
"""
The bases of every builtin exception, whose own code calls and changes nothing.
"""

ITERATION_END = f"{BUILTINS}.{StopIteration.__name__}"
"""
The exception that ends an iteration.
"""

EXCEPTION_GROUP = f"{BUILTINS}.{BaseExceptionGroup.__name__}"
"""
The class of every group of exceptions.
"""

GENERATOR = DefinitionPlace("builtins.generator")
"""
The class of an iterator that runs code of its own whenever an item is asked for.
"""

WORLD_CLASSES = frozenset(("builtins.read_file", "builtins.text_file", "os.environ"))
"""
The described classes whose objects are parts of the outside world.
"""

BASE_EXCEPTION = f"{BUILTINS}.{BaseException.__name__}"
"""
The class every exception inherits from.
"""

ITERATOR = f"{BUILTINS}.iterator"
"""
What a library function that works while its result is iterated over gives.
"""

OBJECT = f"{BUILTINS}.{object.__name__}"
"""
The class every class inherits from.
"""

ALIASES = {
    "typing.List": "builtins.list",
    "typing.Dict": "builtins.dict",
    "typing.Set": "builtins.set",
    "typing.FrozenSet": "builtins.frozenset",
    "typing.Tuple": "builtins.tuple",
    "typing.Type": "builtins.type",
    "typing.Text": "builtins.str",
    "typing.DefaultDict": "collections.defaultdict",
    "typing.OrderedDict": "collections.OrderedDict",
    "typing.Counter": "collections.Counter",
    "typing.Deque": "collections.deque",
    "typing.Pattern": "re.Pattern",
    "typing.Match": "re.Match",
    "typing.AbstractSet": "collections.abc.Set",
    "builtins.EnvironmentError": "builtins.OSError",
    "builtins.IOError": "builtins.OSError",
    "posixpath": "os.path",
}
"""
Second names of what the description names once.
"""

SHARED_NAMES = (
    "Callable",
    "Collection",
    "Container",
    "Generator",
    "Hashable",
    "ItemsView",
    "Iterable",
    "Iterator",
    "KeysView",
    "Mapping",
    "MutableMapping",
    "MutableSequence",
    "MutableSet",
    "Reversible",
    "Sequence",
    "Sized",
    "ValuesView",
)
"""
The names :mod:`typing` and :mod:`collections.abc` share.
"""


@dataclass(frozen=True)
class Library:
    """
    Answers what a name of the standard library is and does.
    """

    description: LibraryDescription
    """
    The file read.
    """

    @classmethod
    @cache
    def shipped(cls) -> Library:
        """
        :return: The description this release ships.
        """
        return cls(
            LibraryDescription.from_json(
                tomllib.loads(TextFile(CodeCatalogueFile.LIBRARY).read())
            )
        )

    @cached_property
    def classes(self) -> dict[str, LibraryClass]:
        """
        Each class described, by dotted path.
        """
        described = {
            path: LibraryClass((path,), bases=bases)
            for path, bases in EXCEPTION_BASES.items()
        }
        for record in self.description.classes:
            described |= dict.fromkeys(record.paths, record)
        return described

    @cached_property
    def values(self) -> dict[str, LibraryValue]:
        """
        Each value described, by dotted path.
        """
        return {
            path: record for record in self.description.values for path in record.paths
        }

    @cached_property
    def functions(self) -> dict[str, LibraryFunction]:
        """
        Each function described, by dotted path.
        """
        return {
            path: record
            for record in self.description.functions
            for path in record.paths
        }

    @staticmethod
    def lacks_attribute(path: str, name: str) -> bool:
        """
        :param path: The dotted path of a class.
        :param name: The name of an attribute.
        :return: Whether it is a built-in class whose instances do not have it.
        """
        module, _, class_name = path.rpartition(".")
        built_in = vars(builtins).get(class_name)
        return (
            module == BUILTINS
            and isinstance(built_in, type)
            and not issubclass(built_in, BaseException)
            and built_in not in (object, type, super)
            and name not in dir(built_in)
        )

    def has_code(self, path: str) -> bool:
        """
        :param path: A dotted path.
        :return: Whether a function or class is known to be there.
        """
        owner, _, name = path.rpartition(".")
        return (
            path in self.functions or path in self.classes or self.defines(owner, name)
        )

    @staticmethod
    def defines(path: str, name: str) -> bool:
        """
        :param path: The dotted path of a class.
        :param name: The name of a method.
        :return: Whether it is a concrete collection or value Python ships whose own
            code has the method, described or not.
        """
        module, _, class_name = path.rpartition(".")
        shipped = {BUILTINS: builtins, collections.__name__: collections}.get(module)
        owner = None if shipped is None else vars(shipped).get(class_name)
        return isinstance(owner, type) and path != OBJECT and name in vars(owner)

    @staticmethod
    @cache
    def canonical(path: str) -> str:
        """
        :param path: A dotted path outside the commit.
        :return: The path the description names the same thing by.
        """
        path = ALIASES.get(path, path)
        module, _, name = path.partition(".")
        if module in ("typing", "typing_extensions") and name in SHARED_NAMES:
            return f"collections.abc.{name}"
        if module == "typing_extensions":
            return f"typing.{name}"
        return path

    def shown(self, path: str) -> str:
        """
        :param path: The dotted path of a function described.
        :return: The path its documentation names it by.
        """
        owner, _, name = path.rpartition(".")
        described = self.classes.get(owner)
        is_made_up = described is not None and described.stands_for is not None
        return f"{described.stands_for}.{name}" if is_made_up else path

    def linear_bases(self, path: str) -> tuple[str, ...]:
        """
        :param path: A class described.
        :return: It and every class it inherits from, in the order members are looked
            up.
        """
        found: dict[str, None] = {path: None}
        for base in self.classes[path].bases:
            found |= dict.fromkeys(self.linear_bases(base))
        found.pop(OBJECT, None)
        return (*found, OBJECT)

    def is_subclass(self, path: str, base: str) -> bool:
        """
        :param path: A class described.
        :param base: A class.
        :return: Whether the first is the second or inherits from it.
        """
        return base in self.linear_bases(path)

    def method(self, class_path: str, name: str) -> tuple[str, LibraryFunction] | None:
        """
        :param class_path: A class described.
        :param name: The name of a method.
        :return: The path and description of the method an instance has by that name,
            ``None`` when it is not described.
        """
        for base in self.linear_bases(class_path):
            path = f"{base}.{name}"
            if path in self.functions:
                return path, self.functions[path]
            if self.defines(base, name):
                return None
        return None

    def attribute(self, class_path: str, name: str) -> LibraryValue | None:
        """
        :param class_path: A class described.
        :param name: The name of an attribute.
        :return: Its description, ``None`` when there is none.
        """
        paths = (f"{base}.{name}" for base in self.linear_bases(class_path))
        return next((self.values[path] for path in paths if path in self.values), None)

    # %%% types

    @staticmethod
    @cache
    def type_shapes(text: str) -> Shapes:
        """
        :param text: A type as the description spells it.
        :return: What a value of that type may be.
        """
        return frozenset(Library.shapes_written(ParsedSource(text).expression))

    @staticmethod
    def shapes_written(expression: ast.expr) -> Iterator[InstanceShape]:
        """
        :param expression: A type as the description spells it.
        :return: Each thing a value of that type may be.
        """
        if isinstance(expression, ast.BinOp):
            yield from Library.shapes_written(expression.left)
            yield from Library.shapes_written(expression.right)
            return
        arguments: list[ast.expr] = []
        if isinstance(expression, ast.Subscript):
            written = expression.slice
            arguments = written.elts if isinstance(written, ast.Tuple) else [written]
            expression = expression.value
        yield InstanceShape(
            DefinitionPlace(".".join(ParsedSource.dotted_path(expression))),
            tuple(
                frozenset(Library.shapes_written(argument))
                for argument in arguments
                if not isinstance(argument, ast.Constant)
            ),
            is_exact=False,
        )


UNKNOWN_SHAPES: Shapes = frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),))
"""
Something of which nothing is known.
"""
