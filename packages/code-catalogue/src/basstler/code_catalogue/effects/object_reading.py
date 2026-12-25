"""
Following names and attributes to what they hold, and assignments to what they change.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import cache

from basstler.code_catalogue.effects.certainty import (
    Assumption,
    Certainty,
    OpenReason,
)
from basstler.code_catalogue.effects.class_table import (
    ClassEntry,
    DescribedBase,
    UndecidedBase,
)
from basstler.code_catalogue.effects.code_units import (
    CodeUnit,
    DecoratorMeaning,
    PropertyPart,
)
from basstler.code_catalogue.effects.knowledge import (
    CREATED_OBJECT,
    AttributeTopic,
    KeptGeneratorTopic,
    ModuleValueTopic,
    VariableTopic,
)
from basstler.code_catalogue.effects.library import WORLD_CLASSES, LibraryValue
from basstler.code_catalogue.effects.observations import (
    ArgumentUse,
    ObjectChange,
    SourceRead,
    WorldChange,
)
from basstler.code_catalogue.effects.type_reading import NONE_TYPE, TypeReading
from basstler.code_catalogue.effects.unit_state import ELEMENT, UnitState
from basstler.code_catalogue.effects.values import (
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentShape,
    ClassShape,
    EnclosingVariableOrigin,
    EnclosingVariableSource,
    FieldSource,
    FunctionShape,
    InstanceShape,
    LibraryShape,
    ModuleShape,
    ModuleValueOrigin,
    ModuleValueSource,
    ObjectReference,
    Shape,
    Shapes,
    UnknownShape,
    Value,
    WorldOrigin,
    WorldPart,
    WorldSource,
)
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.resolution import BUILTINS
from basstler.code_catalogue.references import DefinitionPlace, UnknownReason
from basstler.code_catalogue.resolution import (
    ModuleResolver,
    NameTarget,
    Resolution,
)
from basstler.code_catalogue.scopes import ImportPath, QualifiedNamePart, ReadingContext

TEXT = Value.of(InstanceShape(DefinitionPlace("builtins.str")))
"""
Some text.
"""

PATH_COPYING = "with_segments"
"""
The method through which a path makes every path derived from it.
"""

ENUMERATION = "enum.Enum"
"""
The class whose subclasses' body values are their only instances.
"""

DEFAULT_DICTIONARY = "collections.defaultdict"
"""
The library's class that runs a function given to it when it lacks a key.
"""

PROPERTY_CLASSES = frozenset(("builtins.property", "functools.cached_property"))
"""
The library's classes whose instances run a function when the attribute is used.
"""

PATH_DEPTH = 8
"""
How many dots the path of something outside the commit has at most, so that code storing
an object's attribute back into the object ends.
"""

FOLLOWED_REASONS = {
    UnknownReason.STANDARD_MODULE_TOO: OpenReason.UNKNOWN_NAME,
    UnknownReason.UNREADABLE_MODULE: OpenReason.OUTSIDE_COMMIT,
}
"""
Why a name is open for the reasons the catalogue has a word of its own for; any other
leaves the name unknown.
"""


@dataclass
class ObjectReading(UnitState, ABC):
    """
    Follows names and attributes.
    """

    # %%% names outside the unit

    def target_value(self, target: Resolution) -> Value:
        """
        :param target: What a name the unit does not bind refers to.
        :return: What it holds.
        """
        if isinstance(target, UnknownReason):
            return Value.unknown(FOLLOWED_REASONS.get(target, OpenReason.UNKNOWN_NAME))
        place = DefinitionPlace(target.qualified_name, target.file)
        if self.knowledge.is_replaced(place, self.unit.key):
            return Value.unknown(
                OpenReason.COMPUTED, frozenset((ModuleValueSource(place),))
            )
        if target.file is None:
            return self.outside_value(
                self.knowledge.library.canonical(target.qualified_name)
            )
        if place in self.knowledge.classes.entries:
            return self.class_value(place)
        units = self.knowledge.units_by_place.get(place, ())
        if units and isinstance(units[0].node, ast.Module):
            return Value.of(ModuleShape(place))
        if units:
            functions = Value(frozenset(FunctionShape(unit.key) for unit in units))
            return self.perhaps_replaced(functions, units)
        return self.module_value(place)

    @staticmethod
    def perhaps_replaced(functions: Value, units: Iterable[CodeUnit]) -> Value:
        """
        :param functions: The functions defined by a name.
        :param units: The same as the commit writes them.
        :return: What the name holds, where something else may be in their place.
        """
        reasons = {unit.replacement for unit in units if unit.replacement is not None}
        return replace(
            functions,
            shapes=functions.shapes | {UnknownShape(reason) for reason in reasons},
            reasons=functions.reasons | reasons,
        )

    @staticmethod
    def class_value(place: DefinitionPlace) -> Value:
        """
        :param place: A class of the commit.
        :return: The class itself.
        """
        return Value.of(
            ClassShape(place),
            references=frozenset((ObjectReference(ModuleValueOrigin(place)),)),
        )

    def module_value(self, place: DefinitionPlace) -> Value:
        """
        :param place: A value a module of the commit binds.
        :return: What it holds.
        """
        known = self.one_of_several(
            self.knowledge.value(ModuleValueTopic(place), self.unit.key)
        )
        own = ObjectReference(ModuleValueOrigin(place))
        if len(known.references) > 1:
            known = replace(
                known, reasons=known.reasons | {OpenReason.SEVERAL_VALUES_STORED}
            )
        shapes = known.shapes or frozenset((UnknownShape(OpenReason.UNKNOWN_NAME),))
        return self.settled(
            Value(
                shapes,
                (known.references - {CREATED_OBJECT}) | {own},
                known.sources | {ModuleValueSource(place)},
                known.assumptions,
                known.reasons,
            )
        )

    @staticmethod
    def one_of_several(value: Value) -> Value:
        """
        :param value: Everything assigned to one name or attribute at different times.
        :return: What it holds at one time, which the source does not decide where it is
            assigned more than one thing besides ``None``.
        """
        if len(value.shapes - {NONE_TYPE}) < 2:
            return value
        return replace(
            value, reasons=value.reasons | {OpenReason.SEVERAL_VALUES_STORED}
        )

    def outside_value(self, path: str) -> Value:
        """
        :param path: The dotted path of something outside the commit.
        :return: What it is.
        """
        described = self.knowledge.library.values.get(path)
        found = (
            self.outside_object(path)
            if described is None
            else self.described_value(described, path)
        )
        assigned = self.knowledge.value(
            ModuleValueTopic(DefinitionPlace(path)), self.unit.key
        )
        if not assigned.is_reached:
            return found
        return self.one_of_several(
            found.joined(replace(assigned, references=frozenset((UNDECIDED_OBJECT,))))
        )

    def described_value(self, described: LibraryValue, path: str) -> Value:
        """
        :param described: A value the library description covers.
        :param path: Its dotted path.
        :return: What it is.
        """
        reference = (
            UNDECIDED_OBJECT
            if described.belongs_to is None
            else ObjectReference(WorldOrigin(described.belongs_to, path))
        )
        return self.settled(
            Value(
                self.knowledge.library.type_shapes(described.returns),
                frozenset((reference,)),
                frozenset(map(WorldSource, described.reads_world)),
                frozenset((Assumption.LIBRARY_IS_DESCRIBED,)),
            )
        )

    def note_source(
        self, value: Value, node: ast.AST, holder: ObjectReference | None = None
    ) -> Value:
        """
        Record the reading of what a value comes from outside the unit.

        :param value: A value just read from a name or attribute.
        :param node: The step reading it.
        :param holder: The object holding the field read.
        :return: The value.
        """
        for source in value.sources:
            if isinstance(source, (ModuleValueSource, WorldSource)):
                self.note(SourceRead(source, holder), node)
        return value

    def name_value(self, node: ast.Name, context: ReadingContext) -> Value:
        """
        :param node: A name read.
        :param context: The place it is.
        :return: What it holds.
        """
        name = node.id
        if name in self.path.variables:
            return self.with_later_values(name, self.path.variables[name])
        if name in self.unit.local_names:
            if isinstance(self.unit.node, ast.Module):
                return self.module_level_value(node, context)
            return Value.unknown(OpenReason.UNKNOWN_NAME)
        around = self.unit.enclosing
        while around is not None:
            unit = self.knowledge.units[around]
            if name in unit.local_names and not self.is_global_in(context, name):
                return self.enclosing_value(unit, name, node)
            around = unit.enclosing
        return self.module_level_value(node, context)

    def with_later_values(self, name: str, value: Value) -> Value:
        """
        :param name: A variable of the unit.
        :param value: What the unit itself was seen to put in it.
        :return: What it holds, with what functions in the unit or module put in it.
        """
        if name not in self.knowledge.names_bound_elsewhere(self.unit):
            return value
        topic = (
            ModuleValueTopic(self.member_place(self.unit.key.place, name))
            if isinstance(self.unit.node, ast.Module)
            else VariableTopic(self.unit.key, name)
        )
        given = self.knowledge.value(topic, self.unit.key)
        return value.joined(replace(given, references=frozenset((UNDECIDED_OBJECT,))))

    @staticmethod
    def is_global_in(context: ReadingContext, name: str) -> bool:
        """
        :param context: A place in a file.
        :param name: A name.
        :return: Whether the body around it declares the name ``global``.
        """
        return bool(context.scopes) and name in context.scopes[0].global_names

    def module_level_value(self, node: ast.Name, context: ReadingContext) -> Value:
        """
        :param node: A name no function around binds.
        :param context: The place it is.
        :return: What its module, or Python, binds it to.
        """
        resolver = self.unit.reader.resolver
        named = resolver.referred_to((node.id,), context.scopes)
        if (
            named is UnknownReason.SEVERAL_BINDINGS
            and node.id in resolver.module.top_level.bindings
        ):
            place = DefinitionPlace(
                f"{resolver.module.name}{QualifiedNamePart.SEPARATOR}{node.id}",
                resolver.module.file,
            )
            if not self.knowledge.is_replaced(place, self.unit.key):
                value = self.module_value(place)
                return self.note_source(value, node)
        return self.note_source(self.target_value(named), node)

    def enclosing_value(self, unit: CodeUnit, name: str, node: ast.Name) -> Value:
        """
        :param unit: A function around the unit.
        :param name: One of its variables.
        :param node: The step reading it.
        :return: What it holds.
        """
        known = self.one_of_several(
            self.knowledge.value(VariableTopic(unit.key, name), self.unit.key)
        )
        source = EnclosingVariableSource(unit.key, name)
        self.note(SourceRead(source), node)
        return self.settled(
            Value(
                known.shapes or frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),)),
                frozenset((ObjectReference(EnclosingVariableOrigin(unit.key, name)),)),
                frozenset((source,)),
                known.assumptions,
                known.reasons,
            )
        )

    # %%% reading attributes

    def attribute(self, value: Value, name: str, node: ast.AST) -> Value:
        """
        :param value: An object.
        :param name: The name of an attribute read from it.
        :param node: The step reading it.
        :return: What it holds.
        """
        value = self.having_attribute(value, name)
        self.assume(*value.assumptions)
        found = [
            self.attribute_of(shape, value, name, node)
            or self.unknown_attribute(shape, value, name, node)
            for shape in self.each_way(value.ordered_shapes)
        ]
        if not found:
            return NOTHING
        joined = found[0].joined(*found[1:])
        return self.settled(
            replace(
                joined,
                assumptions=joined.assumptions | value.assumptions,
                reasons=joined.reasons | value.reasons,
            ).decided_by(value.sources)
        )

    def having_attribute(self, value: Value, name: str) -> Value:
        """
        :param value: An object an attribute is read from.
        :param name: The attribute's name.
        :return: It as only what has the attribute, the same when nothing it may be
            surely has.
        """
        possible = frozenset(self.exact_shapes(value))
        having = frozenset(shape for shape in possible if not self.lacks(shape, name))
        if having == possible or not having:
            return replace(value, shapes=possible or value.shapes)
        return replace(
            value,
            shapes=having,
            assumptions=value.assumptions
            | {Assumption.NO_FAULTS, Assumption.SUBCLASSES_ARE_KNOWN},
        )

    def lacks(self, shape: Shape, name: str) -> bool:
        """
        :param shape: One thing an object may be.
        :param name: The name of an attribute.
        :return: Whether it is of a built-in class without it, and no class of the
            commit that is one has it.
        """
        if not isinstance(shape, InstanceShape):
            return False
        classes = self.knowledge.classes
        return self.knowledge.library.lacks_attribute(
            shape.class_place.qualified_name, name
        ) and (
            shape.is_exact
            or not classes.may_be_overridden(shape.class_place, name)
            and not any(
                name in entry.receiver_names or name in entry.body_names
                for entry in classes.subclasses.get(shape.class_place, ())
            )
        )

    def unknown_attribute(
        self, shape: Shape, value: Value, name: str, node: ast.AST
    ) -> Value:
        """
        :param shape: Something of unknown class.
        :param value: The value it is one of.
        :param name: The name of an attribute read from it.
        :param node: The step reading it.
        :return: What it holds.
        """
        self.assume(Assumption.OPERATIONS_ARE_PLAIN)
        if isinstance(shape, ArgumentShape):
            self.defer(shape, value, ArgumentUse.ATTRIBUTE, node, (name,))
        kept = self.knowledge.value(KeptGeneratorTopic(name), self.unit.key)
        return self.field_value(
            DefinitionPlace(name),
            Value.unknown(OpenReason.UNKNOWN_CLASS).joined(
                replace(kept, reasons=frozenset((OpenReason.UNKNOWN_CLASS,)))
            ),
            value,
            name,
            node,
            Certainty.resting_on((), (OpenReason.UNKNOWN_CLASS,)),
        )

    def field_value(
        self,
        place: DefinitionPlace,
        known: Value,
        holder: Value,
        name: str,
        node: ast.AST,
        certainty: Certainty | None = None,
        places_held: frozenset[ObjectReference] = frozenset(),
    ) -> Value:
        """
        :param place: The field's place.
        :param known: What it is known to hold.
        :param holder: The object holding it.
        :param name: Its name.
        :param node: The step reading it.
        :param certainty: How certain the field read is, that of the holder without.
        :param places_held: The objects that may hold what is read, the holder without.
        :return: What it holds there.
        """
        held = [
            self.held_in(reference, name)
            for reference in places_held or holder.references or (UNDECIDED_OBJECT,)
        ]
        within = held[0].joined(*held[1:])
        source = FieldSource(place)
        for reference in holder.references or (UNDECIDED_OBJECT,):
            self.note(
                SourceRead(source, reference), node, certainty or holder.certainty
            )
        return Value(
            known.shapes,
            within.references,
            within.sources | {source},
            known.assumptions,
            known.reasons | within.reasons,
        )

    def attribute_of(
        self, shape: Shape, value: Value, name: str, node: ast.AST
    ) -> Value | None:
        """
        :param shape: One thing an object may be.
        :param value: The object.
        :param name: The name of an attribute.
        :param node: The step reading it.
        :return: What the attribute holds, ``None`` when the source does not decide it.
        """
        if isinstance(shape, ModuleShape):
            return self.module_member(shape, name, node)
        if isinstance(shape, LibraryShape):
            if shape.path in self.knowledge.library.functions and (
                shape.path not in self.knowledge.library.classes
            ):
                return Value.unknown(OpenReason.UNKNOWN_CLASS)
            if shape.receiver is not None or shape.path.count(".") >= PATH_DEPTH:
                return Value.unknown(OpenReason.OUTSIDE_COMMIT)
            return self.note_source(
                self.outside_value(
                    self.knowledge.library.canonical(f"{shape.path}.{name}")
                ),
                node,
            )
        if isinstance(shape, FunctionShape):
            return Value.unknown(OpenReason.UNKNOWN_CLASS)
        if isinstance(shape, ClassShape):
            found = self.member(shape, value, name, node)
            made = self.as_instance_of_metaclass(shape, value)
            if found is not None or not made.shapes:
                return found
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
            return self.attribute(made, name, node)
        if isinstance(shape, InstanceShape):
            if self.knowledge.classes.is_structural(shape.class_place):
                return None
            return self.member(shape, value, name, node)
        return None

    @abstractmethod
    def evaluated_elsewhere(
        self, expression: ast.expr, reader: DefinitionReader, context: ReadingContext
    ) -> Value:
        """
        :param expression: An expression outside the unit.
        :param reader: What reads the names of its file.
        :param context: The place it is.
        :return: What it holds, read without recording anything.
        """

    def as_instance_of_metaclass(self, shape: ClassShape, value: Value) -> Value:
        """
        :param shape: A class used as an object.
        :param value: The value that is it.
        :return: The same as an object of the metaclasses the commit gives it, without a
            shape when there is none.
        """
        classes = self.knowledge.classes
        others = () if shape.is_exact else classes.subclasses.get(shape.class_place, ())
        headers = {
            base.place: base
            for place in (shape.class_place, *(entry.place for entry in others))
            for base in classes.lookup_order(place)
            if isinstance(base, ClassEntry) and base.metaclass is not None
        }
        metaclasses = [
            self.evaluated_elsewhere(
                base.metaclass, base.code.reader, base.code.generic
            )
            for _, base in sorted(headers.items(), key=lambda one: str(one[0]))
        ]
        return replace(
            value,
            shapes=frozenset(
                InstanceShape(metaclass.class_place)
                for one in metaclasses
                for metaclass in one.shapes
                if isinstance(metaclass, ClassShape)
            ),
        )

    def module_member(self, shape: ModuleShape, name: str, node: ast.AST) -> Value:
        """
        :param shape: A module of the commit.
        :param name: A name read from it.
        :param node: The step reading it.
        :return: What it holds.
        """
        imports = self.unit.reader.imports
        module = self.knowledge.units_by_place[shape.place][0].reader.module.scopes
        found = ModuleResolver(module, imports).member((name,))
        if isinstance(found, UnknownReason):
            given = self.asked_of_module(shape.place, name, node)
            if given is not None:
                return given
        return self.note_source(self.target_value(found), node)

    def asked_of_module(
        self, module: DefinitionPlace, name: str, node: ast.AST
    ) -> Value | None:
        """
        Follow the function of a module that answers the reading of a missing name.

        :param module: The module.
        :param name: The name, which a package also has once its module is loaded.
        :param node: The step reading the name.
        :return: What the name holds, ``None`` when the module has no such function.
        """
        place = self.member_place(module, "__getattr__")
        units = self.knowledge.units_by_place.get(place, ())
        if not units:
            return None
        written = Value.of(InstanceShape(DefinitionPlace("builtins.str")))
        inner = self.module_within(module, name)
        with self.skipped_if(inner is not None):
            given = [
                self.call_function(unit, None, (written,), node)
                for unit in self.each_way(units)
            ]
        loaded = [] if inner is None else [Value.of(ModuleShape(inner))]
        return given[0].joined(*given[1:], *loaded)

    def module_within(
        self, package: DefinitionPlace, name: str
    ) -> DefinitionPlace | None:
        """
        :param package: A module of the commit.
        :param name: The name of a module it may hold.
        :return: The place of that module, ``None`` when the commit has none.
        """
        parts = self.member_place(package, name).qualified_name.split(
            QualifiedNamePart.SEPARATOR
        )
        found = self.unit.reader.imports.imported(
            ImportPath(tuple(parts), module_length=len(parts)),
            self.unit.reader.module.file,
        )
        if isinstance(found, UnknownReason) or found.file is None:
            return None
        return DefinitionPlace(found.qualified_name, found.file)

    def member(
        self, shape: InstanceShape | ClassShape, value: Value, name: str, node: ast.AST
    ) -> Value | None:
        """
        :param shape: A class, or an instance of one.
        :param value: The object it is what the source shows of.
        :param name: The name of an attribute.
        :param node: The step reading it.
        :return: What the attribute holds, ``None`` when the source does not decide it.
        """
        classes = self.knowledge.classes
        private = QualifiedNamePart.is_private(name)
        if private and self.unit.class_place is None:
            return None
        hooked = self.hooked_attribute("__getattribute__", shape, value, node)
        if hooked is not None:
            return hooked
        if shape.is_exact:
            return self.own_member(shape, value, name, node)
        found: Value | None = None
        known: list[Value] = []
        for entry in self.each_way(
            (None, *self.knowledge.subclass_choice.overriding(shape, name))
        ):
            if entry is None:
                found = self.own_member(shape, value, name, node)
                continue
            overriding = self.member_of_entry(entry, shape, value, name, node)
            known += [] if overriding is None else [overriding]
        if found is None:
            return None
        if classes.may_be_overridden(shape.class_place, name):
            known.append(Value.unknown(OpenReason.UNKNOWN_BASE))
        assumptions = {Assumption.SUBCLASSES_ARE_KNOWN}
        if known and self.lacks(replace(shape, is_exact=True), name):
            assumptions.add(Assumption.NO_FAULTS)
        else:
            known.append(found)
        joined = known[0].joined(*known[1:])
        return replace(joined, assumptions=joined.assumptions | assumptions)

    def own_member(
        self,
        shape: InstanceShape | ClassShape,
        value: Value,
        name: str,
        node: ast.AST,
    ) -> Value | None:
        """
        As :meth:`member`, for an object of the class itself and of no subclass.
        """
        classes = self.knowledge.classes
        found: Value | None = None
        for base in classes.lookup_order(shape.class_place):
            if isinstance(base, UndecidedBase):
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                if base.path is None:
                    return found
                found = self.outside_object(f"{base.path}.{name}", value)
                break
            if isinstance(base, DescribedBase) and (
                f"{base.path}.{name}" in self.knowledge.library.values
            ):
                self.call_own_methods(
                    f"{base.path}.{name}", self.instance(shape, value), node
                )
            found = (
                self.member_of_described(base, value, name, node)
                if isinstance(base, DescribedBase)
                else self.member_of_entry(base, shape, value, name, node)
            )
            if found is not None:
                break
        if found is None:
            known = classes.lookup_order(shape.class_place)
            described = next(
                (base for base in known if isinstance(base, DescribedBase)), None
            )
            has_code = any(isinstance(base, ClassEntry) for base in known)
            if has_code or described is None:
                return self.hooked_attribute("__getattr__", shape, value, node)
            found = self.outside_object(f"{described.path}.{name}", value)
        return found

    def hooked_attribute(
        self,
        hook: str,
        shape: InstanceShape | ClassShape,
        value: Value,
        node: ast.AST,
    ) -> Value | None:
        """
        Follow the method of a class that answers the reading of any attribute.

        :param hook: The method's name.
        :param shape: A class, or an instance of one.
        :param value: The object.
        :param node: The step reading the attribute.
        :return: What the method gives, ``None`` when the object has none.
        """
        if not isinstance(shape, InstanceShape):
            return None
        with self.skipped_if(hook == "__getattr__"):
            return self.given_by_own_method(
                hook, self.instance(shape, value), TEXT, node
            )

    def given_by_own_method(
        self, name: str, receiver: Value, argument: Value, node: ast.AST
    ) -> Value | None:
        """
        Follow a method that Python or the library calls on an object by its name.

        :param name: The method's name.
        :param receiver: The object, an instance of one class.
        :param argument: What the method is passed.
        :param node: The step leading to the call.
        :return: What the method gives, ``None`` when no class of the commit defines it.
        """
        shape = next(iter(receiver.shapes))
        for base in self.knowledge.classes.lookup_order(shape.class_place):
            units = base.functions.get(name, ()) if isinstance(base, ClassEntry) else ()
            if units:
                given = [
                    self.call_function(unit, receiver, (argument,), node)
                    for unit in self.each_way(units)
                ]
                return given[0].joined(*given[1:])
        return None

    def copy_by_library(self, path: str, receiver: Value, node: ast.AST) -> Value:
        """
        :param path: A method or attribute of the library giving a copy of its object.
        :param receiver: The object.
        :param node: The step using it.
        :return: The copy, which need not be of the object's own class.
        """
        owner, _, name = path.rpartition(".")
        copies = [NOTHING]
        for shape in receiver.ordered_shapes:
            copy = replace(self.instance(shape, receiver), references=frozenset())
            is_of_commit = (
                isinstance(shape, InstanceShape)
                and shape.class_place in self.knowledge.classes.entries
            )
            if is_of_commit and owner.startswith(f"{BUILTINS}."):
                copy = replace(
                    copy, shapes=frozenset((InstanceShape(DefinitionPlace(owner)),))
                )
            elif is_of_commit and name != PATH_COPYING:
                with self.perhaps():
                    made = self.given_by_own_method(
                        PATH_COPYING,
                        self.instance(shape, receiver),
                        TEXT.joined(receiver),
                        node,
                    )
                copy = copy if made is None else made
            copies.append(copy)
        return copies[0].joined(*copies[1:])

    def ask_descriptor(
        self,
        held: Value,
        method: str,
        arguments: tuple[Value, ...],
        node: ast.AST,
    ) -> Value | None:
        """
        Follow the use of an attribute through a descriptor of the commit.

        :param held: What a class body assigns the attribute.
        :param method: The descriptor's method for that use.
        :param arguments: What Python passes it, first the object of the attribute.
        :param node: The step using the attribute.
        :return: What the descriptors give, ``None`` when none has the method.
        """
        found: list[Value] = []
        for shape in self.each_way(held.ordered_shapes):
            if not isinstance(shape, InstanceShape) or self.is_open(shape):
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                continue
            if shape.class_place.qualified_name in PROPERTY_CLASSES:
                self.leave_open(
                    OpenReason.UNDESCRIBED_USE, node, shape.class_place.qualified_name
                )
                found.append(Value.unknown(OpenReason.UNDESCRIBED_USE))
                continue
            for base in self.knowledge.classes.lookup_order(shape.class_place):
                units = (
                    base.functions.get(method, ())
                    if isinstance(base, ClassEntry)
                    else ()
                )
                may_be_hidden = method == "__get__" and not self.sets_attributes(shape)
                descriptor = replace(
                    self.instance(shape, held),
                    references=frozenset((UNDECIDED_OBJECT,)),
                    reasons=frozenset(),
                ).resting_on(self.decided_by_class(arguments[0]))
                with self.skipped_if(may_be_hidden):
                    found += [
                        self.call_function(unit, descriptor, arguments, node)
                        for unit in self.each_way(units)
                    ]
                if units:
                    break
        return found[0].joined(*found[1:]) if found else None

    def sets_attributes(self, descriptor: InstanceShape) -> bool:
        """
        :param descriptor: A descriptor of the commit.
        :return: Whether Python asks it even where the object holds a value of its own
            by the attribute's name.
        """
        return any(
            isinstance(base, ClassEntry)
            and ("__set__" in base.functions or "__delete__" in base.functions)
            for base in self.knowledge.classes.lookup_order(descriptor.class_place)
        )

    def member_of_described(
        self, base: DescribedBase, value: Value, name: str, node: ast.AST
    ) -> Value | None:
        """
        :param base: A class the library description covers.
        :param value: An instance of it.
        :param name: The name of an attribute.
        :param node: The step reading it.
        :return: What the attribute holds, ``None`` when that class does not have it.
        """
        path = f"{base.path}.{name}"
        library = self.knowledge.library
        if path in library.functions or library.defines(base.path, name):
            return Value.of(LibraryShape(path, receiver=value))
        if path not in library.values:
            return None
        described = library.values[path]
        if described.returns_receiver_copy:
            return value.joined(self.copy_by_library(path, value, node))
        return self.described_value(described, path)

    def member_of_entry(
        self,
        entry: ClassEntry,
        shape: InstanceShape | ClassShape,
        value: Value,
        name: str,
        node: ast.AST,
    ) -> Value | None:
        """
        :param entry: A class of the commit an object inherits from.
        :param shape: What the object is.
        :param value: The object.
        :param name: The name of an attribute.
        :param node: The step reading it.
        :return: What the attribute holds, ``None`` when that class does not bind it.
        """
        place = self.member_place(entry.place, name)
        is_instance = isinstance(shape, InstanceShape)
        asked = (value, Value.unknown(OpenReason.UNKNOWN_CLASS))
        units = entry.functions.get(name, ())
        is_bound = (
            bool(units)
            or name in entry.body_names
            or name in entry.fields
            or name in entry.receiver_names
        )
        if not is_bound:
            return None
        if self.knowledge.is_replaced(place, self.unit.key):
            return Value.unknown(OpenReason.COMPUTED)
        if units and name in entry.receiver_names:
            return Value.unknown(OpenReason.UNKNOWN_CLASS)
        if units:
            found = self.function_member(entry, shape, value, units, node)
            hidden_by = self.knowledge.value(
                AttributeTopic(name, entry.place), self.unit.key
            )
            if not hidden_by.shapes or units[0].is_property:
                return found
            return found.joined(hidden_by)
        if name in entry.undecided_names and name not in entry.receiver_names:
            self.leave_open(OpenReason.COMPUTED, node, name)
            return Value.unknown(OpenReason.COMPUTED)
        nested = self.knowledge.classes.entries.get(place)
        if nested is not None:
            return self.class_value(place)
        if name in entry.fields and name in entry.body_names:
            described = self.ask_descriptor(
                self.knowledge.value(AttributeTopic(name, entry.place), self.unit.key),
                "__get__",
                asked,
                node,
            )
            if described is not None:
                return described
        if name in entry.fields:
            field = entry.fields[name]
            written = TypeReading(
                entry.code.reader,
                field.context,
                self.knowledge.classes,
                shape.class_place,
            ).shapes(field.annotation)
            assigned = self.knowledge.value(
                AttributeTopic(name, entry.place), self.unit.key
            )
            return self.field_value(
                place,
                Value(
                    written | self.told_besides(written, assigned.shapes),
                    assumptions=frozenset((Assumption.ANNOTATIONS_HOLD,)),
                ),
                value,
                name,
                node,
                places_held=self.places_held(entry, value, name, assigned),
            )
        if not is_instance and self.is_enumeration(entry.place):
            return Value.of(InstanceShape(entry.place))
        assigned = self.one_of_several(
            self.knowledge.value(
                AttributeTopic(name, entry.place), self.unit.key
            ).joined(self.knowledge.value(AttributeTopic(name), self.unit.key))
        )
        if name in entry.body_names:
            described = self.ask_descriptor(assigned, "__get__", asked, node)
            if described is not None:
                return described
        if name in entry.body_names and name not in entry.receiver_names:
            assigned = self.bound_to(assigned, shape, value)
        return self.field_value(
            place,
            Value(
                assigned.shapes or frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),)),
                assumptions=assigned.assumptions | {Assumption.ASSIGNMENTS_ARE_KNOWN},
                reasons=assigned.reasons,
            ),
            value,
            name,
            node,
            places_held=self.places_held(entry, value, name, assigned),
        )

    def places_held(
        self, entry: ClassEntry, value: Value, name: str, assigned: Value
    ) -> frozenset[ObjectReference]:
        """
        :param entry: The class that binds an attribute.
        :param value: The object the attribute is read from.
        :param name: The attribute's name.
        :param assigned: Everything it is assigned.
        :return: The objects that may hold what is read: the object, the class or both.
        """
        own = value.references or frozenset((UNDECIDED_OBJECT,))
        is_changeable = any(
            not self.is_immutable(shape)
            and not (
                isinstance(shape, InstanceShape)
                and self.is_enumeration(shape.class_place)
            )
            for shape in assigned.shapes
        )
        if name not in entry.shared_names or not is_changeable:
            return own
        shared = self.class_value(entry.place).references
        if name in entry.receiver_names or name in entry.fields:
            return own | shared
        return shared.union(
            one for one in own if name in self.contents.get(one.origin, {})
        )

    def bound_to(
        self, assigned: Value, shape: InstanceShape | ClassShape, value: Value
    ) -> Value:
        """
        :param assigned: What a class body assigns an attribute.
        :param shape: What the object the attribute is read from is.
        :param value: That object.
        :return: The same, every function in it being a method of the object.
        """
        if not isinstance(shape, InstanceShape):
            return assigned
        return replace(
            assigned,
            shapes=frozenset(
                replace(one, receiver=self.instance(shape, value))
                if self.takes_receiver(one)
                else one
                for one in assigned.shapes
            ),
        )

    def takes_receiver(self, shape: Shape) -> bool:
        """
        :param shape: Something a class body assigns.
        :return: Whether it is a function that reading it from an instance binds.
        """
        if isinstance(shape, FunctionShape):
            unit = self.knowledge.units[shape.unit]
            is_static = DecoratorMeaning.STATIC_METHOD in unit.decorated_as
            return shape.receiver is None and not is_static
        owner = shape.path.rpartition(".")[0] if isinstance(shape, LibraryShape) else ""
        return owner in self.knowledge.library.classes and shape.receiver is None

    def told_besides(self, written: Shapes, assigned: Shapes) -> Shapes:
        """
        :param written: What a value is by its annotation.
        :param assigned: What the source shows to be assigned.
        :return: The assigned classes whose code the annotation does not lead to.
        """
        generators = UnitState.generators_in(Value(assigned)).shapes
        classes = self.knowledge.classes
        places = {
            shape.class_place for shape in written if isinstance(shape, InstanceShape)
        }
        if len(places) < len(written):
            return frozenset()
        return generators | frozenset(
            shape
            for shape in assigned
            if isinstance(shape, InstanceShape)
            and classes.is_known(shape.class_place)
            and shape != NONE_TYPE
            and shape.class_place not in places
            and (
                shape.class_place.qualified_name == DEFAULT_DICTIONARY
                or shape.class_place.qualified_name in WORLD_CLASSES
                or (
                    shape.class_place.file is not None
                    and not any(
                        classes.is_subclass(shape.class_place, place)
                        for place in places
                    )
                )
            )
        )

    def is_enumeration(self, place: DefinitionPlace) -> bool:
        """
        :param place: A class.
        :return: Whether its body's values are its only instances.
        """
        return (
            self.knowledge.classes.is_subclass(place, DefinitionPlace(ENUMERATION))
            is True
        )

    def function_member(
        self,
        entry: ClassEntry,
        shape: InstanceShape | ClassShape,
        value: Value,
        units: tuple[CodeUnit, ...],
        node: ast.AST,
    ) -> Value:
        """
        :param entry: A class.
        :param shape: What the object the function is read from is.
        :param value: That object.
        :param units: The functions the class defines by one name.
        :param node: The step reading it.
        :return: The function bound to the object, or what a property gives.
        """
        found: list[Value] = []
        is_instance = isinstance(shape, InstanceShape)
        for unit in self.each_way(units):
            is_abstract = DecoratorMeaning.ABSTRACT in unit.decorated_as
            if is_abstract and not shape.is_exact:
                overriding = self.knowledge.subclass_choice.overriding(
                    shape, unit.node.name
                )
                if not overriding:
                    found.append(Value.unknown(OpenReason.UNKNOWN_CLASS))
                continue
            receiver = Value.of(
                shape if is_instance else ClassShape(shape.class_place, shape.is_exact),
                references=value.references,
                sources=value.sources,
            )
            if unit.is_property and is_instance:
                found.append(
                    self.call_function(unit, receiver.resting_on(value), None, node)
                )
                continue
            if unit.is_class_method:
                receiver = Value.of(
                    ClassShape(shape.class_place, shape.is_exact),
                    references=frozenset(
                        (ObjectReference(ModuleValueOrigin(shape.class_place)),)
                    ),
                    sources=value.sources,
                )
            is_bound = unit.is_class_method or (unit.is_method and is_instance)
            function = Value.of(
                FunctionShape(unit.key, receiver=receiver if is_bound else None)
            )
            if unit.replacement is not None:
                self.read_replaced(unit, value, node)
            found.append(self.perhaps_replaced(function, (unit,)))
        return found[0].joined(*found[1:]) if found else NOTHING

    def read_replaced(self, unit: CodeUnit, value: Value, node: ast.AST) -> None:
        """
        Follow the reading of an attribute a decorator gave a class, which runs code when
        the decorator made a descriptor.

        :param unit: The function decorated.
        :param value: The object the attribute is read from.
        :param node: The step reading it.
        """
        asked = (value, Value.unknown(OpenReason.UNKNOWN_CLASS))
        for decorator in unit.node.decorator_list:
            named = unit.reader.meaning(decorator, unit.signature_context)
            if isinstance(named, NameTarget):
                place = DefinitionPlace(named.qualified_name, named.file)
                made = Value.of(
                    InstanceShape(place), references=frozenset((UNDECIDED_OBJECT,))
                )
                self.ask_descriptor(made, "__get__", asked, node)
        if unit.replacement is not None:
            self.leave_open(unit.replacement, node, unit.node.name)

    # %%% changing objects

    def note_change(
        self,
        value: Value,
        node: ast.AST,
        field: DefinitionPlace | None = None,
        certainty: Certainty | None = None,
    ) -> None:
        """
        Record that an object is changed.

        :param value: The object.
        :param node: The step changing it.
        :param field: The field changed, ``None`` for its own content.
        :param certainty: How certain it is, that of the object without.
        """
        is_changeable = not all(map(self.is_immutable, value.shapes))
        origins = value.references or ((UNDECIDED_OBJECT,) if is_changeable else ())
        for reference in origins:
            self.note(
                ObjectChange(reference, field), node, certainty or value.certainty
            )
        self.put_deciding(value)

    def assign_attribute(
        self,
        holder: Value,
        name: str,
        value: Value,
        node: ast.AST,
        runs_hooks: bool = True,
    ) -> None:
        """
        Follow the assignment of an attribute.

        :param holder: The object.
        :param name: The attribute's name.
        :param value: What it is assigned, nothing when it is deleted.
        :param node: The step assigning it.
        :param runs_hooks: Whether the object's ``__setattr__`` is asked.
        """
        self.assume(*holder.assumptions)
        if name == "__class__":
            self.leave_open(OpenReason.COMPUTED, node)
        part = PropertyPart.SETTER if value.is_reached else PropertyPart.DELETER
        place = DefinitionPlace(name)
        for shape in self.each_way(holder.ordered_shapes):
            place = DefinitionPlace(name)
            if isinstance(shape, ModuleShape):
                self.knowledge.replace_name(self.member_place(shape.place, name))
                self.note_change(
                    Value(
                        references=frozenset(
                            (ObjectReference(ModuleValueOrigin(shape.place)),)
                        )
                    ),
                    node,
                    self.member_place(shape.place, name),
                )
                continue
            if isinstance(shape, (InstanceShape, ClassShape)):
                handled, place = self.assign_member(
                    shape, holder, name, value, node, part, runs_hooks
                )
                if handled:
                    continue
            elif isinstance(shape, LibraryShape) and shape.receiver is None:
                path = self.knowledge.library.canonical(f"{shape.path}.{name}")
                place = DefinitionPlace(path)
                self.knowledge.add(ModuleValueTopic(place), value)
                described = self.knowledge.library.values.get(path)
                if described is not None and described.belongs_to is not None:
                    for part in {described.belongs_to, WorldPart.INTERPRETER}:
                        self.note(WorldChange(part), node)
                module = ObjectReference(ModuleValueOrigin(DefinitionPlace(shape.path)))
                self.note_change(Value(references=frozenset((module,))), node, place)
                continue
            elif isinstance(shape, FunctionShape):
                self.knowledge.add(AttributeTopic(name), value)
                self.change_function(shape, node, place)
                continue
            else:
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                self.knowledge.add(AttributeTopic(name), value)
            self.note_change(holder, node, place)
        self.put(holder.references, name, value)

    def change_function(
        self, shape: FunctionShape, node: ast.AST, field: DefinitionPlace
    ) -> None:
        """
        Record that an attribute of a function is changed, unless this unit made it.

        :param shape: The function.
        :param node: The step changing it.
        :param field: The attribute.
        """
        enclosing = self.knowledge.units[shape.unit].enclosing
        if enclosing == self.unit.key:
            return
        reference = (
            ObjectReference(ModuleValueOrigin(shape.unit.place))
            if enclosing is None
            else UNDECIDED_OBJECT
        )
        self.note_change(Value(references=frozenset((reference,))), node, field)

    @staticmethod
    @cache
    def member_place(place: DefinitionPlace, name: str) -> DefinitionPlace:
        """
        :param place: A module or class.
        :param name: The name of a member.
        :return: The member's place.
        """
        return DefinitionPlace(
            f"{place.qualified_name}{QualifiedNamePart.SEPARATOR}{name}", place.file
        )

    def assign_member(
        self,
        shape: InstanceShape | ClassShape,
        holder: Value,
        name: str,
        value: Value,
        node: ast.AST,
        part: PropertyPart,
        runs_hooks: bool,
    ) -> tuple[bool, DefinitionPlace]:
        """
        Follow the assignment of an attribute of an instance or a class.

        :param shape: What the object is.
        :param holder: The object.
        :param name: The attribute's name.
        :param value: What it is assigned.
        :param node: The step assigning it.
        :param part: Which function of a property the step runs.
        :param runs_hooks: As :meth:`assign_attribute`.
        :return: Whether a property's function does the rest, and the field's place.
        """
        place = self.member_place(shape.class_place, name)
        is_found = False
        for base in self.knowledge.classes.lookup_order(shape.class_place):
            if isinstance(base, UndecidedBase):
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                continue
            if isinstance(base, DescribedBase):
                continue
            hook = "__setattr__" if part is PropertyPart.SETTER else "__delattr__"
            hooks = (
                base.functions.get(hook, ())
                if runs_hooks and isinstance(shape, InstanceShape)
                else ()
            )
            for unit in self.each_way(hooks):
                written = Value.of(InstanceShape(DefinitionPlace("builtins.str")))
                given = (written, value) if value.is_reached else (written,)
                self.call_function(unit, self.instance(shape, holder), given, node)
            if hooks:
                self.knowledge.add(AttributeTopic(name), value)
                return True, place
            setter = base.property_function(name, part)
            if setter is not None and isinstance(shape, InstanceShape):
                self.call_function(setter, self.instance(shape, holder), (value,), node)
                return True, place
            binds = (
                name in base.receiver_names
                or name in base.body_names
                or name in base.fields
                or name in base.functions
            )
            if not binds:
                continue
            if name in base.body_names and isinstance(shape, InstanceShape):
                held = self.knowledge.value(
                    AttributeTopic(name, base.place), self.unit.key
                )
                method = "__set__" if part is PropertyPart.SETTER else "__delete__"
                owner = self.instance(shape, holder)
                given = (owner, value) if value.is_reached else (owner,)
                if self.ask_descriptor(held, method, given, node) is not None:
                    return True, place
            if not is_found:
                place = self.member_place(base.place, name)
                is_found = True
            if isinstance(shape, ClassShape):
                self.knowledge.replace_name(self.member_place(base.place, name))
            self.knowledge.add(AttributeTopic(name, base.place), value)
            self.keep_in_field(name, base.place, value, node)
        if not is_found:
            self.knowledge.add(AttributeTopic(name), value)
        return False, place

    @staticmethod
    def instance(shape: Shape, value: Value) -> Value:
        """
        :param shape: One thing an object may be.
        :param value: The object.
        :return: The object as that alone.
        """
        return replace(value, shapes=frozenset((shape,)))

    @staticmethod
    def decided_by_class(value: Value) -> Value:
        """
        :param value: An object whose class decides what a step runs.
        :return: The same, resting on what must hold for the class to be the one told.
        """
        is_exact = all(
            shape.is_exact
            for shape in value.shapes
            if isinstance(shape, InstanceShape | ClassShape)
        )
        return (
            value
            if is_exact
            else replace(
                value,
                assumptions=value.assumptions | {Assumption.SUBCLASSES_ARE_KNOWN},
            )
        )

    def element(self, value: Value) -> Value:
        """
        :param value: A collection.
        :return: What one of its elements is.
        """
        shapes: set[Shape] = set()
        for shape in value.ordered_shapes:
            given = self.element_shapes(shape)
            shapes |= (
                {UnknownShape(OpenReason.UNKNOWN_CLASS)} if given is None else given
            )
        return self.held_value(value, ELEMENT, frozenset(shapes))

    def held_value(
        self, value: Value, attribute: str, shapes: frozenset[Shape]
    ) -> Value:
        """
        :param value: A collection.
        :param attribute: The name its content is kept under.
        :param shapes: What its class says of the content.
        :return: What one item of it is.
        """
        held = [
            self.held_in(reference, attribute)
            for reference in value.references or (UNDECIDED_OBJECT,)
        ]
        within = held[0].joined(*held[1:])
        known = shapes | within.shapes
        return self.settled(
            Value(
                known or frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),)),
                within.references,
                within.sources | value.sources,
                value.assumptions | within.assumptions,
                within.reasons,
            )
        )

    @abstractmethod
    def call_own_methods(self, path: str, receiver: Value, node: ast.AST) -> None:
        """
        Follow a member of a library class running methods a subclass defines anew.

        :param path: The dotted path of the member.
        :param receiver: The object it is used on.
        :param node: The step using it.
        """

    @abstractmethod
    def call_function(
        self,
        unit: CodeUnit,
        receiver: Value | None,
        arguments: tuple[Value, ...] | None,
        node: ast.AST,
    ) -> Value:
        """
        :param unit: A function of the commit.
        :param receiver: What it is bound to as a method.
        :param arguments: What it is passed besides, ``None`` for nothing.
        :param node: The step calling it.
        :return: What the call gives.
        """

    def exact_shapes(self, value: Value) -> Iterator[Shape]:
        """
        :param value: A value.
        :return: Each thing it may be but ``None``.
        """
        for shape in value.ordered_shapes:
            if not (
                isinstance(shape, InstanceShape)
                and shape.class_place.qualified_name == "builtins.NoneType"
            ):
                yield shape
