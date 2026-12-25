"""
Following expressions: what each gives, and what evaluating it does.
"""

from __future__ import annotations

import ast
from abc import ABC
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from functools import singledispatchmethod
from types import MappingProxyType

from basstler.code_catalogue.effects.call_reading import (
    LENGTH_METHODS,
    SUBCLASS_HOOK,
    UNKNOWN_ARGUMENTS,
    CallArguments,
    CallReading,
)
from basstler.code_catalogue.effects.certainty import Assumption, OpenReason
from basstler.code_catalogue.effects.class_table import (
    ClassEntry,
    DescribedBase,
    LinearBase,
    UndecidedBase,
)
from basstler.code_catalogue.effects.code_units import (
    CodeUnit,
    DecoratorMeaning,
    ProgramCheck,
)
from basstler.code_catalogue.effects.knowledge import (
    AttributeTopic,
    ModuleValueTopic,
    VariableTopic,
)
from basstler.code_catalogue.effects.observations import (
    Aspect,
    ArgumentUse,
    VariableChange,
)
from basstler.code_catalogue.effects.type_reading import NONE_TYPE, TEXT, TypeReading
from basstler.code_catalogue.effects.text_templates import (
    CONVERSIONS,
    FORMATTED,
    PERCENT_CONVERSIONS,
    REPRESENTED,
    WRITTEN,
    TemplateField,
)
from basstler.code_catalogue.effects.unit_state import ELEMENT, Path
from basstler.code_catalogue.effects.values import (
    NOTHING,
    UNDECIDED_OBJECT,
    ArgumentShape,
    ClassShape,
    CreatedOrigin,
    EnclosingVariableOrigin,
    FunctionShape,
    InstanceShape,
    LibraryShape,
    ModuleValueOrigin,
    ObjectReference,
    Shape,
    Shapes,
    UnitKey,
    SuspendedShape,
    UnknownShape,
    Value,
    ValueSource,
)
from basstler.code_catalogue.reader import DefinitionReader
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.effects.library import OBJECT
from basstler.code_catalogue.resolution import BUILTINS, NameTarget
from basstler.code_catalogue.scopes import ReadingContext

# %% operators

BINARY_METHODS = MappingProxyType(
    {
        ast.Add: "add",
        ast.BitAnd: "and",
        ast.BitOr: "or",
        ast.BitXor: "xor",
        ast.Div: "truediv",
        ast.FloorDiv: "floordiv",
        ast.LShift: "lshift",
        ast.MatMult: "matmul",
        ast.Mod: "mod",
        ast.Mult: "mul",
        ast.Pow: "pow",
        ast.RShift: "rshift",
        ast.Sub: "sub",
    }
)
"""
The name of the method each binary operator runs, without its underscores.
"""

COMPARISON_METHODS = MappingProxyType(
    {
        ast.Eq: "__eq__",
        ast.NotEq: "__ne__",
        ast.Lt: "__lt__",
        ast.LtE: "__le__",
        ast.Gt: "__gt__",
        ast.GtE: "__ge__",
    }
)
"""
The method each comparison runs on its left operand.
"""

REFLECTED_METHODS = MappingProxyType(
    {
        "__eq__": "__eq__",
        "__ne__": "__ne__",
        "__lt__": "__gt__",
        "__le__": "__ge__",
        "__gt__": "__lt__",
        "__ge__": "__le__",
    }
)
"""
The method the right operand of each comparison may answer with instead.
"""

DECLINED = LibraryShape("builtins.NotImplemented")
"""
What an operator's method gives to have the other operand asked.
"""

UNARY_METHODS = MappingProxyType(
    {ast.USub: "__neg__", ast.UAdd: "__pos__", ast.Invert: "__invert__"}
)
"""
The method each unary operator runs.
"""

DIVISIONS = (ast.Div, ast.FloorDiv, ast.Mod)
"""
The operators that refuse zero.
"""

TRUTH_METHODS = ("__bool__", "__len__")
"""
What decides whether an object counts as true.
"""

NUMBERS = frozenset(
    InstanceShape(DefinitionPlace(name))
    for name in ("builtins.int", "builtins.float", "builtins.bool")
)
"""
The numbers a program writes.
"""

TRUTH = InstanceShape(DefinitionPlace("builtins.bool"))
"""
Whether something holds.
"""

MAPPINGS = ("collections.abc.Mapping",)
"""
The classes whose subscripts are keys.
"""


# %% where assignments go


@dataclass
class ClassBody:
    """
    The class whose body is being read.
    """

    place: DefinitionPlace
    """
    The class.
    """

    variables: dict[str, Value]
    """
    The variables around it.
    """


@dataclass
class TriedBlock:
    """
    What happened so far in a block that an exception may leave anywhere.
    """

    assigned: dict[str, Value] = field(default_factory=dict)
    """
    Everything it put into each variable.
    """

    sources: set[ValueSource] = field(default_factory=set)
    """
    What decides the values in it.
    """


# %% expressions


@dataclass
class ExpressionReading(CallReading, ABC):
    """
    Follows expressions.
    """

    context: ReadingContext = field(default_factory=ReadingContext)
    """
    The place being read.
    """

    class_bodies: list[ClassBody] = field(default_factory=list)
    """
    The class bodies around it within the unit, outermost first.
    """

    tried_blocks: list[TriedBlock] = field(default_factory=list)
    """
    The blocks around it that handlers stand behind.
    """

    def evaluate(self, node: ast.expr) -> Value:
        """
        Follow an expression.

        :param node: The expression.
        :return: What it gives.
        """
        value = self.visit(node)
        self.note_used_as_value(value)
        for block in self.tried_blocks:
            block.sources |= value.sources
        return value

    def note_used_as_value(self, value: Value) -> None:
        """
        Record the functions a value may be, which can then be called anywhere.

        :param value: The value.
        """
        for shape in value.ordered_shapes:
            if isinstance(shape, FunctionShape):
                self.knowledge.used_as_values.add(shape.unit)

    def evaluated_elsewhere(
        self, expression: ast.expr, reader: DefinitionReader, context: ReadingContext
    ) -> Value:
        place = DefinitionPlace(reader.module.path.name, reader.module.file)
        module = self.knowledge.units[UnitKey(place)]
        elsewhere = type(self)(
            self.knowledge, replace(module, key=self.unit.key), context=context
        )
        return elsewhere.evaluate(expression)

    @singledispatchmethod
    def visit(self, node: ast.expr) -> Value:
        """
        Follow an expression by its syntax.

        :param node: The expression.
        :return: What it gives.
        """
        self.leave_open(OpenReason.UNREADABLE_SYNTAX, node)
        return Value.unknown(OpenReason.UNREADABLE_SYNTAX)

    # %%% written values

    @visit.register
    def visit_constant(self, node: ast.Constant) -> Value:
        """
        :param node: A written constant.
        """
        if node.value is None:
            return Value.of(NONE_TYPE)
        return Value.of(
            InstanceShape(DefinitionPlace(f"builtins.{type(node.value).__name__}"))
        )

    @visit.register
    def visit_formatted_text(self, node: ast.JoinedStr) -> Value:
        """
        :param node: A text with expressions in it.
        """
        given = [self.evaluate(part) for part in node.values]
        return Value(
            frozenset((TEXT,)),
            sources=frozenset().union(*(value.sources for value in given)),
        )

    @visit.register
    def visit_formatted_value(self, node: ast.FormattedValue) -> Value:
        """
        :param node: An expression inside a text.
        """
        value = self.evaluate(node.value)
        if node.format_spec is not None:
            self.evaluate(node.format_spec)
        conversion = "" if node.conversion < 0 else chr(node.conversion)
        methods = CONVERSIONS.get(conversion, FORMATTED)
        self.operate(value, methods, UNKNOWN_ARGUMENTS, node)
        return Value(frozenset((TEXT,)), sources=self.sources_within(value))

    def collection(
        self,
        class_name: str,
        node: ast.AST,
        items: Iterable[Value],
        shapes: tuple[Shapes, ...],
    ) -> Value:
        """
        :param class_name: A builtin collection.
        :param node: The expression making one.
        :param items: What is put into it.
        :param shapes: What its type arguments say it holds.
        :return: The collection.
        """
        items = list(items)
        reference = self.created(node, class_name)
        for item in items:
            self.keep_in_collection(item, node)
            self.put((reference,), ELEMENT, replace(item, shapes=frozenset()))
        self.note_kept(items)
        return Value(
            frozenset(
                (InstanceShape(DefinitionPlace(f"builtins.{class_name}"), shapes),)
            ),
            frozenset((reference,)),
            frozenset().union(*(item.sources for item in items)),
            frozenset().union(*(item.assumptions for item in items)),
        )

    def tuple_of(self, items: list[Value], node: ast.AST) -> Value:
        """
        :param items: What a tuple the library makes holds at each position.
        :param node: The step making it.
        :return: The tuple.
        """
        return self.collection(
            "tuple", node, items, tuple(item.shapes for item in items)
        )

    def note_kept(self, items: list[Value]) -> None:
        """
        :param items: Values put into a collection.
        """
        for item in items:
            self.note_used_as_value(item)

    def written_items(self, nodes: list[ast.expr]) -> list[Value]:
        """
        :param nodes: The elements a collection is written with.
        :return: What each is, or gives when it is unpacked.
        """
        return [self.evaluate(node) for node in nodes]

    @staticmethod
    def shapes_of(items: Iterable[Value]) -> Shapes:
        """
        :param items: Values.
        :return: Everything they may be.
        """
        return frozenset().union(*(item.shapes for item in items))

    @visit.register
    def visit_tuple(self, node: ast.Tuple) -> Value:
        """
        :param node: A written tuple.
        """
        items = self.written_items(node.elts)
        return self.collection(
            "tuple", node, items, tuple(item.shapes for item in items)
        )

    @visit.register
    def visit_list(self, node: ast.List) -> Value:
        """
        :param node: A written list.
        """
        items = self.written_items(node.elts)
        return self.collection("list", node, items, (self.shapes_of(items),))

    @visit.register
    def visit_set(self, node: ast.Set) -> Value:
        """
        :param node: A written set.
        """
        items = [
            self.iterate(self.evaluate(one.value), one)
            if isinstance(one, ast.Starred)
            else self.evaluate(one)
            for one in node.elts
        ]
        for item in items:
            self.use_as_key(item, node)
        return self.collection("set", node, items, (self.shapes_of(items),))

    @visit.register
    def visit_dictionary(self, node: ast.Dict) -> Value:
        """
        :param node: A written dictionary.
        """
        keys: list[Value] = []
        values: list[Value] = []
        for key, written in zip(node.keys, node.values, strict=True):
            value = self.evaluate(written)
            if key is None:
                self.iterate(value, node, ArgumentUse.SPREAD)
                keys.append(self.mapped(value, 0))
                values.append(self.mapped(value, 1))
                continue
            keys.append(self.evaluate(key))
            self.use_as_key(keys[-1], node)
            values.append(value)
        return self.collection(
            "dict",
            node,
            [*keys, *values],
            (self.shapes_of(keys), self.shapes_of(values)),
        )

    # %%% comprehensions

    def comprehend(
        self,
        node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
        *written: ast.expr,
    ) -> list[Value]:
        """
        Follow a comprehension.

        :param node: The comprehension.
        :param written: The expressions giving its items.
        :return: What each of them gives.
        """
        around = self.path
        given: list[Value] = []
        for _ in range(2):
            self.path = around.branch(())
            for generator in node.generators:
                iterated = self.evaluate(generator.iter)
                self.path = self.path.branch(iterated.sources)
                item = self.iterate(
                    iterated,
                    generator.iter,
                    ArgumentUse.ITERATE_ASYNCHRONOUSLY
                    if generator.is_async
                    else ArgumentUse.ITERATE,
                )
                self.bind(generator.target, item)
                for condition in generator.ifs:
                    self.path, _ignored = self.split(condition)
            given = [
                self.evaluate(one).decided_by(self.path.deciding) for one in written
            ]
        bound = {
            name.id
            for generator in node.generators
            for name in ast.walk(generator.target)
            if isinstance(name, ast.Name)
        }
        kept = {
            name: value
            for name, value in self.path.variables.items()
            if name not in bound and name not in around.variables
        }
        for one in ast.walk(node):
            if isinstance(one, ast.NamedExpr) and one.target.id in around.variables:
                kept[one.target.id] = around.variables[one.target.id].joined(
                    self.path.variables.get(one.target.id, NOTHING)
                )
        self.path = replace(around, variables={**around.variables, **kept})
        return given

    @visit.register
    def visit_list_comprehension(self, node: ast.ListComp) -> Value:
        """
        :param node: A list built from what something gives.
        """
        items = self.comprehend(node, node.elt)
        return self.collection("list", node, items, (items[0].shapes,))

    @visit.register
    def visit_set_comprehension(self, node: ast.SetComp) -> Value:
        """
        :param node: A set built from what something gives.
        """
        items = self.comprehend(node, node.elt)
        self.use_as_key(items[0], node)
        return self.collection("set", node, items, (items[0].shapes,))

    @visit.register
    def visit_dictionary_comprehension(self, node: ast.DictComp) -> Value:
        """
        :param node: A dictionary built from what something gives.
        """
        items = self.comprehend(node, node.key, node.value)
        self.use_as_key(items[0], node)
        return self.collection("dict", node, items, (items[0].shapes, items[1].shapes))

    @visit.register
    def visit_generator(self, node: ast.GeneratorExp) -> Value:
        """
        :param node: An expression giving items as they are asked for.
        """
        with self.run_when_iterated(node):
            items = self.comprehend(node, node.elt)
        return self.as_generator(
            self.collection("iterator", node, items, (items[0].shapes,)), node
        )

    # %%% names and attributes

    @visit.register
    def visit_name(self, node: ast.Name) -> Value:
        """
        :param node: A name.
        """
        return self.name_value(node, self.context)

    @visit.register
    def visit_attribute(self, node: ast.Attribute) -> Value:
        """
        :param node: A dotted name.
        """
        inherited = self.inherited(node)
        if inherited is not None:
            return inherited
        return self.attribute(self.evaluate(node.value), node.attr, node)

    @visit.register
    def visit_subscript(self, node: ast.Subscript) -> Value:
        """
        :param node: An object with an index, a key or a slice.
        """
        value = self.evaluate(node.value)
        index = self.evaluate(node.slice)
        found: list[Value] = []
        for shape in self.each_way(
            list(self.exact_shapes(value)) or value.ordered_shapes
        ):
            one = self.instance(shape, value)
            is_generic = isinstance(shape, LibraryShape) and self.is_immutable(shape)
            if is_generic or isinstance(shape, ClassShape):
                found.append(self.subscripted_class(one, shape, index, node))
                continue
            is_plain = self.note_failed_lookup(shape, node)
            if isinstance(shape, InstanceShape) and (
                shape.class_place.file is None
                or self.is_handled_by_collection(shape, ("__getitem__",))
            ):
                self.look_up(shape, index, node.slice)
            given = None
            if not is_plain:
                given = self.operate(
                    one, ("__getitem__",), CallArguments((index,)), node
                )
            elif isinstance(shape, InstanceShape):
                self.defer(shape, value, ArgumentUse.OPERATOR, node, ("__getitem__",))
                self.call_in_subclasses(
                    shape, one, "__getitem__", CallArguments((index,)), node
                )
            found.append(
                given if given is not None else self.item(one, shape, node.slice)
            )
            if isinstance(shape, InstanceShape) and self.is_handled_by_collection(
                shape, ("__getitem__",)
            ):
                with self.perhaps():
                    missing = self.operate(
                        one, ("__missing__",), CallArguments((index,)), node
                    )
                found += [] if missing is None else [missing]
        joined = found[0].joined(*found[1:]) if found else NOTHING
        return joined.decided_by(index.sources)

    def subscripted_class(
        self, value: Value, shape: Shape, index: Value, node: ast.Subscript
    ) -> Value:
        """
        :param value: A class.
        :param shape: What it is.
        :param index: What it is subscripted with.
        :param node: The step.
        :return: What the subscript gives, the class itself unless it has code for it.
        """
        arguments = CallArguments((index,))
        given = self.operate(value, ("__getitem__",), arguments, node)
        if given is not None:
            return given
        has_code = isinstance(shape, ClassShape) and any(
            isinstance(base, ClassEntry) and "__class_getitem__" in base.functions
            for base in self.knowledge.classes.lookup_order(shape.class_place)
        )
        if not has_code:
            return value
        return self.call(
            self.attribute(value, "__class_getitem__", node), arguments, node
        ).joined(value)

    def look_up(self, shape: InstanceShape, index: Value, node: ast.expr) -> None:
        """
        Follow what a collection of the library runs to find an item.

        :param shape: The collection.
        :param index: What it is subscripted with.
        :param node: The same as written.
        """
        if self.is_mapping(shape):
            self.use_as_key(index, node)
        elif isinstance(node, ast.Slice):
            self.operate_on_held(index, ("__index__",), node)
        else:
            self.operate(index, ("__index__",), CallArguments(), node)

    def part(self, value: Value, shape: Shape, node: ast.AST) -> Value:
        """
        :param value: A collection.
        :param shape: What it is.
        :param node: The step taking a slice of it.
        :return: The slice, a new collection where the library makes it.
        """
        if not isinstance(shape, InstanceShape) or self.is_open(shape):
            return replace(
                value,
                references=value.references | {UNDECIDED_OBJECT},
                reasons=value.reasons | {OpenReason.UNKNOWN_OBJECT},
            )
        reference = self.created(node, "slice")
        held = self.element(value)
        self.put((reference,), ELEMENT, replace(held, shapes=frozenset()))
        builtin = next(
            (
                InstanceShape(DefinitionPlace(base.path))
                for base in self.knowledge.classes.lookup_order(shape.class_place)
                if isinstance(base, DescribedBase)
                and base.path.startswith(f"{BUILTINS}.")
                and base.path != OBJECT
            ),
            None,
        )
        is_of_commit = shape.class_place in self.knowledge.classes.entries
        sliced = builtin if is_of_commit and builtin is not None else shape
        return self.settled(
            replace(
                value, shapes=frozenset((sliced,)), references=frozenset((reference,))
            )
        )

    def item(self, value: Value, shape: Shape, index: ast.expr) -> Value:
        """
        :param value: A collection.
        :param shape: What it is.
        :param index: What it is subscripted with.
        :return: What the subscript gives.
        """
        if isinstance(index, ast.Slice):
            return self.part(value, shape, index)
        if not isinstance(shape, InstanceShape):
            return self.element(value)
        if self.is_mapping(shape):
            return self.mapped(value, 1)
        is_tuple = shape.class_place.qualified_name == "builtins.tuple"
        position = index.value if isinstance(index, ast.Constant) else None
        if (
            is_tuple
            and isinstance(position, int)
            and 0 <= position < len(shape.arguments)
            and len(shape.arguments) > 1
        ):
            return self.held_value(value, ELEMENT, shape.arguments[position])
        return self.element(value)

    def is_mapping(self, shape: InstanceShape) -> bool:
        """
        :param shape: What a collection is.
        :return: Whether its subscripts are keys.
        """
        return any(
            self.knowledge.classes.is_subclass(shape.class_place, DefinitionPlace(name))
            for name in MAPPINGS
        )

    def note_failed_lookup(self, shape: Shape, node: ast.Subscript) -> bool:
        """
        Record what a subscript raises when nothing is there.

        :param shape: What is subscripted.
        :param node: The step.
        :return: Whether it is a plain collection of the library.
        """
        if isinstance(node.slice, ast.Slice):
            return isinstance(shape, InstanceShape) and shape.class_place.file is None
        if not isinstance(shape, InstanceShape) or self.is_open(shape):
            self.note_possible_raise("builtins.LookupError", node)
            return False
        if shape.class_place.file is not None:
            return False
        name = shape.class_place.qualified_name
        if name == "os.environ" or name == "re.Match":
            return False
        if self.is_mapping(shape):
            if name not in ("collections.defaultdict", "collections.Counter"):
                self.note_possible_raise("builtins.KeyError", node)
            if name == "collections.defaultdict":
                self.call_unknown(OpenReason.UNKNOWN_CLASS, CallArguments(), node)
            return True
        self.note_possible_raise("builtins.IndexError", node)
        return True

    @visit.register
    def visit_slice(self, node: ast.Slice) -> Value:
        """
        :param node: The bounds of a slice.
        """
        given = [
            self.evaluate(part)
            for part in (node.lower, node.upper, node.step)
            if part is not None
        ]
        return self.collection("slice", node, given, (self.shapes_of(given),))

    @visit.register
    def visit_starred(self, node: ast.Starred) -> Value:
        """
        :param node: A collection spread into its items.
        """
        value = self.evaluate(node.value)
        self.operate(value, LENGTH_METHODS, CallArguments(), node)
        return self.iterate(value, node)

    # %%% calls

    @visit.register
    def visit_call(self, node: ast.Call) -> Value:
        """
        :param node: A call.
        """
        special = self.called_by_syntax(node)
        if special is not None:
            return special
        if isinstance(node.func, ast.Attribute):
            inherited = self.inherited(node.func)
            if inherited is None:
                holder = self.evaluate(node.func.value)
                arguments = self.arguments(node)
                if node.func.attr == "format" and TEXT in holder.shapes:
                    self.fill_format(node.func.value, arguments, node)
                return self.call_method(holder, node.func.attr, arguments, node)
            return self.call(inherited, self.arguments(node), node, node.func.attr)
        called = (
            self.name_value(node.func, self.context)
            if isinstance(node.func, ast.Name)
            else self.evaluate(node.func)
        )
        return self.call(called, self.arguments(node), node)

    def arguments(self, node: ast.Call) -> CallArguments:
        """
        :param node: A call.
        :return: What it passes.
        """
        positional: list[Value] = []
        unpacked: list[Value] = []
        for written in node.args:
            if isinstance(written, ast.Starred):
                unpacked.append(self.evaluate(written))
            elif unpacked:
                unpacked.append(self.evaluate(written))
            else:
                positional.append(self.evaluate(written))
        keywords: dict[str, Value] = {}
        for keyword in node.keywords:
            value = self.evaluate(keyword.value)
            if keyword.arg is None:
                self.iterate(value, node, ArgumentUse.SPREAD)
                unpacked.append(self.mapped(value, 1))
            else:
                keywords[keyword.arg] = value
        return CallArguments(
            tuple(positional),
            keywords,
            unpacked[0].joined(*unpacked[1:]) if unpacked else None,
        )

    def fill_format(
        self, template: ast.expr, arguments: CallArguments, node: ast.Call
    ) -> None:
        """
        Follow what :meth:`str.format` runs on the values it fills in.

        :param template: The template as written.
        :param arguments: The values.
        :param node: The call.
        """
        if not isinstance(template, ast.Constant) or arguments.unpacked is not None:
            for value in arguments.values:
                for methods in (FORMATTED, WRITTEN, REPRESENTED):
                    with self.perhaps():
                        self.operate(value, methods, UNKNOWN_ARGUMENTS, node)
            self.assume(Assumption.OPERATIONS_ARE_PLAIN)
            return
        for place in TemplateField.in_format_template(template.value):
            for value in arguments.named(place.argument):
                if place.has_lookup:
                    self.leave_open(OpenReason.COMPUTED, node)
                else:
                    self.operate(value, place.methods, UNKNOWN_ARGUMENTS, node)

    def outside_path(self, node: ast.expr) -> str | None:
        """
        :param node: What is called.
        :return: Its dotted path outside the commit, ``None`` when it is none.
        """
        if isinstance(node, ast.Name) and node.id in self.path.variables:
            named = self.path.variables[node.id]
            paths = [
                shape.path for shape in named.shapes if isinstance(shape, LibraryShape)
            ]
            return paths[0] if len(paths) == len(named.shapes) == 1 else None
        named = self.unit.reader.meaning(node, self.context)
        if not isinstance(named, NameTarget) or named.file is not None:
            return None
        return self.knowledge.library.canonical(named.qualified_name)

    def called_by_syntax(self, node: ast.Call) -> Value | None:
        """
        Follow a call that means more than its arguments' values show.

        :param node: The call.
        :return: What it gives, ``None`` for any other call.
        """
        if not isinstance(node.func, (ast.Name, ast.Attribute)):
            return None
        path = self.outside_path(node.func)
        if path == "typing.cast" and len(node.args) == 2:
            self.note_outside_call(path, node)
            value = self.evaluate(node.args[1])
            return replace(
                value,
                shapes=self.annotated_shapes(node.args[0], self.context),
                assumptions=value.assumptions | {Assumption.ANNOTATIONS_HOLD},
            )
        if path == "dataclasses.replace" and node.args:
            return self.replace_fields(node)
        if path == "builtins.super" and not node.args:
            return self.own_receiver() or Value.unknown(OpenReason.UNKNOWN_CLASS)
        return None

    def replace_fields(self, node: ast.Call) -> Value:
        """
        Follow a call of :func:`dataclasses.replace`, which creates an instance anew.

        :param node: The call.
        :return: The new instance.
        """
        self.note_outside_call("dataclasses.replace", node)
        arguments = self.arguments(node)
        kept = arguments.positional[0]
        given = CallArguments((), arguments.keywords, self.held_by(kept))
        classes = [
            replace(
                kept, shapes=frozenset((ClassShape(shape.class_place, shape.is_exact),))
            )
            for shape in kept.shapes
            if isinstance(shape, InstanceShape)
        ]
        results = [self.call(one, given, node) for one in classes]
        if len(classes) < len(kept.shapes):
            results.append(self.call_unknown(OpenReason.UNKNOWN_CLASS, arguments, node))
        return results[0].joined(*results[1:]).decided_by(self.sources_within(kept))

    def held_by(self, value: Value) -> Value:
        """
        :param value: An object.
        :return: Anything it holds.
        """
        return Value(
            frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),)),
            self.reached_through(value.references),
            self.sources_within(value),
        )

    # %%% inherited members

    def own_receiver(self) -> Value | None:
        """
        What the method being read is bound to, ``None`` outside a method.
        """
        unit: CodeUnit | None = self.unit
        while unit is not None and unit.class_place is None:
            unit = (
                None if unit.enclosing is None else self.knowledge.units[unit.enclosing]
            )
        if unit is None or isinstance(unit.node, (ast.Module, ast.Lambda)):
            return None
        declared = unit.node.args
        parameters = [*declared.posonlyargs, *declared.args]
        if not parameters:
            return None
        shape = (
            ClassShape(unit.class_place, is_exact=False)
            if unit.is_class_method or unit.node.name == "__new__"
            else InstanceShape(unit.class_place, is_exact=False)
        )
        name = parameters[0].arg
        known = (
            self.path.variables.get(name)
            if unit is self.unit
            else Value(
                references=frozenset(
                    (
                        replace(
                            UNDECIDED_OBJECT,
                            origin=EnclosingVariableOrigin(unit.key, name),
                        ),
                    )
                )
            )
        )
        if known is None:
            return None
        return replace(known, shapes=frozenset((shape,)))

    def inherited(self, node: ast.Attribute) -> Value | None:
        """
        :param node: An attribute read.
        :return: The member of a base class that ``super()`` gives, ``None`` for any
            other attribute.
        """
        written = node.value
        if not (
            isinstance(written, ast.Call)
            and isinstance(written.func, ast.Name)
            and self.outside_path(written.func) == "builtins.super"
        ):
            return None
        receiver = self.own_receiver() if not written.args else None
        if receiver is None:
            return Value.unknown(OpenReason.UNKNOWN_BASE)
        receiver = self.decided_by_class(receiver)
        shape = receiver.ordered_shapes[0]
        place = shape.class_place
        classes = self.knowledge.classes
        found: dict[object, Value] = {}
        for start in self.each_way(
            (place, *(one.place for one in classes.subclasses.get(place, ())))
        ):
            order = list(classes.lookup_order(start))
            after = next(
                (
                    position
                    for position, one in enumerate(order)
                    if isinstance(one, ClassEntry) and one.place == place
                ),
                None,
            )
            if after is None:
                continue
            identity, value = self.member_after(
                order[after + 1 :], shape, receiver, node
            )
            found.setdefault(identity, value)
        self.assume(Assumption.SUBCLASSES_ARE_KNOWN)
        values = list(found.values())
        if not values:
            return Value.unknown(OpenReason.UNKNOWN_BASE)
        return values[0].joined(*values[1:]).resting_on(receiver)

    def member_after(
        self,
        order: list[LinearBase],
        shape: InstanceShape | ClassShape,
        receiver: Value,
        node: ast.Attribute,
    ) -> tuple[object, Value]:
        """
        :param order: The classes looked in.
        :param shape: What the receiver is.
        :param receiver: The receiver.
        :param node: The attribute read.
        :return: The class having the member, and the member.
        """
        name = node.attr
        exact = replace(shape, is_exact=True)
        for base in order:
            if isinstance(base, UndecidedBase):
                return base, (
                    Value.unknown(OpenReason.UNKNOWN_BASE)
                    if base.path is None
                    else self.outside_object(f"{base.path}.{name}", receiver)
                )
            if isinstance(base, ClassEntry):
                if name in base.functions and isinstance(shape, ClassShape):
                    receiver = replace(receiver, shapes=frozenset((shape,)))
                value = self.member_of_entry(base, exact, receiver, name, node)
                if (
                    value is None
                    and name == "__init__"
                    and base.has_generated_initializer
                ):
                    return base, Value.unknown(OpenReason.GENERATED_CODE)
            else:
                value = self.member_of_described(base, receiver, name, node)
            if value is not None:
                return (
                    base.place if isinstance(base, ClassEntry) else base.path
                ), value
        described = next(
            (base.path for base in order if isinstance(base, DescribedBase)), None
        )
        if name in ("__init__", "__init_subclass__"):
            path = f"builtins.object.{name}"
        elif name == "__new__":
            path = "builtins.object.__new__"
        else:
            path = f"{described or 'builtins.object'}.{name}"
        return path, self.outside_object(path, receiver)

    # %%% operators

    @visit.register
    def visit_binary(self, node: ast.BinOp) -> Value:
        """
        :param node: An operator between two operands.
        """
        left = self.evaluate(node.left)
        right = self.evaluate(node.right)
        name = BINARY_METHODS[type(node.op)]
        return self.combine(left, right, name, node, node.op, node.right)

    def combine(
        self,
        left: Value,
        right: Value,
        name: str,
        node: ast.AST,
        operator: ast.operator,
        divisor: ast.expr,
    ) -> Value:
        """
        Follow a binary operator.

        :param left: Its left operand.
        :param right: Its right operand.
        :param name: The name of its method, without underscores.
        :param node: The step.
        :param operator: The operator.
        :param divisor: Its right operand as written.
        :return: What it gives.
        """
        self.note_division(left, operator, divisor, node)
        repeats = ("__index__",) if isinstance(operator, ast.Mult) else ()
        given = [
            self.operate(
                left,
                (f"__{name}__", *(repeats if self.is_sequence(right) else ())),
                CallArguments((right,)),
                node,
            )
        ]
        fills = isinstance(operator, ast.Mod) and left.shapes == {TEXT}
        if (
            self.is_subclass_among(right, TEXT)
            if fills
            else self.may_ask_right(left, given[0], right)
        ):
            reflected = (
                f"__r{name}__",
                *(repeats if self.is_sequence(left) else ()),
            )
            with self.perhaps():
                given.append(
                    self.operate(right, reflected, CallArguments((left,)), node)
                )
        sources = left.sources | right.sources
        if isinstance(operator, ast.Mod) and TEXT in left.shapes:
            sources |= self.sources_within(right)
            self.fill_percent(node, right)
        found = [value for value in given if value is not None]
        shapes: set[Shape] = set()
        operands = left.shapes | right.shapes
        if operands and operands <= NUMBERS:
            shapes |= NUMBERS
        elif given[0] is not None and len(left.shapes) == 1:
            pass
        elif left.shapes and all(
            isinstance(shape, InstanceShape) and shape.class_place.file is None
            for shape in left.shapes
        ):
            shapes |= left.shapes | {
                shape
                for shape in right.shapes
                if isinstance(shape, InstanceShape) and shape.class_place.file is None
            }
        elif not found:
            shapes.add(UnknownShape(OpenReason.UNKNOWN_CLASS))
        if shapes:
            reference = self.created(node, "result")
            for operand in (left, right):
                self.put(
                    (reference,),
                    ELEMENT,
                    Value(
                        references=self.reached_through(operand.references),
                        sources=operand.sources,
                        assumptions=operand.assumptions,
                    ),
                )
            unknown = any(isinstance(shape, UnknownShape) for shape in shapes)
            found.append(
                self.settled(
                    Value(
                        frozenset(shapes),
                        frozenset((reference, UNDECIDED_OBJECT))
                        if unknown
                        else frozenset((reference,)),
                        sources,
                        left.assumptions | right.assumptions,
                    )
                )
            )
        return found[0].joined(*found[1:]).decided_by(sources)

    def is_sequence(self, value: Value) -> bool:
        """
        :param value: A value.
        :return: Whether it may be a sequence of the library, which can be repeated.
        """
        return any(
            isinstance(shape, InstanceShape)
            and shape.class_place.file is None
            and (
                shape == TEXT
                or shape.class_place.qualified_name == "builtins.bytes"
                or self.knowledge.classes.is_subclass(
                    shape.class_place, DefinitionPlace("collections.abc.Sequence")
                )
                is True
            )
            for shape in value.shapes
        )

    def fill_percent(self, node: ast.AST, given: Value) -> None:
        """
        Follow what a ``%`` template runs on the values it fills in.

        :param node: The operator.
        :param given: Its right operand.
        """
        is_written = isinstance(node, ast.BinOp) and isinstance(node.left, ast.Constant)
        fields = (
            TemplateField.in_percent_template(node.left.value)
            if is_written and isinstance(node.left.value, str)
            else ()
        )
        for shape in self.each_way(given.ordered_shapes):
            one = self.instance(shape, given)
            is_tuple = (
                isinstance(shape, InstanceShape)
                and shape.class_place.qualified_name == "builtins.tuple"
            )
            for place in fields:
                self.operate(
                    self.filled_in(one, shape, place, node),
                    place.methods,
                    CallArguments(),
                    node,
                )
            if fields:
                continue
            for methods in dict.fromkeys(PERCENT_CONVERSIONS.values()):
                with self.perhaps():
                    self.operate(
                        self.element(one) if is_tuple else one,
                        methods,
                        CallArguments(),
                        node,
                    )

    def filled_in(
        self, value: Value, shape: Shape, place: TemplateField, node: ast.AST
    ) -> Value:
        """
        :param value: The right operand of a ``%`` template.
        :param shape: What it is.
        :param place: One place the template fills.
        :param node: The operator.
        :return: What is written there.
        """
        if not place.argument.isdigit():
            found = self.operate(value, ("__getitem__",), UNKNOWN_ARGUMENTS, node)
            return self.mapped(value, 1) if found is None else found
        is_tuple = (
            isinstance(shape, InstanceShape)
            and shape.class_place.qualified_name == "builtins.tuple"
        )
        if not is_tuple:
            return value
        position = int(place.argument)
        if position < len(shape.arguments) and len(shape.arguments) > 1:
            return self.held_value(value, ELEMENT, shape.arguments[position])
        return self.element(value)

    def note_division(
        self,
        left: Value,
        operator: ast.operator,
        divisor: ast.expr,
        node: ast.AST,
    ) -> None:
        """
        Record that a division may be by zero.

        :param left: What is divided.
        :param operator: The operator.
        :param divisor: What it is divided by, as written.
        :param node: The step.
        """
        if not isinstance(operator, DIVISIONS):
            return
        if isinstance(divisor, ast.Constant) and divisor.value:
            return
        is_number = any(
            not isinstance(shape, InstanceShape)
            or shape in NUMBERS
            or replace(shape, is_exact=True) in NUMBERS
            or self.is_open(shape)
            for shape in left.shapes
        )
        if is_number:
            self.note_possible_raise("builtins.ZeroDivisionError", node)

    @visit.register
    def visit_unary(self, node: ast.UnaryOp) -> Value:
        """
        :param node: An operator before one operand.
        """
        value = self.evaluate(node.operand)
        if isinstance(node.op, ast.Not):
            self.operate(value, TRUTH_METHODS, CallArguments(), node)
            return Value(frozenset((TRUTH,)), sources=value.sources)
        given = self.operate(
            value, (UNARY_METHODS[type(node.op)],), CallArguments(), node
        )
        return value if given is None else given.decided_by(value.sources)

    @visit.register
    def visit_comparison(self, node: ast.Compare) -> Value:
        """
        :param node: One or more comparisons in a row.
        """
        first = self.evaluate(node.left)
        second = self.evaluate(node.comparators[0])
        given = self.compare(first, node.ops[0], second, node)
        sources = given | self.sources_within(first) | self.sources_within(second)
        with self.perhaps():
            left = second
            for operator, written in zip(
                node.ops[1:], node.comparators[1:], strict=True
            ):
                right = self.evaluate(written)
                sources |= self.compare(left, operator, right, node)
                sources |= self.sources_within(right)
                left = right
        return Value(frozenset((TRUTH,)), sources=sources)

    def compare(
        self, left: Value, operator: ast.cmpop, right: Value, node: ast.AST
    ) -> frozenset[ValueSource]:
        """
        Follow one comparison.

        :param left: Its left operand.
        :param operator: The operator.
        :param right: Its right operand.
        :param node: The step.
        :return: What decides the answer besides the operands.
        """
        if isinstance(operator, (ast.In, ast.NotIn)):
            return self.look_for(left, right, node)
        name = COMPARISON_METHODS.get(type(operator))
        if name is None:
            return frozenset()
        reflected = REFLECTED_METHODS[name]
        also = ("__eq__",) if name == "__ne__" else ()
        given = self.operate(left, (name, *also), CallArguments((right,)), node)
        sources = (given or NOTHING).sources
        if not self.may_ask_right(left, given, right):
            return sources
        with self.perhaps():
            answer = self.operate(
                right, (reflected, *also), CallArguments((left,)), node
            )
        return sources | (answer or NOTHING).sources

    def may_ask_right(self, left: Value, given: Value | None, right: Value) -> bool:
        """
        :param left: The left operand of an operator.
        :param given: What its method gives, ``None`` when none is seen.
        :param right: The right operand.
        :return: Whether the right operand's method may run too: the left one may
            decline, or the right one's class may come first as its subclass.
        """
        if given is None or self.may_decline(left, given):
            return True
        (operand,) = left.shapes
        return self.is_subclass_among(right, operand)

    def is_subclass_among(self, right: Value, operand: InstanceShape) -> bool:
        """
        :param right: A right operand.
        :param operand: What the left operand is.
        :return: Whether the right one may be of a subclass, whose method comes first.
        """
        return any(
            not isinstance(shape, InstanceShape)
            or self.knowledge.classes.is_subclass(
                shape.class_place, operand.class_place
            )
            is not False
            for shape in right.shapes
        )

    def may_decline(self, operand: Value, given: Value) -> bool:
        """
        :param operand: An operand of an operator.
        :param given: What its method gives.
        :return: Whether the method may leave the operation to another one.
        """
        if given.assumptions or len(operand.shapes) != 1:
            return True
        (shape,) = operand.shapes
        return (
            not isinstance(shape, InstanceShape)
            or shape.class_place not in self.knowledge.classes.entries
            or any(
                isinstance(one, UnknownShape) or one == DECLINED for one in given.shapes
            )
        )

    def look_for(
        self, item: Value, container: Value, node: ast.AST
    ) -> frozenset[ValueSource]:
        """
        Follow an ``in``.

        :param item: What is looked for.
        :param container: Where.
        :param node: The step.
        :return: What decides the answer besides them.
        """
        sources: set[ValueSource] = set()
        for shape in self.each_way(container.ordered_shapes):
            one = self.instance(shape, container)
            is_own = isinstance(shape, (ClassShape, SuspendedShape)) or (
                isinstance(shape, InstanceShape)
                and (
                    shape.class_place in self.knowledge.classes.entries
                    or shape.class_place.qualified_name == "os.environ"
                )
                and not self.is_handled_by_collection(shape, ("__contains__",))
            )
            if is_own:
                sources |= self.ask_whether_holds(one, CallArguments((item,)), node)
            elif not isinstance(shape, InstanceShape) or self.is_open(shape):
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                if isinstance(shape, ArgumentShape):
                    self.defer(
                        shape,
                        container,
                        ArgumentUse.OPERATOR,
                        node,
                        ("__contains__",),
                    )
            else:
                self.defer(
                    shape, container, ArgumentUse.OPERATOR, node, ("__contains__",)
                )
                sources |= self.look_in(item, one, shape, node)
        return frozenset(sources)

    def look_in(
        self, item: Value, container: Value, shape: InstanceShape, node: ast.AST
    ) -> frozenset[ValueSource]:
        """
        Follow an ``in`` with a collection of the library.

        :param item: What is looked for.
        :param container: The collection.
        :param shape: What it is.
        :param node: The step.
        :return: What decides the answer besides them.
        """
        given = None
        is_by_hash = self.is_mapping(shape) or self.knowledge.classes.is_subclass(
            shape.class_place, DefinitionPlace("collections.abc.Set")
        )
        if is_by_hash:
            self.use_as_key(item, node)
        else:
            with self.perhaps():
                given = self.operate(item, ("__eq__",), UNKNOWN_ARGUMENTS, node)
        self.operate_on_held(container, ("__eq__",), node)
        return (given or NOTHING).sources

    # %%% conditions

    @visit.register
    def visit_boolean(self, node: ast.BoolOp) -> Value:
        """
        :param node: Operands joined by ``and`` or ``or``.
        """
        around = self.path
        is_and = isinstance(node.op, ast.And)
        found: list[Value] = []
        ends: list[Path] = []
        for position, written in enumerate(node.values):
            is_last = position == len(node.values) - 1
            value = self.evaluate(written)
            found.append(value)
            if is_last:
                ends.append(self.path)
                break
            self.operate(value, TRUTH_METHODS, CallArguments(), written)
            when_true, when_false = self.narrowed(written, value)
            ends.append(when_false if is_and else when_true)
            self.path = when_true if is_and else when_false
        self.path = around.joined(ends)
        if not is_and:
            found = [
                replace(value, shapes=frozenset(self.exact_shapes(value)))
                if value is not found[-1]
                else value
                for value in found
            ]
        joined = found[0].joined(*found[1:])
        return joined if joined.shapes else found[-1]

    @visit.register
    def visit_conditional(self, node: ast.IfExp) -> Value:
        """
        :param node: A choice between two expressions.
        """
        around = self.path
        when_true, when_false = self.split(node.test)
        self.path = when_true
        first = self.evaluate(node.body)
        end = self.path
        self.path = when_false
        second = self.evaluate(node.orelse)
        self.path = around.joined([end, self.path])
        return first.joined(second).decided_by(when_true.deciding | when_false.deciding)

    def split(self, test: ast.expr) -> tuple[Path, Path]:
        """
        Follow a condition.

        :param test: The condition.
        :return: The path where it holds, and the path where it does not.
        """
        around = self.path
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            when_true, when_false = self.split(test.operand)
            return when_false, when_true
        if isinstance(test, ast.BoolOp):
            is_and = isinstance(test.op, ast.And)
            left: list[Path] = []
            for written in test.values:
                when_true, when_false = self.split(written)
                left.append(when_false if is_and else when_true)
                self.path = when_true if is_and else when_false
            last = self.path
            together = replace(
                around.joined(left),
                is_conditional=True,
                deciding=around.deciding.union(*(path.deciding for path in left)),
            )
            return (last, together) if is_and else (together, last)
        value = self.evaluate(test)
        self.operate(value, TRUTH_METHODS, CallArguments(), test)
        return self.narrowed(test, value)

    def narrowed(self, test: ast.expr, value: Value) -> tuple[Path, Path]:
        """
        :param test: A condition just evaluated.
        :param value: What it gave.
        :return: As :meth:`split`.
        """
        sources = self.sources_within(value)
        when_true = self.path.branch(sources)
        when_false = self.path.branch(sources)
        constant = self.constant_truth(test)
        if constant is not None:
            when_true.is_conditional = when_false.is_conditional = (
                self.path.is_conditional
            )
            (when_false if constant else when_true).is_reached = False
            return when_true, when_false
        if isinstance(test, ast.NamedExpr):
            test = test.target
        if isinstance(test, ast.Name):
            self.narrow(when_true, test, self.without_none)
        elif isinstance(test, ast.Compare) and len(test.ops) == 1:
            operator, compared = test.ops[0], test.comparators[0]
            is_none = isinstance(compared, ast.Constant) and compared.value is None
            left = (
                test.left.target if isinstance(test.left, ast.NamedExpr) else test.left
            )
            if is_none and isinstance(operator, (ast.Is, ast.Eq)):
                self.narrow(when_false, left, self.without_none)
                self.narrow(when_true, left, lambda _shapes: frozenset((NONE_TYPE,)))
            elif is_none and isinstance(operator, (ast.IsNot, ast.NotEq)):
                self.narrow(when_true, left, self.without_none)
                self.narrow(when_false, left, lambda _shapes: frozenset((NONE_TYPE,)))
        elif isinstance(test, ast.Call) and len(test.args) == 2:
            self.narrow_by_class(test, when_true, when_false)
        return when_true, when_false

    def constant_truth(self, test: ast.expr) -> bool | None:
        """
        :param test: A condition.
        :return: What it always gives while a program runs, ``None`` when that may vary.
        """
        if isinstance(test, ast.Constant):
            return bool(test.value)
        if isinstance(test, (ast.Name, ast.Attribute)):
            is_checking = self.outside_path(test) == "typing.TYPE_CHECKING"
            return False if is_checking else None
        is_top_level = isinstance(self.unit.node, ast.Module) and not self.class_bodies
        is_rebound = "__name__" in self.unit.local_names
        if is_top_level and not is_rebound and ProgramCheck.is_one(test):
            return ProgramCheck.answer(test, self.unit.is_program)
        return None

    @staticmethod
    def without_none(shapes: Shapes) -> Shapes:
        """
        :param shapes: What a value may be.
        :return: The same without ``None``.
        """
        return shapes - {NONE_TYPE}

    def narrow(
        self, path: Path, written: ast.expr, change: Callable[[Shapes], Shapes]
    ) -> None:
        """
        Keep of a variable what a condition leaves.

        :param path: The path where the condition is decided.
        :param written: What the condition is about.
        :param change: What gives what is left.
        """
        if not isinstance(written, ast.Name) or written.id not in path.variables:
            return
        known = path.variables[written.id]
        left = change(known.shapes)
        is_settled = not isinstance(
            self.unit.node, ast.Module
        ) and written.id not in self.knowledge.names_bound_elsewhere(self.unit)
        if known.shapes == {NONE_TYPE} and not left and is_settled:
            self.assume(*known.assumptions)
            path.is_reached = False
            return
        path.variables[written.id] = replace(
            known,
            shapes=left or frozenset((UnknownShape(OpenReason.UNKNOWN_CLASS),)),
        )

    def narrow_by_class(
        self, test: ast.Call, when_true: Path, when_false: Path
    ) -> None:
        """
        Keep of a variable what a call of :func:`isinstance` leaves.

        :param test: The call.
        :param when_true: The path where it holds.
        :param when_false: The path where it does not.
        """
        if self.outside_path(test.func) != "builtins.isinstance":
            return
        places = self.classes_named(test.args[1])
        if places is None or self.decide_their_instances(places):
            return
        classes = self.knowledge.classes

        def matching(shapes: Shapes) -> Shapes:
            """
            :param shapes: What a value may be.
            :return: What of it is an instance of one of the classes.
            """
            return self.instances_among(shapes, places)

        def differing(shapes: Shapes) -> Shapes:
            """
            :param shapes: What a value may be.
            :return: What of it is an instance of none of the classes.
            """
            return frozenset(
                shape
                for shape in shapes
                if not (
                    isinstance(shape, InstanceShape)
                    and any(
                        classes.is_subclass(shape.class_place, place)
                        for place in places
                    )
                )
            )

        self.narrow(when_true, test.args[0], matching)
        self.narrow(when_false, test.args[0], differing)

    def instances_among(
        self, shapes: Shapes, places: tuple[DefinitionPlace, ...]
    ) -> Shapes:
        """
        :param shapes: What a value may be.
        :param places: Several classes.
        :return: What of it is an instance of one of the classes.
        """
        found: set[Shape] = set()
        for shape in shapes:
            for place in places:
                if not isinstance(shape, InstanceShape):
                    found.add(InstanceShape(place, is_exact=False))
                    continue
                is_recognized = self.knowledge.classes.recognizes(
                    shape.class_place, place
                )
                if is_recognized is not False:
                    found.add(shape)
                if not is_recognized and not shape.is_exact:
                    found.add(InstanceShape(place, is_exact=False))
        return frozenset(found)

    def decide_their_instances(self, places: tuple[DefinitionPlace, ...]) -> bool:
        """
        :param places: Several classes.
        :return: Whether code of the commit decides what is an instance of one of them.
        """
        classes = self.knowledge.classes
        if any(
            SUBCLASS_HOOK in entry.functions
            for place in places
            for entry in classes.related(place)
        ):
            return True
        metaclasses = {
            shape.class_place
            for place in places
            if place in classes.entries
            for shape in self.as_instance_of_metaclass(
                ClassShape(place), NOTHING
            ).shapes
        }
        return any(
            name in base.method_names
            for metaclass in metaclasses
            for base in classes.lookup_order(metaclass)
            if isinstance(base, ClassEntry)
            for name in ("__instancecheck__", "__subclasscheck__")
        )

    def classes_named(self, written: ast.expr) -> tuple[DefinitionPlace, ...] | None:
        """
        :param written: One class or several, as :func:`isinstance` and ``except`` take
            them.
        :return: Their places, ``None`` when the source does not decide them.
        """
        if isinstance(written, ast.Tuple):
            each = [self.classes_named(one) for one in written.elts]
            if any(one is None for one in each):
                return None
            return tuple(place for one in each for place in one)
        if isinstance(written, ast.BinOp) and isinstance(written.op, ast.BitOr):
            left = self.classes_named(written.left)
            right = self.classes_named(written.right)
            return None if left is None or right is None else (*left, *right)
        value = self.evaluate(written)
        if len(value.shapes) != 1:
            return None
        return self.classes_meant(next(iter(value.shapes)))

    def classes_meant(self, shape: Shape) -> tuple[DefinitionPlace, ...] | None:
        """
        :param shape: What one class or a tuple of several is.
        :return: As :meth:`classes_named`.
        """
        if isinstance(shape, ClassShape):
            return (shape.class_place,) if shape.is_exact else None
        if isinstance(shape, LibraryShape):
            is_class = shape.path in self.knowledge.library.classes
            return (DefinitionPlace(shape.path),) if is_class else None
        is_tuple = (
            isinstance(shape, InstanceShape)
            and shape.is_exact
            and shape.class_place.qualified_name == "builtins.tuple"
        )
        if not is_tuple or not all(len(one) == 1 for one in shape.arguments):
            return None
        each = [self.classes_meant(next(iter(one))) for one in shape.arguments]
        if any(one is None for one in each):
            return None
        return tuple(place for one in each for place in one)

    # %%% other expressions

    @visit.register
    def visit_lambda(self, node: ast.Lambda) -> Value:
        """
        :param node: A function without a name.
        """
        for default in (*node.args.defaults, *node.args.kw_defaults):
            if default is not None:
                self.evaluate(default)
        return self.defined(node, "<lambda>")

    def defined(self, node: ast.AST, name: str) -> Value:
        """
        :param node: A function or lambda.
        :param name: Its name.
        :return: The function itself.
        """
        module = self.unit.reader.module
        place = DefinitionPlace(
            self.context.member_path(name).qualified_name(module.path.name),
            module.file,
        )
        key = UnitKey(place, node.lineno, node.col_offset)
        if key not in self.knowledge.units:
            return Value.unknown(OpenReason.UNKNOWN_NAME)
        return Value.of(FunctionShape(key))

    @visit.register
    def visit_assigning(self, node: ast.NamedExpr) -> Value:
        """
        :param node: An expression whose value also gets a name.
        """
        value = self.evaluate(node.value)
        self.bind(node.target, value)
        return value

    @visit.register
    def visit_await(self, node: ast.Await) -> Value:
        """
        :param node: An expression waiting for a result.
        """
        return self.wait_for(self.evaluate(node.value), node)

    @visit.register
    def visit_yield(self, node: ast.Yield) -> Value:
        """
        :param node: An expression giving an item to the caller.
        """
        given = Value.of(NONE_TYPE) if node.value is None else self.evaluate(node.value)
        self.give(given)
        self.may_catch_at_yield |= any(guard.may_catch for guard in self.guards)
        if DecoratorMeaning.CONTEXT_MANAGER in self.unit.decorated_as:
            self.leave_open(
                OpenReason.THROWN_IN,
                node,
                aspects=frozenset((Aspect.RAISES,)),
                may_call_back=False,
            )
        return Value.unknown(OpenReason.UNKNOWN_CLASS)

    @visit.register
    def visit_yield_from(self, node: ast.YieldFrom) -> Value:
        """
        :param node: An expression giving all items of another to the caller.
        """
        inner = self.evaluate(node.value)
        self.give(self.iterate(inner, node))
        self.may_catch_at_yield |= any(guard.may_catch for guard in self.guards) or any(
            not isinstance(shape, SuspendedShape) or self.catches_at_yield(shape.unit)
            for shape in inner.shapes
        )
        return Value.unknown(OpenReason.UNKNOWN_CLASS)

    def give(self, value: Value) -> None:
        """
        Record what the unit yields.

        :param value: What it yields.
        """
        if self.path.is_reached:
            self.yielded = self.yielded.joined(value.decided_by(self.path.deciding))

    # %%% assigning

    def bind(self, target: ast.expr, value: Value) -> None:
        """
        Follow an assignment.

        :param target: What is assigned to.
        :param value: What it is assigned.
        """
        if isinstance(target, ast.Name):
            self.bind_name(target.id, value, target)
        elif isinstance(target, ast.Attribute):
            holder = self.evaluate(target.value)
            self.assign_attribute(holder, target.attr, value, target)
        elif isinstance(target, ast.Subscript):
            self.assign_item(target, value)
        elif isinstance(target, ast.Starred):
            self.bind(
                target.value,
                self.collection("list", target, [value], (value.shapes,)),
            )
        elif isinstance(target, (ast.Tuple, ast.List)):
            self.unpack(target, value)

    def unpack(self, target: ast.Tuple | ast.List, value: Value) -> None:
        """
        Follow the assignment of a collection's elements to several targets.

        :param target: The targets.
        :param value: The collection.
        """
        shapes = [
            shape
            for shape in value.shapes
            if isinstance(shape, InstanceShape)
            and shape.class_place.qualified_name == "builtins.tuple"
            and len(shape.arguments) == len(target.elts)
        ]
        is_plain = len(shapes) == len(value.shapes) and not any(
            isinstance(one, ast.Starred) for one in target.elts
        )
        if is_plain and shapes:
            for position, one in enumerate(target.elts):
                held = frozenset().union(
                    *(shape.arguments[position] for shape in shapes)
                )
                self.bind(one, self.held_value(value, ELEMENT, held))
            return
        self.note_possible_raise("builtins.ValueError", target)
        has_rest = any(isinstance(one, ast.Starred) for one in target.elts)
        item = self.iterate(
            value, target, ArgumentUse.COLLECT if has_rest else ArgumentUse.ITERATE
        )
        for one in target.elts:
            self.bind(one, item)

    def assign_item(self, target: ast.Subscript, value: Value) -> None:
        """
        Follow the assignment or deletion of an item.

        :param target: The item.
        :param value: What it is assigned, nothing when it is deleted.
        """
        holder = self.evaluate(target.value)
        index = self.evaluate(target.slice)
        name = "__setitem__" if value.is_reached else "__delitem__"
        self.note_used_as_value(value)
        given = (index, value) if value.is_reached else (index,)
        for shape in self.each_way(
            list(self.exact_shapes(holder)) or holder.ordered_shapes
        ):
            one = self.instance(shape, holder)
            has_code = isinstance(shape, InstanceShape) and (
                shape.class_place in self.knowledge.classes.entries
                or shape.class_place.qualified_name == "os.environ"
            )
            if has_code:
                done = self.operate(one, (name,), CallArguments(given), target)
                if done is not None:
                    continue
            elif isinstance(shape, ArgumentShape):
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
                self.defer(shape, holder, ArgumentUse.OPERATOR, target, (name,))
            elif not isinstance(shape, InstanceShape) or self.is_open(shape):
                self.assume(Assumption.OPERATIONS_ARE_PLAIN)
            elif isinstance(shape, InstanceShape):
                self.defer(shape, holder, ArgumentUse.OPERATOR, target, (name,))
                self.call_in_subclasses(shape, one, name, CallArguments(given), target)
            if isinstance(shape, InstanceShape) and (
                self.is_handled_by_collection(shape, (name,))
                or not has_code
                and not self.is_open(shape)
            ):
                self.look_up(shape, index, target.slice)
                if isinstance(target.slice, ast.Slice) and value.is_reached:
                    self.iterate(value, target, ArgumentUse.COLLECT)
            if not value.is_reached or isinstance(target.slice, ast.Slice):
                self.note_possible_raise(
                    "builtins.ValueError"
                    if isinstance(target.slice, ast.Slice)
                    else "builtins.LookupError",
                    target,
                )
            elif not (isinstance(shape, InstanceShape) and self.is_mapping(shape)):
                self.note_possible_raise("builtins.IndexError", target)
            self.note_change(one, target)
        self.keep_in_collection(value, target)
        self.put(holder.references, ELEMENT, value)
        self.put(holder.references, ELEMENT, index)

    def bind_name(self, name: str, value: Value, node: ast.AST) -> None:
        """
        Follow the assignment of a name.

        :param name: The name.
        :param value: What it is assigned.
        :param node: The step assigning it.
        """
        if not self.path.is_reached:
            return
        value = value.decided_by(self.path.deciding)
        module = DefinitionPlace(
            self.unit.reader.module.path.name, self.unit.reader.module.file
        )
        if self.class_bodies:
            place = self.class_bodies[-1].place
            self.bind_in_module(self.member_place(place, name), value)
            self.knowledge.add(AttributeTopic(name, place), value)
        elif name in self.unit.global_names:
            place = self.member_place(module, name)
            self.note(VariableChange(ModuleValueOrigin(place)), node)
            self.bind_in_module(place, value)
            return
        elif name in self.unit.nonlocal_names:
            owner = self.knowledge.owner_of(self.unit, name)
            if owner is not None:
                self.note(VariableChange(EnclosingVariableOrigin(owner, name)), node)
                self.knowledge.add(VariableTopic(owner, name), value)
            return
        elif isinstance(self.unit.node, ast.Module):
            self.bind_in_module(self.member_place(module, name), value)
        elif name in self.unit.local_names and (
            self.unit.key in self.knowledge.enclosing_units
        ):
            self.knowledge.add(
                VariableTopic(self.unit.key, name), replace(value, sources=frozenset())
            )
        self.path.variables[name] = value
        for block in self.tried_blocks:
            known = block.assigned.get(name)
            block.assigned[name] = value if known is None else known.joined(value)

    def bind_in_module(self, place: DefinitionPlace, value: Value) -> None:
        """
        Tell every unit what a module or class body binds a name to.

        :param place: The name's place.
        :param value: What it is assigned.
        """
        known_as = replace(
            value,
            references=frozenset(
                self.first_names.get(reference, reference)
                for reference in value.references
            ),
            sources=(
                frozenset() if isinstance(self.unit.node, ast.Module) else value.sources
            ),
        )
        self.knowledge.add(ModuleValueTopic(place), known_as)
        for reference in value.references:
            if isinstance(reference.origin, CreatedOrigin):
                self.first_names.setdefault(
                    reference, ObjectReference(ModuleValueOrigin(place))
                )

    def annotated_shapes(self, annotation: ast.expr, context: ReadingContext) -> Shapes:
        """
        :param annotation: An annotation.
        :param context: The place it is.
        :return: What a value so annotated may be.
        """
        return TypeReading(
            self.unit.reader,
            context,
            self.knowledge.classes,
            self.unit.class_place,
        ).shapes(annotation)
