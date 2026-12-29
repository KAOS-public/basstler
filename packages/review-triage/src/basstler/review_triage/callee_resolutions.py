"""
Reading from a call's syntax what it reaches its callee through.
"""

from __future__ import annotations

import ast
from abc import abstractmethod
from dataclasses import dataclass, field

from krrood.patterns.interface import Interface

from basstler.review_triage.call_scope import CallScope
from basstler.review_triage.call_targets import (
    AttributeMethodTarget,
    CallTarget,
    ClassReach,
    ClassTarget,
    InferredMethodTarget,
    MethodTarget,
    NamedTarget,
)
from basstler.review_triage.definitions import ReceiverName
from basstler.review_triage.receiver_inference import (
    AnnotationInference,
    ReceiverInference,
)

# %% resolutions


class CalleeResolution(Interface):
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
        annotated = scope.parameter_types[function.value.id]
        return MethodTarget(
            callee=function.attr, class_name=scope.defined_class_name(name=annotated)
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


# %% choosing between them


@dataclass(frozen=True, kw_only=True)
class CalleeResolver:
    """
    Finds what a call reaches its callee through by trying each resolution in turn.
    """

    resolutions: tuple[CalleeResolution, ...] = (
        OwnClass(),
        InstanceMethod(),
        ParentMethod(),
        AttributeMethod(),
        ParameterMethod(),
        InferredReceiverMethod(),
        NamedCallee(),
    )
    """
    The ways a call may reach its callee, the first giving it a target deciding it.
    """

    def target(self, *, function: ast.expr, scope: CallScope) -> CallTarget | None:
        """
        :param function: The called expression of a call.
        :param scope: What the code around the call tells.
        :return: The target of the first resolution giving one, ``None`` when none does.
        """
        return next(
            (
                found
                for resolution in self.resolutions
                if (found := resolution.target(function=function, scope=scope))
                is not None
            ),
            None,
        )
