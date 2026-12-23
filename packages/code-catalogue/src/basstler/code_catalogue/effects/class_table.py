"""
The classes of a commit with what each inherits, and the classes the source shows to
inherit from each.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import cached_property

from basstler.code_catalogue.effects.certainty import OpenReason
from basstler.code_catalogue.effects.code_units import (
    ClassCode,
    CodeUnit,
    PropertyPart,
)
from basstler.code_catalogue.effects.library import OBJECT, Library
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.resolution import NameTarget
from basstler.code_catalogue.scopes import FunctionBinding, FunctionNode, ReadingContext

HARMLESS_CLASS_DECORATORS = frozenset(
    (
        "dataclasses.dataclass",
        "enum.unique",
        "functools.total_ordering",
        "typing.dataclass_transform",
        "typing.final",
        "typing.runtime_checkable",
        "typing_extensions.dataclass_transform",
        "typing_extensions.final",
        "typing_extensions.runtime_checkable",
    )
)
"""
The decorators known to give back the class they are applied to.
"""

STRUCTURAL_BASES = frozenset(("typing.Protocol", "typing_extensions.Protocol"))
"""
The bases of a class whose instances need not inherit from it.
"""

FIELD_DESCRIPTIONS = frozenset(("dataclasses.field",))
"""
The functions a class body calls to describe a field instead of binding its value.
"""

HARMLESS_METACLASSES = frozenset(("abc.ABCMeta", "builtins.type"))
"""
The metaclasses that add no code of their own to a class.
"""

# %% one class


@dataclass(frozen=True)
class UndecidedBase:
    """
    A base the source does not decide, or that nothing describes.
    """

    path: str | None = None
    """
    Its dotted path where the source decides it.
    """


@dataclass(frozen=True)
class DescribedBase:
    """
    A base the library description covers.
    """

    path: str
    """
    Its dotted path.
    """


@dataclass(frozen=True)
class AnnotatedField:
    """
    An annotation of an attribute of a class.
    """

    annotation: ast.expr
    """
    The annotation.
    """

    context: ReadingContext
    """
    The place it is.
    """

    default: ast.expr | None = None
    """
    What the class body assigns it at once.
    """


@dataclass(frozen=True, eq=False)
class ClassEntry:
    """
    A class of the commit with its own members.
    """

    code: ClassCode
    """
    Its syntax.
    """

    units: tuple[CodeUnit, ...]
    """
    The functions its body holds.
    """

    @property
    def place(self) -> DefinitionPlace:
        """
        Its qualified name and file.
        """
        return self.code.place

    @cached_property
    def undecided_names(self) -> frozenset[str]:
        """
        The names its body binds only under a condition, deletes again, or gives to
        something else than the function it defines by it.
        """
        reader = self.code.reader.module.scope_reader
        bound_again = {
            name
            for name, bindings in self.code.body.scopes[0].bindings.items()
            if len(bindings) > 1
            and not all(isinstance(one, FunctionBinding) for one in bindings)
        }
        always_bound = reader.names_always_bound(self.code.node.body)
        return (self.body_names - always_bound) | bound_again

    @cached_property
    def members(self) -> tuple[CodeUnit, ...]:
        """
        :attr:`units`, each told whether the class may hold something else by its name.
        """
        return tuple(
            replace(unit, replacement=OpenReason.COMPUTED)
            if unit.node.name in self.undecided_names
            else unit
            for unit in self.units
        )

    @cached_property
    def functions(self) -> dict[str, tuple[CodeUnit, ...]]:
        """
        The functions its body defines by each name, a property's setter and deleter
        left out.
        """
        found: dict[str, tuple[CodeUnit, ...]] = {}
        for unit in self.members:
            if unit.property_part is None:
                found[unit.node.name] = (*found.get(unit.node.name, ()), unit)
        return found

    @cached_property
    def method_names(self) -> frozenset[str]:
        """
        Every name its body gives something that may be a method.
        """
        emptied = {
            target.id
            for node in self.code.reader.module.scope_reader.own_statements(
                self.code.node.body
            )
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant)
            and node.value.value is None
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        return frozenset(self.functions) | (self.body_names - emptied)

    def property_function(self, name: str, part: PropertyPart) -> CodeUnit | None:
        """
        :param name: The name of a property.
        :param part: One of its further functions.
        :return: That function, ``None`` when the class does not define it.
        """
        return next(
            (
                unit
                for unit in self.members
                if unit.property_part is part and unit.node.name == name
            ),
            None,
        )

    @cached_property
    def fields(self) -> dict[str, AnnotatedField]:
        """
        Each attribute it annotates, in its body or on a method's receiver.
        """
        reader = self.code.reader
        found: dict[str, AnnotatedField] = {}
        for unit in self.units:
            if not isinstance(unit.node, FunctionNode):
                continue
            for assigned in reader.receiver_assignments(unit.node, self.code.body):
                if assigned.annotation is not None:
                    found.setdefault(
                        assigned.name, AnnotatedField(assigned.annotation, unit.context)
                    )
        for node in reader.module.scope_reader.own_statements(self.code.node.body):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                found[node.target.id] = AnnotatedField(
                    node.annotation, self.code.body, node.value
                )
        return found

    @cached_property
    def body_names(self) -> frozenset[str]:
        """
        Every name its body binds.
        """
        return frozenset(self.code.body.scopes[0].bindings) - {
            name
            for name, one in self.fields.items()
            if one.context is self.code.body and one.default is None
        }

    @cached_property
    def shared_names(self) -> frozenset[str]:
        """
        The names its body binds to something that all instances hold.
        """
        made_for_each = {
            name
            for name, one in self.fields.items()
            if isinstance(one.default, ast.Call)
            and self.is_among(FIELD_DESCRIPTIONS, one.default.func, one.context)
        }
        return self.body_names - made_for_each

    @cached_property
    def receiver_names(self) -> frozenset[str]:
        """
        The attributes its methods assign on their receiver.
        """
        reader = self.code.reader
        return frozenset(
            assigned.name
            for unit in self.units
            if isinstance(unit.node, FunctionNode)
            for assigned in reader.receiver_assignments(unit.node, self.code.body)
        )

    @cached_property
    def is_rewritten(self) -> bool:
        """
        Whether a decorator or metaclass may put something else in its place or add code
        to it.
        """
        reader = self.code.reader
        for decorator in self.code.node.decorator_list:
            if not self.is_among(
                HARMLESS_CLASS_DECORATORS, reader.applied(decorator), self.code.generic
            ):
                return True
        return any(
            keyword.arg != "metaclass"
            or not self.is_among(HARMLESS_METACLASSES, keyword.value, self.code.generic)
            for keyword in self.code.node.keywords
        )

    def is_among(
        self, names: frozenset[str], expression: ast.expr, context: ReadingContext
    ) -> bool:
        """
        :param names: Dotted paths outside the commit.
        :param expression: An expression of the class's header.
        :param context: The place it is.
        :return: Whether it is known to name one of them.
        """
        named = self.code.reader.meaning(expression, context)
        return (
            isinstance(named, NameTarget)
            and named.file is None
            and named.qualified_name in names
        )

    def decorator_named(self, path: str) -> ast.expr | None:
        """
        :param path: The dotted path of a decorator outside the commit.
        :return: Where it is applied to the class, ``None`` when it is not known to be.
        """
        reader = self.code.reader
        return next(
            (
                decorator
                for decorator in self.code.node.decorator_list
                if self.is_among(
                    frozenset((path,)), reader.applied(decorator), self.code.generic
                )
            ),
            None,
        )

    @cached_property
    def is_dataclass(self) -> bool:
        """
        Whether the standard dataclass decorator is known to be applied to it.
        """
        return self.decorator_named("dataclasses.dataclass") is not None

    @cached_property
    def has_generated_initializer(self) -> bool:
        """
        Whether the dataclass decorator writes its initializer.
        """
        decorator = self.decorator_named("dataclasses.dataclass")
        is_told_not_to = isinstance(decorator, ast.Call) and any(
            keyword.arg == "init"
            and isinstance(keyword.value, ast.Constant)
            and not keyword.value.value
            for keyword in decorator.keywords
        )
        return decorator is not None and not is_told_not_to

    @cached_property
    def has_generated_order(self) -> bool:
        """
        Whether :func:`functools.total_ordering` writes the comparisons it lacks.
        """
        return self.decorator_named("functools.total_ordering") is not None

    @cached_property
    def metaclass(self) -> ast.expr | None:
        """
        The metaclass its header names, ``None`` for none or one adding no code.
        """
        return next(
            (
                keyword.value
                for keyword in self.code.node.keywords
                if keyword.arg == "metaclass"
                and not self.is_among(
                    HARMLESS_METACLASSES, keyword.value, self.code.generic
                )
            ),
            None,
        )


LinearBase = ClassEntry | DescribedBase | UndecidedBase
"""
A class in the order members are looked up in.
"""


# %% every class


@dataclass(frozen=True, eq=False)
class ClassTable:
    """
    Every class of a commit.
    """

    entries: dict[DefinitionPlace, ClassEntry]
    """
    Each class defined once, by its place.
    """

    library: Library
    """
    What describes the classes outside the commit.
    """

    linear: dict[DefinitionPlace, tuple[LinearBase, ...]]
    """
    The answers of :meth:`linear_bases` so far.
    """

    @classmethod
    def from_code(
        cls, classes: Iterable[ClassCode], units: Iterable[CodeUnit], library: Library
    ) -> ClassTable:
        """
        :param classes: The classes of a commit.
        :param units: Its units.
        :param library: What describes the classes outside it.
        :return: Its table, without a class defined twice under one name.
        """
        by_class: dict[DefinitionPlace, list[CodeUnit]] = {}
        for unit in units:
            if unit.class_place is not None:
                by_class.setdefault(unit.class_place, []).append(unit)
        found: dict[DefinitionPlace, ClassEntry | None] = {}
        for code in classes:
            entry = ClassEntry(code, tuple(by_class.get(code.place, ())))
            found[code.place] = None if code.place in found else entry
        return cls(
            {place: entry for place, entry in found.items() if entry is not None},
            library,
            {},
        )

    # %%% inheritance

    def bases_of(self, entry: ClassEntry) -> Iterator[LinearBase]:
        """
        :param entry: A class of the commit.
        :return: Its bases, in order.
        """
        for base in entry.code.node.bases:
            named = entry.code.reader.meaning(base, entry.code.generic)
            if not isinstance(named, NameTarget):
                yield UndecidedBase()
                continue
            place = DefinitionPlace(named.qualified_name, named.file)
            if place in self.entries:
                yield self.entries[place]
                continue
            path = self.library.canonical(named.qualified_name)
            if named.file is None and path in self.library.classes:
                yield DescribedBase(path)
            else:
                yield UndecidedBase(path if named.file is None else None)

    def linear_bases(
        self, place: DefinitionPlace, below: frozenset[DefinitionPlace] = frozenset()
    ) -> tuple[LinearBase, ...]:
        """
        :param place: A class of the commit.
        :param below: The classes being linearized, so a cycle ends.
        :return: It and every class it inherits from, in the order Python looks members
            up; an undecided base stands for all it inherits.
        """
        if place in self.linear:
            return self.linear[place]
        if place in below or place not in self.entries:
            return (UndecidedBase(),)
        entry = self.entries[place]
        bases = tuple(self.bases_of(entry))
        orders = [
            self.linear_bases(base.place, below | {place})
            if isinstance(base, ClassEntry)
            else tuple(map(DescribedBase, self.library.linear_bases(base.path)))
            if isinstance(base, DescribedBase)
            else (base,)
            for base in bases
        ]
        merged = (entry, *self.merged([*orders, bases]))
        if not bases:
            merged = (entry, DescribedBase(OBJECT))
        self.linear[place] = merged
        return merged

    @staticmethod
    def merged(orders: list[tuple[LinearBase, ...]]) -> Iterator[LinearBase]:
        """
        :param orders: The order of each base, then the bases themselves.
        :return: The one order respecting all of them; an undecided base where there is
            none, which Python refuses too.
        """
        remaining = [list(order) for order in orders if order]
        while remaining:
            head = next(
                (
                    order[0]
                    for order in remaining
                    if not any(order[0] in other[1:] for other in remaining)
                ),
                None,
            )
            if head is None:
                yield UndecidedBase()
                return
            yield head
            for order in remaining:
                if order[0] == head:
                    del order[0]
            remaining = [order for order in remaining if order]

    @cached_property
    def subclasses(self) -> dict[DefinitionPlace, tuple[ClassEntry, ...]]:
        """
        The classes of the commit known to inherit from each class, at any depth.
        """
        found: dict[DefinitionPlace, list[ClassEntry]] = {}
        for entry in self.entries.values():
            for base in self.linear_bases(entry.place)[1:]:
                if isinstance(base, ClassEntry):
                    found.setdefault(base.place, []).append(entry)
                elif isinstance(base, DescribedBase):
                    found.setdefault(DefinitionPlace(base.path), []).append(entry)
        return {place: tuple(entries) for place, entries in found.items()}

    @cached_property
    def places_by_name(self) -> dict[str, tuple[DefinitionPlace, ...]]:
        """
        The commit's classes of each qualified name, one per file.
        """
        found: dict[str, tuple[DefinitionPlace, ...]] = {}
        for place in self.entries:
            found[place.qualified_name] = (*found.get(place.qualified_name, ()), place)
        return found

    def are_related(self, one: str, other: str) -> bool:
        """
        :param one: The qualified name of a class.
        :param other: The qualified name of a class.
        :return: Whether one of them is known to inherit from the other.
        """
        return any(
            self.is_subclass(first, second) or self.is_subclass(second, first)
            for first in self.places_by_name.get(one, ())
            for second in self.places_by_name.get(other, ())
        )

    def is_known(self, place: DefinitionPlace) -> bool:
        """
        :param place: A class.
        :return: Whether the commit defines it once or the library description covers it.
        """
        return place in self.entries or (
            place.file is None and place.qualified_name in self.library.classes
        )

    def lookup_order(self, place: DefinitionPlace) -> tuple[LinearBase, ...]:
        """
        :param place: A class.
        :return: It and what it inherits from, in the order members are looked up.
        """
        if place in self.entries:
            return self.linear_bases(place)
        if self.is_known(place):
            return tuple(
                map(DescribedBase, self.library.linear_bases(place.qualified_name))
            )
        return (UndecidedBase(place.qualified_name if place.file is None else None),)

    def is_subclass(self, place: DefinitionPlace, base: DefinitionPlace) -> bool | None:
        """
        :param place: A class.
        :param base: A class.
        :return: Whether the first is the second or inherits from it, ``None`` when the
            source does not decide it.
        """
        if place == base or base.qualified_name == OBJECT:
            return True
        order = self.lookup_order(place)
        for one in order:
            if isinstance(one, ClassEntry) and one.place == base:
                return True
            if isinstance(one, DescribedBase) and one.path == base.qualified_name:
                return base.file is None
        if any(isinstance(one, UndecidedBase) for one in order):
            return None
        return False if self.is_known(base) else None

    def is_structural(self, place: DefinitionPlace) -> bool:
        """
        :param place: A class.
        :return: Whether an instance of it need not inherit from it.
        """
        entry = self.entries.get(place)
        return entry is not None and any(
            entry.is_among(STRUCTURAL_BASES, base, entry.code.generic)
            for base in entry.code.node.bases
        )

    def recognizes(self, place: DefinitionPlace, base: DefinitionPlace) -> bool | None:
        """
        :param place: A class.
        :param base: A class.
        :return: Whether :func:`isinstance` takes instances of the first for instances of
            the second, ``None`` when the source does not decide it.
        """
        inherits = self.is_subclass(place, base)
        described = self.library.classes.get(base.qualified_name)
        if inherits is False and (
            self.is_structural(base)
            or described is not None
            and described.is_recognized_by_methods
        ):
            return None
        return inherits

    @cached_property
    def partly_known_members(self) -> dict[str, tuple[ClassEntry, ...]]:
        """
        The classes with a base the source does not decide, by each name they define.
        """
        found: dict[str, list[ClassEntry]] = {}
        for entry in self.entries.values():
            if UndecidedBase() in self.linear_bases(entry.place):
                for name in {*entry.functions, *entry.body_names}:
                    found.setdefault(name, []).append(entry)
        return {name: tuple(entries) for name, entries in found.items()}

    def may_be_overridden(self, place: DefinitionPlace, name: str) -> bool:
        """
        :param place: A class.
        :param name: The name of a member.
        :return: Whether a class not known to inherit from it defines the member and
            may inherit from it.
        """
        related = {*self.lookup_order(place), *self.subclasses.get(place, ())}
        return any(
            entry not in related for entry in self.partly_known_members.get(name, ())
        )

    def replacing(self, path: str, name: str) -> tuple[CodeUnit, ...]:
        """
        :param path: The dotted path of a class of the library.
        :param name: The name of a method.
        :return: The functions of that name in classes that are or may be subclasses.
        """
        return tuple(
            unit
            for entry in self.entries.values()
            if name in entry.functions
            and self.is_subclass(entry.place, DefinitionPlace(path)) is not False
            for unit in entry.functions[name]
        )

    def related(self, place: DefinitionPlace) -> tuple[ClassEntry, ...]:
        """
        :param place: A class.
        :return: The classes of the commit among it, its bases and its known subclasses.
        """
        inherited = (
            base for base in self.lookup_order(place) if isinstance(base, ClassEntry)
        )
        return (*inherited, *self.subclasses.get(place, ()))

    def overriding(self, place: DefinitionPlace, name: str) -> tuple[ClassEntry, ...]:
        """
        :param place: A class.
        :param name: The name of a member.
        :return: The known subclasses that define the member anew.
        """
        return tuple(
            entry
            for entry in self.subclasses.get(place, ())
            if name in entry.functions or name in entry.body_names
        )
