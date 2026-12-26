"""
The definitions a call may reach: a resolution reads from the call's syntax what it
reaches its callee through, as a target that knows which definitions that may be.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from enum import Enum, auto

from krrood.patterns.dataclass_instance_enumeration import DataclassInstanceEnum

from basstler.review_triage.definitions import (
    ClassDefinition,
    Definition,
    DefinitionIndex,
    FunctionDefinition,
    ReceiverName,
)
from basstler.review_triage.name_scopes import (
    AssignedValue,
    Comprehension,
    DeclaredType,
    DefinitionReference,
    ImportedDefinition,
    IteratedElement,
    LocalDefinition,
    NameBinding,
    NameScope,
)
from basstler.review_triage.python_source import (
    AnnotatedType,
    AnnotationName,
    ContainerKind,
    PythonSource,
    SequenceClass,
)
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.signatures import (
    Signature,
    SignaturePreservingDecorator,
    SignatureReader,
)


@dataclass(frozen=True, kw_only=True)
class IteratingFunction:
    """
    A builtin function iterating over its first argument.
    """

    function_name: str
    """
    The function's name.
    """

    container_class: SequenceClass | None
    """
    The class of the container it returns the elements in, ``None`` for a function
    returning one element.
    """


class IteratingBuiltin(IteratingFunction, DataclassInstanceEnum):
    """
    The builtin functions whose result the elements of their first argument declare.
    """

    NEXT = IteratingFunction(function_name="next", container_class=None)
    """
    Returns the next element of an iterator.
    """

    LIST = IteratingFunction(function_name="list", container_class=SequenceClass.LIST)
    """
    Returns the elements in a list.
    """

    SORTED = IteratingFunction(
        function_name="sorted", container_class=SequenceClass.LIST
    )
    """
    Returns the elements sorted, in a list.
    """

    TUPLE = IteratingFunction(
        function_name="tuple", container_class=SequenceClass.TUPLE
    )
    """
    Returns the elements in a tuple.
    """

    SET = IteratingFunction(function_name="set", container_class=SequenceClass.SET)
    """
    Returns the elements in a set.
    """

    FROZENSET = IteratingFunction(
        function_name="frozenset", container_class=SequenceClass.FROZENSET
    )
    """
    Returns the elements in a frozenset.
    """

    ITERATOR = IteratingFunction(
        function_name="iter", container_class=SequenceClass.ITERATOR
    )
    """
    Returns an iterator over the elements.
    """

    REVERSED = IteratingFunction(
        function_name="reversed", container_class=SequenceClass.ITERATOR
    )
    """
    Returns an iterator over the elements, last first.
    """


# %% where a call is made


@dataclass(frozen=True, kw_only=True)
class CallScope:
    """
    What the code around a call tells about the names it uses.
    """

    enclosing_class: str | None = None
    """
    The name of the innermost class whose body holds the call.
    """

    parameter_types: dict[str, str] = field(default_factory=dict)
    """
    The class each parameter of the innermost enclosing function is annotated with,
    for the parameters the function never assigns to.
    """

    name_scopes: tuple[NameScope, ...] = ()
    """
    The scopes enclosing the call, the module's first and the innermost last.
    """

    imports: NameScope = field(default_factory=NameScope)
    """
    The names the imports of the file holding the call bind, wherever they are.
    """

    file_definitions: DefinitionIndex = field(default_factory=DefinitionIndex)
    """
    The definitions of the base version of the file holding the call.
    """

    module: PythonSource | None = None
    """
    The base version of the file holding the call, ``None`` when unknown.
    """


# %% targets


class CallTarget(ABC):
    """
    What one call reaches its callee through, and so the definitions it may reach.
    """

    @abstractmethod
    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        """
        :param reader: Reads the base commit's signatures.
        :return: The signature of each definition the call may reach, ``None`` for
            one that cannot be read.
        """

    @abstractmethod
    def in_base(self, *, renames: RenameMap) -> CallTarget:
        """
        :param renames: The renames the pull request makes throughout.
        :return: This target with every name the base commit spells differently.
        """

    def looked_up_names(self) -> frozenset[str]:
        """
        :return: The names whose definitions this target looks up by name, to find
            them together with other calls' in one search.
        """
        return frozenset()

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :param reader: Reads the base commit's signatures.
        :return: Whether every definition of the callee's name may be reached, for want
            of knowing which class it belongs to.
        """
        return False


@dataclass(frozen=True, kw_only=True)
class NamedTarget(CallTarget):
    """
    A callee known by its name alone: every definition of the name may be reached.
    """

    callee: str
    """
    The last name of the called expression.
    """

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        if self.callee.startswith("__"):
            return []
        definitions = reader.definitions.definitions_of(name=self.callee)
        return [
            reader.signature_of(definition=definition) for definition in definitions
        ]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(self, callee=renames.original_identifier(identifier=self.callee))

    def looked_up_names(self) -> frozenset[str]:
        """
        :meth:`CallTarget.looked_up_names`: the callee's name.
        """
        return frozenset({self.callee})

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :meth:`CallTarget.known_by_name_only`: always.
        """
        return True


class ClassReach(Enum):
    """
    Which classes related to the receiver's class may define the method a call reaches.
    """

    HIERARCHY = auto()
    """
    The class, the classes it inherits from and those inheriting from it: the
    receiver is an instance of the class or of a subclass.
    """

    ANCESTORS = auto()
    """
    Only the classes it, or a subclass, inherits from: the receiver is ``super()``.
    """


@dataclass(frozen=True, kw_only=True)
class MethodTarget(CallTarget):
    """
    A method of an object of a known class, or of a subclass of it.
    """

    callee: str
    """
    The method's name.
    """

    class_name: str
    """
    The name of the receiver's class.
    """

    reach: ClassReach = ClassReach.HIERARCHY
    """
    Which related classes may define the method reached.
    """

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        index = reader.definitions
        if not index.reads_hierarchy_of(name=self.class_name):
            return [None]
        lower = [
            *index.classes_named(name=self.class_name),
            *index.subclasses_of(name=self.class_name),
        ]
        upper = index.ancestors_of(classes=lower)
        classes = [*lower, *upper]
        if self.reach is ClassReach.ANCESTORS:
            classes = [definition for definition in upper if definition not in lower]
        return [
            reader.method_signature(definition=definition, name=self.callee)
            for definition in classes
            if reader.defines(definition=definition, name=self.callee)
        ]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            class_name=renames.original_identifier(identifier=self.class_name),
        )


@dataclass(frozen=True, kw_only=True)
class ClassTarget(CallTarget):
    """
    A class of a known name, or a subclass of it, called to make an instance.
    """

    class_name: str
    """
    The class's name.
    """

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        index = reader.definitions
        if not index.reads_hierarchy_of(name=self.class_name):
            return [None]
        classes: list[ClassDefinition] = [
            *index.classes_named(name=self.class_name),
            *index.subclasses_of(name=self.class_name),
        ]
        return [reader.signature_of(definition=definition) for definition in classes]

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self, class_name=renames.original_identifier(identifier=self.class_name)
        )


@dataclass(frozen=True, kw_only=True)
class AttributeMethodTarget(CallTarget):
    """
    A method of an attribute of ``self``: of the class the enclosing class declares it
    to hold, or found by name when no class is declared.
    """

    callee: str
    """
    The method's name.
    """

    owner_class: str
    """
    The name of the class whose instance holds the attribute.
    """

    attribute: str
    """
    The attribute's name.
    """

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        declared = reader.attribute_class(
            class_name=self.owner_class, attribute=self.attribute
        )
        if declared is None:
            return NamedTarget(callee=self.callee).reachable_signatures(reader=reader)
        return MethodTarget(
            callee=self.callee, class_name=declared
        ).reachable_signatures(reader=reader)

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            owner_class=renames.original_identifier(identifier=self.owner_class),
            attribute=renames.original_identifier(identifier=self.attribute),
        )

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :meth:`CallTarget.known_by_name_only`: when no class is declared for the
        attribute.
        """
        return (
            reader.attribute_class(
                class_name=self.owner_class, attribute=self.attribute
            )
            is None
        )


@dataclass(frozen=True, kw_only=True)
class InferredMethodTarget(CallTarget):
    """
    A method of a receiver whose class an inference finds, found by name when it finds
    none or the base commit defines no class of that name.
    """

    callee: str
    """
    The method's name.
    """

    receiver: ast.expr
    """
    The expression the method is called on, in the base version.
    """

    scope: CallScope
    """
    What the code around the call tells about the names it uses.
    """

    inference: ReceiverInference
    """
    Finds the receiver's class.
    """

    renames: RenameMap = RenameMap()
    """
    The renames from the names the receiver is spelled with to the base commit's.
    """

    def receiver_class(self, *, reader: SignatureReader) -> str | None:
        """
        :param reader: Reads the base commit's signatures.
        :return: The base commit's name of the receiver's class, ``None`` when it is
            not found or the base commit defines no class of that name.
        """
        found = self.inference.receiver_class(
            receiver=self.receiver,
            scope=self.scope,
            reader=reader,
            renames=self.renames,
        )
        if found is None or not reader.definitions.classes_named(name=found):
            return None
        return found

    def reachable_signatures(
        self, *, reader: SignatureReader
    ) -> list[Signature | None]:
        owner = self.receiver_class(reader=reader)
        if owner is None:
            return NamedTarget(callee=self.callee).reachable_signatures(reader=reader)
        return MethodTarget(callee=self.callee, class_name=owner).reachable_signatures(
            reader=reader
        )

    def in_base(self, *, renames: RenameMap) -> CallTarget:
        return replace(
            self,
            callee=renames.original_identifier(identifier=self.callee),
            renames=renames,
        )

    def looked_up_names(self) -> frozenset[str]:
        """
        :meth:`CallTarget.looked_up_names`: the method's name, for finding it by name.
        """
        return frozenset({self.callee})

    def known_by_name_only(self, *, reader: SignatureReader) -> bool:
        """
        :meth:`CallTarget.known_by_name_only`: when the receiver's class is not found.
        """
        return self.receiver_class(reader=reader) is None


# %% receiver classes


class ReceiverInference(ABC):
    """
    Finds the class of the object a method is called on.
    """

    @abstractmethod
    def receiver_class(
        self,
        *,
        receiver: ast.expr,
        scope: CallScope,
        reader: SignatureReader,
        renames: RenameMap,
    ) -> str | None:
        """
        :param receiver: The expression a method is called on, in the base version.
        :param scope: What the code around the call tells about the names it uses.
        :param reader: Reads the base commit's definitions.
        :param renames: The renames from the names the receiver is spelled with to the
            base commit's.
        :return: The base commit's name of the class the receiver is an instance of,
            or of a subclass of, ``None`` when not found.
        """


@dataclass(frozen=True, kw_only=True)
class AnnotationInference(ReceiverInference):
    """
    Follows the receiver through the bindings of the names it uses, the classes and
    functions it calls, the containers it iterates over and the annotations of the
    parameters, attributes and returns it reaches.
    """

    def receiver_class(
        self,
        *,
        receiver: ast.expr,
        scope: CallScope,
        reader: SignatureReader,
        renames: RenameMap,
    ) -> str | None:
        found = ReceiverWalk(scope=scope, reader=reader, renames=renames).type_of(
            expression=receiver, followed=frozenset()
        )
        if found is None or found.class_name == AnnotationName.CLASS_OBJECT:
            return None
        return found.class_name


@dataclass(frozen=True, kw_only=True)
class ReceiverWalk:
    """
    One search of :class:`AnnotationInference` for what the expressions of one scope
    are, every name being followed through all of its bindings.
    """

    scope: CallScope
    """
    What the code around the expressions tells about the names they use.
    """

    reader: SignatureReader
    """
    Reads the base commit's definitions.
    """

    renames: RenameMap
    """
    The renames from the names the expressions are spelled with to the base commit's.
    """

    def type_of(
        self, *, expression: ast.expr, followed: frozenset[NameBinding]
    ) -> AnnotatedType | None:
        """
        :param expression: An expression in the scope.
        :param followed: The bindings whose values the search is inside of.
        :return: What its value is, the classes named as the base commit names them,
            ``None`` when not found.
        """
        if isinstance(expression, ast.Name):
            return self.name_type(name=expression.id, followed=followed)
        if isinstance(expression, ast.Call):
            return self.returned_type(call=expression, followed=followed)
        if isinstance(expression, ast.Attribute):
            owner = self.type_of(expression=expression.value, followed=followed)
            if owner is None or owner.arguments:
                return None
            return self.reader.attribute_type(
                class_name=owner.class_name,
                attribute=self.renames.original_identifier(identifier=expression.attr),
            )
        if isinstance(expression, ast.Subscript):
            return self.indexed_type(subscript=expression, followed=followed)
        comprehension = Comprehension.from_node(node=expression)
        if (
            comprehension is not None
            and comprehension.result_class in ContainerKind.SEQUENCE.class_names
        ):
            walk = self.within(scope=NameScope.opened_by(node=expression))
            return AnnotatedType(
                class_name=comprehension.result_class,
                arguments=(walk.type_of(expression=expression.elt, followed=followed),),
            )
        if isinstance(expression, ast.IfExp):
            return self.agreed_type(
                found=(
                    self.type_of(expression=branch, followed=followed)
                    for branch in (expression.body, expression.orelse)
                )
            )
        return None

    def within(self, *, scope: NameScope) -> ReceiverWalk:
        """
        :param scope: A scope nested in the innermost one, such as a comprehension's.
        :return: This search for the expressions of that scope.
        """
        nested = replace(self.scope, name_scopes=(*self.scope.name_scopes, scope))
        return replace(self, scope=nested)

    @staticmethod
    def agreed_type(
        *,
        found: Iterable[AnnotatedType | None],
    ) -> AnnotatedType | None:
        """
        :param found: What each of the values an expression may have is.
        :return: What all of them are, ``None`` when they disagree or one is not found.
        """
        distinct = set(found)
        if len(distinct) != 1:
            return None
        return distinct.pop()

    # %%% names

    def visible_bindings(self, *, name: str) -> tuple[NameBinding, ...] | None:
        """
        :param name: A name the innermost scope uses.
        :return: Every binding of it in the scope it is found in, with every import of
            it in the file, whose scope is not known; empty for a name nothing binds,
            a builtin, and ``None`` when the scopes are unknown.
        """
        scopes = self.scope.name_scopes
        if not scopes:
            return None
        imports = self.scope.imports
        imported = imports.bindings.get(name, ())
        for depth, scope in enumerate(reversed(scopes)):
            if scope.class_body and depth > 0:
                continue
            if name in scope.bindings:
                return scope.bindings[name] + imported
        if not imported and imports.imports_everything:
            return (ImportedDefinition(defined_name=name),)
        return imported

    def name_type(
        self, *, name: str, followed: frozenset[NameBinding]
    ) -> AnnotatedType | None:
        """
        :param name: A name the innermost scope uses.
        :param followed: The bindings whose values the search is inside of.
        :return: What the value it refers to is.
        """
        if name == ReceiverName.INSTANCE and self.scope.enclosing_class is not None:
            return AnnotatedType(
                class_name=self.renames.original_identifier(
                    identifier=self.scope.enclosing_class
                )
            )
        bindings = self.visible_bindings(name=name)
        if not bindings or followed & set(bindings):
            return None
        return self.agreed_type(
            found=(
                self.binding_type(binding=binding, followed=followed | {binding})
                for binding in bindings
            )
        )

    def binding_type(
        self, *, binding: NameBinding, followed: frozenset[NameBinding]
    ) -> AnnotatedType | None:
        """
        :param binding: A binding of a name.
        :param followed: The bindings whose values the search is inside of, this one
            included.
        :return: What the value it gives the name is.
        """
        if isinstance(binding, AssignedValue):
            return self.type_of(expression=binding.value, followed=followed)
        if isinstance(binding, IteratedElement):
            iterated = self.type_of(expression=binding.iterable, followed=followed)
            return self.element_type(iterated=iterated)
        if isinstance(binding, DeclaredType):
            declared = AnnotatedType.from_annotation(annotation=binding.annotation)
            return None if declared is None else declared.in_base(renames=self.renames)
        if isinstance(binding, DefinitionReference):
            definitions = self.referenced_definitions(binding=binding)
            if not definitions or not all(
                isinstance(definition, ClassDefinition) for definition in definitions
            ):
                return None
            name = definitions[0].name
            return AnnotatedType(
                class_name=AnnotationName.CLASS_OBJECT,
                arguments=(AnnotatedType(class_name=name),),
            )
        return None

    def referenced_definitions(
        self, *, binding: DefinitionReference
    ) -> tuple[Definition, ...]:
        """
        :param binding: A binding of a name to a definition.
        :return: Every definition the name may refer to: those of the file for a
            ``class`` or ``def`` statement, those of the commit otherwise.
        """
        name = self.renames.original_identifier(identifier=binding.defined_name)
        index = self.reader.definitions
        if isinstance(binding, LocalDefinition):
            index = self.scope.file_definitions
        return index.definitions_of(name=name)

    # %%% containers

    def standard_container(
        self, *, value: AnnotatedType | None
    ) -> AnnotatedType | None:
        """
        :param value: What a value is.
        :return: It when it is a standard container declaring what it holds, and the
            base commit defines no class of its name, ``None`` otherwise.
        """
        if value is None or value.container_kind is None:
            return None
        if self.reader.definitions.classes_named(name=value.class_name):
            return None
        return value

    def element_type(self, *, iterated: AnnotatedType | None) -> AnnotatedType | None:
        """
        :param iterated: What a value iterated over is.
        :return: What each element it gives is.
        """
        container = self.standard_container(value=iterated)
        return None if container is None else container.element

    def indexed_type(
        self, *, subscript: ast.Subscript, followed: frozenset[NameBinding]
    ) -> AnnotatedType | None:
        """
        :param subscript: An indexing or slicing in the scope.
        :param followed: The bindings whose values the search is inside of.
        :return: What it gives.
        """
        container = self.standard_container(
            value=self.type_of(expression=subscript.value, followed=followed)
        )
        if container is None:
            return None
        if not isinstance(subscript.slice, ast.Slice):
            return container.item
        if container.container_kind is ContainerKind.SEQUENCE:
            return container
        return None

    # %%% calls

    def returned_type(
        self, *, call: ast.Call, followed: frozenset[NameBinding]
    ) -> AnnotatedType | None:
        """
        :param call: A call in the scope.
        :param followed: The bindings whose values the search is inside of.
        :return: What the value it returns is.
        """
        function = call.func
        if isinstance(function, ast.Attribute):
            owner = self.type_of(expression=function.value, followed=followed)
            if owner is None:
                return None
            method = self.renames.original_identifier(identifier=function.attr)
            return self.method_result(owner=owner, method=method, call=call)
        if isinstance(function, ast.Name):
            bindings = self.visible_bindings(name=function.id)
            if bindings == ():
                return self.builtin_result(
                    name=function.id, call=call, followed=followed
                )
            functions = self.referenced_functions(bindings=bindings)
            if functions:
                return self.agreed_type(
                    found=(
                        self.function_return(function=called, call=call, receiver=None)
                        for called in functions
                    )
                )
        callee = self.type_of(expression=function, followed=followed)
        if callee is None or callee.class_name != AnnotationName.CLASS_OBJECT:
            return None
        return callee.arguments[0]

    def referenced_functions(
        self, *, bindings: tuple[NameBinding, ...] | None
    ) -> list[FunctionDefinition]:
        """
        :param bindings: The bindings of a called name.
        :return: The functions the name refers to, empty when it may refer to
            anything else.
        """
        if bindings is None or len(bindings) != 1:
            return []
        binding = bindings[0]
        if not isinstance(binding, DefinitionReference):
            return []
        candidates = [
            definition
            for definition in self.referenced_definitions(binding=binding)
            if isinstance(definition, ClassDefinition) or definition.owner is None
        ]
        functions = [
            definition
            for definition in candidates
            if isinstance(definition, FunctionDefinition)
        ]
        return functions if len(functions) == len(candidates) else []

    def builtin_result(
        self, *, name: str, call: ast.Call, followed: frozenset[NameBinding]
    ) -> AnnotatedType | None:
        """
        :param name: The builtin function called.
        :param call: The call.
        :param followed: The bindings whose values the search is inside of.
        :return: What it returns: the next element for ``next``, a container of the
            elements for the builtins collecting them.
        """
        if not call.args:
            return None
        element = self.element_type(
            iterated=self.type_of(expression=call.args[0], followed=followed)
        )
        builtin = next(
            (builtin for builtin in IteratingBuiltin if builtin.function_name == name),
            None,
        )
        if builtin is None:
            return None
        if builtin.container_class is None:
            return element
        return AnnotatedType(class_name=builtin.container_class, arguments=(element,))

    def method_result(
        self, *, owner: AnnotatedType, method: str, call: ast.Call
    ) -> AnnotatedType | None:
        """
        :param owner: What the receiver of a method call is.
        :param method: The base commit's name of the method.
        :param call: The call.
        :return: What the method returns.
        """
        container = self.standard_container(value=owner)
        if container is not None:
            return container.method_result(method=method)
        receiver = owner
        if owner.class_name == AnnotationName.CLASS_OBJECT:
            receiver = owner.arguments[0] if len(owner.arguments) == 1 else None
        index = self.reader.definitions
        if receiver is None or not index.reads_hierarchy_of(name=receiver.class_name):
            return None
        classes = list(index.classes_named(name=receiver.class_name))
        methods = [
            found
            for definition in [*classes, *index.ancestors_of(classes=classes)]
            if (found := definition.method(name=method)) is not None
        ]
        if not methods:
            return None
        return self.agreed_type(
            found=(
                self.function_return(
                    function=found,
                    call=call,
                    receiver=AnnotatedType(class_name=receiver.class_name),
                )
                for found in methods
            )
        )

    def function_return(
        self,
        *,
        function: FunctionDefinition,
        call: ast.Call,
        receiver: AnnotatedType | None,
    ) -> AnnotatedType | None:
        """
        :param function: A function the call may reach.
        :param call: The call.
        :param receiver: What the method's receiver is, ``None`` for a function.
        :return: What it returns for the call's arguments.
        """
        parameter = function.class_argument_parameter
        if parameter is None:
            if function.return_type == AnnotatedType(class_name=AnnotationName.SELF):
                return receiver
            return function.return_type
        argument = next(
            (
                keyword.value
                for keyword in call.keywords
                if keyword.arg is not None
                and self.renames.original_identifier(identifier=keyword.arg)
                == parameter
            ),
            None,
        )
        bound = (
            function.owner is not None
            and SignaturePreservingDecorator.STATIC_METHOD not in function.decorators
        )
        if argument is None and parameter in function.parameters:
            position = function.parameters.index(parameter) - int(bound)
            if 0 <= position < len(call.args):
                argument = call.args[position]
        if not isinstance(argument, (ast.Name, ast.Attribute)):
            return None
        name = self.renames.original_identifier(
            identifier=PythonSource.referenced_name(expression=argument)
        )
        if not self.reader.definitions.classes_named(name=name):
            return None
        return AnnotatedType(class_name=name)


# %% resolutions


class CalleeResolution(ABC):
    """
    Recognises one way a call reaches its callee.
    """

    @abstractmethod
    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        """
        :param function: The called expression of a call.
        :param scope: What the code around the call tells.
        :return: What the call reaches its callee through, ``None`` when it does not
            reach it this way.
        """


@dataclass(frozen=True, kw_only=True)
class OwnClass(CalleeResolution):
    """
    ``cls(...)``: the enclosing class or one inheriting from it.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if not (isinstance(function, ast.Name) and function.id == ReceiverName.CLASS):
            return None
        if scope.enclosing_class is None:
            return None
        return ClassTarget(class_name=scope.enclosing_class)


@dataclass(frozen=True, kw_only=True)
class InstanceMethod(CalleeResolution):
    """
    ``self.method(...)`` or ``cls.method(...)``: a method of the enclosing class's
    hierarchy.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if not (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id in (ReceiverName.INSTANCE, ReceiverName.CLASS)
            and scope.enclosing_class is not None
        ):
            return None
        return MethodTarget(callee=function.attr, class_name=scope.enclosing_class)


@dataclass(frozen=True, kw_only=True)
class ParentMethod(CalleeResolution):
    """
    ``super().method(...)``: a method of a class the enclosing class inherits from.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if not (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Call)
            and isinstance(function.value.func, ast.Name)
            and function.value.func.id == ReceiverName.PARENT
            and not function.value.args
            and scope.enclosing_class is not None
        ):
            return None
        return MethodTarget(
            callee=function.attr,
            class_name=scope.enclosing_class,
            reach=ClassReach.ANCESTORS,
        )


@dataclass(frozen=True, kw_only=True)
class AttributeMethod(CalleeResolution):
    """
    ``self.attribute.method(...)``: a method of the class the enclosing class declares
    the attribute to hold.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if not (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Attribute)
            and isinstance(function.value.value, ast.Name)
            and function.value.value.id == ReceiverName.INSTANCE
            and scope.enclosing_class is not None
        ):
            return None
        return AttributeMethodTarget(
            callee=function.attr,
            owner_class=scope.enclosing_class,
            attribute=function.value.attr,
        )


@dataclass(frozen=True, kw_only=True)
class ParameterMethod(CalleeResolution):
    """
    ``parameter.method(...)``: a method of the class the enclosing function annotates
    the parameter with.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if not (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id in scope.parameter_types
        ):
            return None
        return MethodTarget(
            callee=function.attr, class_name=scope.parameter_types[function.value.id]
        )


@dataclass(frozen=True, kw_only=True)
class InferredReceiverMethod(CalleeResolution):
    """
    ``receiver.method(...)``: a method of the class an inference finds the receiver to
    be an instance of.
    """

    inference: ReceiverInference = field(default_factory=AnnotationInference)
    """
    Finds the receiver's class.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if not isinstance(function, ast.Attribute):
            return None
        return InferredMethodTarget(
            callee=function.attr,
            receiver=function.value,
            scope=scope,
            inference=self.inference,
        )


@dataclass(frozen=True, kw_only=True)
class NamedCallee(CalleeResolution):
    """
    Any other call: every definition of the called name may be reached.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        if isinstance(function, ast.Name):
            return NamedTarget(callee=function.id)
        if isinstance(function, ast.Attribute):
            return NamedTarget(callee=function.attr)
        return None
