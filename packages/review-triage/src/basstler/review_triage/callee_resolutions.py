"""
Reading from a call's syntax what it reaches its callee through.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod

from krrood.patterns.specificity_ranking import SpecificityRule

from basstler.class_property import classproperty
from basstler.review_triage.call_scope import CallScope
from basstler.review_triage.call_targets import (
    AttributeMethodTarget,
    CallTarget,
    ClassReach,
    ClassTarget,
    InferredMethodTarget,
    MethodTarget,
    NamedTarget,
    UnprovenTarget,
)
from basstler.review_triage.definitions import ReceiverName
from basstler.review_triage.receiver_inference import (
    FirstAnswerInference,
    ReceiverInference,
)

# %% the family of resolutions


class CalleeResolution(SpecificityRule, ABC):
    """
    One way a call reaches its callee; the most specific one applying to a call decides
    what it reaches.
    """

    @classmethod
    @abstractmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        :param function: The called expression of a call.
        :param scope: What the code around the call tells.
        :return: Whether the call reaches its callee this way.
        """

    @classmethod
    @abstractmethod
    def target(cls, *, function: ast.expr, scope: CallScope) -> CallTarget:
        """
        :param function: A called expression this way applies to.
        :param scope: What the code around the call tells.
        :return: What the call reaches its callee through.
        """

    @staticmethod
    def resolved_target(*, function: ast.expr, scope: CallScope) -> CallTarget:
        """
        :param function: The called expression of a call.
        :param scope: What the code around the call tells.
        :return: The target the most specific way applying to the call gives, an
            :class:`UnprovenTarget` when the source does not prove what it calls.
        """
        return CalleeResolution.most_applicable(function=function, scope=scope).target(
            function=function, scope=scope
        )


# %% callees known by at most their name


class UnprovenCallee(CalleeResolution):
    """
    Any call: nothing is known of what it reaches.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        return True

    @classmethod
    def target(cls, *, function: ast.expr, scope: CallScope) -> CallTarget:
        return UnprovenTarget()


class NamedCallee(UnprovenCallee):
    """
    ``function(...)``: every definition of the called name may be reached.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To names and attributes only, unlike :meth:`UnprovenCallee.applies`.
        """
        return isinstance(function, (ast.Name, ast.Attribute))

    @classmethod
    def target(
        cls, *, function: ast.Name | ast.Attribute, scope: CallScope
    ) -> CallTarget:
        """
        The definitions of the name, unlike :meth:`UnprovenCallee.target`.
        """
        name = function.id if isinstance(function, ast.Name) else function.attr
        return NamedTarget(callee=name)


class OwnClass(NamedCallee):
    """
    ``cls(...)``: the enclosing class or one inheriting from it.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To ``cls`` within a class only, unlike :meth:`NamedCallee.applies`.
        """
        return (
            isinstance(function, ast.Name)
            and function.id == ReceiverName.CLASS
            and scope.enclosing_class is not None
        )

    @classmethod
    def target(cls, *, function: ast.Name, scope: CallScope) -> CallTarget:
        """
        The enclosing class, unlike :meth:`NamedCallee.target`.
        """
        return ClassTarget(class_name=scope.enclosing_class)


# %% methods of a receiver


class InferredReceiverMethod(NamedCallee):
    """
    ``receiver.method(...)``: a method of the class an inference finds the receiver to
    be an instance of.
    """

    @classproperty
    def inference(cls) -> ReceiverInference:
        """
        Finds the receiver's class.
        """
        return FirstAnswerInference()

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To attributes only, unlike :meth:`NamedCallee.applies`.
        """
        return isinstance(function, ast.Attribute)

    @classmethod
    def target(cls, *, function: ast.Attribute, scope: CallScope) -> CallTarget:
        """
        The method of the inferred class, unlike :meth:`NamedCallee.target`.
        """
        return InferredMethodTarget(
            callee=function.attr,
            receiver=function.value,
            scope=scope,
            inference=cls.inference,
        )


class InstanceMethod(InferredReceiverMethod):
    """
    ``self.method(...)`` or ``cls.method(...)``: a method of the enclosing class's
    hierarchy.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To attributes of ``self`` and ``cls`` within a class only, unlike
        :meth:`InferredReceiverMethod.applies`.
        """
        return (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id in (ReceiverName.INSTANCE, ReceiverName.CLASS)
            and scope.enclosing_class is not None
        )

    @classmethod
    def target(cls, *, function: ast.Attribute, scope: CallScope) -> CallTarget:
        """
        The method of the enclosing class, unlike :meth:`InferredReceiverMethod.target`.
        """
        return MethodTarget(callee=function.attr, class_name=scope.enclosing_class)


class ParentMethod(InferredReceiverMethod):
    """
    ``super().method(...)``: a method of a class the enclosing class inherits from.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To attributes of ``super()`` within a class only, unlike
        :meth:`InferredReceiverMethod.applies`.
        """
        return (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Call)
            and isinstance(function.value.func, ast.Name)
            and function.value.func.id == ReceiverName.PARENT
            and not function.value.args
            and scope.enclosing_class is not None
        )

    @classmethod
    def target(cls, *, function: ast.Attribute, scope: CallScope) -> CallTarget:
        """
        The method of the classes the enclosing class inherits from, unlike
        :meth:`InferredReceiverMethod.target`.
        """
        return MethodTarget(
            callee=function.attr,
            class_name=scope.enclosing_class,
            reach=ClassReach.ANCESTORS,
        )


class AttributeMethod(InferredReceiverMethod):
    """
    ``self.attribute.method(...)``: a method of the class the enclosing class declares
    the attribute to hold.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To attributes of an attribute of ``self`` within a class only, unlike
        :meth:`InferredReceiverMethod.applies`.
        """
        return (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Attribute)
            and isinstance(function.value.value, ast.Name)
            and function.value.value.id == ReceiverName.INSTANCE
            and scope.enclosing_class is not None
        )

    @classmethod
    def target(cls, *, function: ast.Attribute, scope: CallScope) -> CallTarget:
        """
        The method of the class the attribute is declared to hold, unlike
        :meth:`InferredReceiverMethod.target`.
        """
        return AttributeMethodTarget(
            callee=function.attr,
            owner_class=scope.enclosing_class,
            attribute=function.value.attr,
        )


class ParameterMethod(InferredReceiverMethod):
    """
    ``parameter.method(...)``: a method of the class the enclosing function annotates
    the parameter with.
    """

    @classmethod
    def applies(cls, *, function: ast.expr, scope: CallScope) -> bool:
        """
        To attributes of an annotated parameter that is no receiver of
        :class:`InstanceMethod` only, unlike :meth:`InferredReceiverMethod.applies`.
        """
        return (
            isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id in scope.parameter_types
            and not InstanceMethod.applies(function=function, scope=scope)
        )

    @classmethod
    def target(cls, *, function: ast.Attribute, scope: CallScope) -> CallTarget:
        """
        The method of the annotated class, unlike :meth:`InferredReceiverMethod.target`.
        """
        annotated = scope.parameter_types[function.value.id]
        return MethodTarget(
            callee=function.attr, class_name=scope.defined_class_name(name=annotated)
        )
