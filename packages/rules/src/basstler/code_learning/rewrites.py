"""
A rule written as code with holes, before and after.
"""

from __future__ import annotations

import io
import tokenize
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import libcst

from basstler.code_learning.module_names import ImportedName
from basstler.code_learning.rules import LearnedRule, RulePlace, RuleTarget
from basstler.code_learning.shapes import (
    BUILTIN_NAMES,
    NodeField,
    Substitution,
    SyntaxShape,
)
from basstler.code_learning.templates import (
    OTHER_KEYWORDS_HOLE,
    ArgumentList,
    Binding,
    Template,
)
from basstler.code_modification.syntax import CallSyntax, ExpressionSyntax
from basstler.code_rules.fixes import UnfixablePlace

# %% one rewrite


@dataclass(frozen=True, kw_only=True)
class Rewrite:
    """
    Code of one shape, and the code that takes its place.

        >>> rewrite = Rewrite(before="str(PATH)", after="PATH.as_posix()", holes=("PATH",))
        >>> rewrite.rewritten(source="str(root / name)")
        '(root / name).as_posix()'
    """

    before: str
    """
    The code to find; ``*NAME`` with a hole stands for any number of arguments, and
    ``**OTHERS`` for every keyword argument not named.
    """

    after: str
    """
    The code that takes its place.
    """

    holes: tuple[str, ...] = ()
    """
    The names in both that stand for whatever the place holds there.
    """

    imports: tuple[str, ...] = ()
    """
    The import statements that say what the other names in both mean.
    """

    # %% its parts

    @cached_property
    def imported(self) -> tuple[ImportedName, ...]:
        """
        What :attr:`imports` imports.
        """
        return tuple(
            ImportedName.from_statement(source=statement) for statement in self.imports
        )

    @cached_property
    def pattern(self) -> Template:
        """
        The code to find.
        """
        return Template.from_source(
            source=self.before, holes=self.holes, imported=self.imported
        )

    @cached_property
    def result(self) -> Template:
        """
        The code that takes its place.
        """
        return Template.from_source(
            source=self.after, holes=self.holes, imported=self.imported
        )

    @cached_property
    def changes_arguments_only(self) -> bool:
        """
        Whether both are calls of the same thing, so that the call stays as it is laid
        out and passes other arguments.
        """
        return (
            self.pattern.shape.kind is libcst.Call
            and self.result.shape.kind is libcst.Call
            and self.pattern.shape.fields[NodeField.CALLED]
            == self.result.shape.fields[NodeField.CALLED]
        )

    @cached_property
    def wraps_old_code(self) -> bool:
        """
        Whether the new code holds the old.
        """
        return any(
            shape == self.pattern.shape for shape in self.result.shape.descendants()
        )

    @cached_property
    def new_names(self) -> frozenset[str]:
        """
        The names the new code reads that the old code does not, which the module must
        bind.
        """
        return (
            self.result.shape.read_names
            - self.pattern.shape.read_names
            - set(self.holes)
            - BUILTIN_NAMES
        )

    @cached_property
    def needed_imports(self) -> tuple[ImportedName, ...]:
        """
        Those of :attr:`imported` that only the new code needs.
        """
        return tuple(
            sorted(
                (
                    imported
                    for imported in self.imported
                    if imported.bound_name in self.new_names
                ),
                key=lambda imported: (imported.member is not None, imported.statement),
            )
        )

    @cached_property
    def repeated_holes(self) -> frozenset[str]:
        """
        The holes the new code writes more than once.
        """
        return frozenset(
            hole
            for hole in self.holes
            if sum(shape.name == hole for shape in self.result.shape.descendants()) > 1
        )

    @cached_property
    def assumptions(self) -> tuple[str, ...]:
        """
        What the rewrite takes for granted of the code in a hole, which no example can
        show for another place: that it has what the new code newly reads of it.
        """
        return tuple(
            f"{name} has {attribute}"
            for name, attribute in sorted(
                self.attributes_read(template=self.result)
                - self.attributes_read(template=self.pattern)
            )
        )

    def attributes_read(self, *, template: Template) -> set[tuple[str, str]]:
        """
        :return: Each hole of *template* with an attribute the code reads of it.
        """
        return {
            (
                shape.fields[NodeField.VALUE].name,
                shape.fields[NodeField.ATTRIBUTE_NAME].name,
            )
            for shape in template.shape.descendants()
            if shape.kind is libcst.Attribute
            and shape.fields[NodeField.VALUE].name in self.holes
        }

    # %% rewriting

    def rewritten(self, *, source: str) -> str | None:
        """
        :param source: An expression.
        :return: The code taking its place, ``None`` where it has another shape.
        """
        module = libcst.parse_module(source)
        target = RuleTarget.from_module(module=module, path=Path("module.py"))
        applied = RewriteRule(rewrites=(self,)).applied(target=target)
        return applied.module.code if applied.module.code != source else None

    def replacement(self, *, node: libcst.CSTNode, binding: Binding) -> libcst.CSTNode:
        """
        :param node: The code found.
        :param binding: What stands in the holes there.
        :return: The code taking its place.
        """
        substitution = self.substitution(binding=binding)
        if self.changes_arguments_only:
            return self.call_with_arguments(
                call=libcst.ensure_type(node, libcst.Call), substitution=substitution
            )
        built = self.result.shape.built(substitution=substitution)
        if isinstance(node, libcst.BaseExpression) and node.lpar:
            return ExpressionSyntax(expression=built).operand
        if isinstance(built, libcst.BaseExpression) and self.breaks_its_line(
            code=libcst.Module([]).code_for_node(built)
        ):
            return built.with_changes(
                lpar=[libcst.LeftParen()], rpar=[libcst.RightParen()]
            )
        return built

    @staticmethod
    def breaks_its_line(*, code: str) -> bool:
        """
        :param code: An expression.
        :return: Whether it goes on in another line outside any parentheses.
        """
        first_end = next(
            token
            for token in tokenize.generate_tokens(io.StringIO(code).readline)
            if token.type == tokenize.NEWLINE
        )
        return first_end.start[0] < code.count("\n") + 1

    @staticmethod
    def substitution(*, binding: Binding) -> Substitution:
        """
        :return: The code in each hole.
        """
        return Substitution(
            nodes={
                hole: tuple(shape.node for shape in shapes)
                for hole, shapes in binding.values.items()
            }
        )

    def call_with_arguments(
        self, *, call: libcst.Call, substitution: Substitution
    ) -> libcst.Call:
        """
        :param call: The call found.
        :return: The call with the arguments the rewrite changes, the others where they
            were.
        """
        expected = ArgumentList(
            arguments=self.pattern.shape.fields[NodeField.ARGUMENTS]
        )
        wanted = ArgumentList(arguments=self.result.shape.fields[NodeField.ARGUMENTS])
        actual = ArgumentList(
            arguments=SyntaxShape.from_node(node=call).fields[NodeField.ARGUMENTS]
        )
        added = [
            self.argument(shape=argument, substitution=substitution)
            for keyword, argument in wanted.by_keyword.items()
            if keyword not in expected.by_keyword
        ]
        positional = [
            node.with_changes(comma=libcst.MaybeSentinel.DEFAULT)
            for argument in wanted.positional
            for node in argument.built_items(substitution=substitution)
        ]
        if len(positional) == len(actual.positional):
            positional = [
                old.node.with_changes(value=new.value, star=new.star)
                for old, new in zip(actual.positional, positional, strict=True)
            ]
        arguments: list[libcst.Arg] = positional
        for argument in actual.arguments:
            keyword = argument.fields[NodeField.KEYWORD]
            if keyword is None and argument.fields["star"] != "**":
                continue
            if keyword is None or keyword.name not in expected.by_keyword:
                arguments.append(argument.node)
                continue
            if keyword.name in wanted.by_keyword:
                value = self.argument(
                    shape=wanted.by_keyword[keyword.name], substitution=substitution
                ).value
                arguments.append(argument.node.with_changes(value=value))
                continue
            if added:
                new = added.pop(0)
                arguments.append(
                    argument.node.with_changes(keyword=new.keyword, value=new.value)
                )
        changed = call.with_changes(args=arguments)
        for argument in added:
            changed = CallSyntax(call=changed).append_argument(argument=argument)
        return changed

    @staticmethod
    def argument(*, shape: SyntaxShape, substitution: Substitution) -> libcst.Arg:
        """
        :param shape: An argument of the new code.
        :return: Its code.
        """
        built = libcst.ensure_type(shape.built(substitution=substitution), libcst.Arg)
        if built.keyword is None:
            return built
        return CallSyntax.keyword_argument(
            keyword=built.keyword.value, value=built.value
        )

    # %% why a place is left

    def refusal(self, *, binding: Binding, target: RuleTarget) -> str | None:
        """
        :param binding: What stands in the holes at a place with the shape of
            :attr:`before`.
        :return: Why the rewrite must not be made there, ``None`` where it may.
        """
        for hole in sorted(self.repeated_holes):
            if not all(
                ExpressionSyntax(expression=shape.node).is_dotted_name
                or ExpressionSyntax(expression=shape.node).is_constant
                for shape in binding.values[hole]
            ):
                return f"{hole} is code the new code would run twice"
        added = self.added_keywords
        if added and any(
            argument.fields["star"] == "**"
            for argument in binding.values.get(OTHER_KEYWORDS_HOLE, ())
        ):
            return f"it unpacks keywords that may pass {', '.join(sorted(added))}"
        unbound = sorted(
            self.new_names
            - {imported.bound_name for imported in self.imported}
            - target.names.assigned
            - set(target.names.imported)
        )
        if unbound:
            return f"the file does not define {', '.join(unbound)}"
        return None

    @cached_property
    def added_keywords(self) -> frozenset[str]:
        """
        The keywords only the new call passes, where only the arguments change.
        """
        if not self.changes_arguments_only:
            return frozenset()
        before, after = (
            ArgumentList(arguments=template.shape.fields[NodeField.ARGUMENTS])
            for template in (self.pattern, self.result)
        )
        return frozenset(after.by_keyword) - frozenset(before.by_keyword)

    def is_done(self, *, shape: SyntaxShape) -> bool:
        """
        :param shape: Code calling what the rewrite is about.
        :return: Whether it passes a keyword the rewrite would add already.
        """
        return bool(self.added_keywords) and not self.added_keywords.isdisjoint(
            ArgumentList(arguments=shape.fields[NodeField.ARGUMENTS]).by_keyword
        )

    @cached_property
    def is_told_by_its_callee(self) -> bool:
        """
        Whether the old code is a call and what it calls is all the rewrite knows it by,
        or is what it replaces.
        """
        if self.pattern.shape.kind is not libcst.Call:
            return False
        called = self.pattern.with_shape(
            shape=self.pattern.shape.fields[NodeField.CALLED]
        )
        return bool(called.fixed_names) and (
            not self.changes_arguments_only
            or called.fixed_size == self.pattern.fixed_size
        )

    def calls_the_same(self, *, shape: SyntaxShape, target: RuleTarget) -> bool:
        """
        :param shape: Code without the shape of :attr:`before`.
        :return: Whether it calls what the rewrite is about by the same fixed name.
        """
        if not self.is_told_by_its_callee or shape.kind is not libcst.Call:
            return False
        called = self.pattern.with_shape(
            shape=self.pattern.shape.fields[NodeField.CALLED]
        )
        return (
            called.match(shape=shape.fields[NodeField.CALLED], names=target.names)
            is not None
        )


# %% a rule of several


@dataclass(frozen=True, kw_only=True)
class RewriteRule(LearnedRule):
    """
    Rewrites tried in order, the most specific first, the first that fits deciding.
    """

    rewrites: tuple[Rewrite, ...]
    """
    The rewrites.
    """

    def may_apply(self, *, source: str) -> bool:
        """
        :meth:`LearnedRule.may_apply`, told by the names a rewrite fixes.
        """
        return any(
            all(word in source for word in rewrite.pattern.words)
            for rewrite in self.rewrites
        )

    @cached_property
    def kinds(self) -> Mapping[type[libcst.CSTNode], tuple[Rewrite, ...]]:
        """
        The rewrites by the kind of node they change; a name with a dot may stand in the
        code without one, where it is imported so.
        """
        by_kind: dict[type[libcst.CSTNode], list[Rewrite]] = {}
        for rewrite in self.rewrites:
            kinds = {rewrite.pattern.shape.kind}
            if rewrite.pattern.shape.dotted_name is not None:
                kinds = {libcst.Name, libcst.Attribute}
            for kind in kinds:
                by_kind.setdefault(kind, []).append(rewrite)
        return {kind: tuple(rewrites) for kind, rewrites in by_kind.items()}

    def candidates(self, *, target: RuleTarget) -> Iterator[RulePlace | UnfixablePlace]:
        already_right = self.already_right(target=target)
        for shape in target.names.shape.values_and_statements():
            if id(shape) in already_right:
                continue
            for rewrite in self.kinds.get(shape.kind, ()):
                binding = rewrite.pattern.match(shape=shape, names=target.names)
                if binding is None or rewrite.is_done(shape=shape):
                    continue
                yield self.candidate(
                    rewrite=rewrite, shape=shape, binding=binding, target=target
                )
                break
            else:
                yield from self.near_misses(shape=shape, target=target)

    def already_right(self, *, target: RuleTarget) -> frozenset[int]:
        """
        :param target: A module.
        :return: The identities of the shapes in it that are new code, or have the shape
            of old code only as a part of new code, as ``str(x)`` of ``Path(str(x))``.
        """
        done: set[int] = set()
        for shape in target.names.shape.values_and_statements():
            for rewrite in self.rewrites:
                if rewrite.result.shape.kind is not shape.kind:
                    continue
                if rewrite.result.match(shape=shape, names=target.names) is None:
                    continue
                done.add(id(shape))
                done.update(
                    id(inner)
                    for inner in shape.descendants()
                    if rewrite.wraps_old_code
                    and rewrite.pattern.match(shape=inner, names=target.names)
                    is not None
                )
        return frozenset(done)

    def candidate(
        self,
        *,
        rewrite: Rewrite,
        shape: SyntaxShape,
        binding: Binding,
        target: RuleTarget,
    ) -> RulePlace | UnfixablePlace:
        """
        :return: The change *rewrite* makes at *shape*, or why it refuses it.
        """
        location = target.module.positions[shape.node]
        reason = rewrite.refusal(binding=binding, target=target)
        if reason is not None:
            return UnfixablePlace(location=location, reason=reason)
        return RulePlace(
            location=location,
            node=shape.node,
            replacement=rewrite.replacement(node=shape.node, binding=binding),
            imports=rewrite.needed_imports,
            kind=f"{rewrite.before} -> {rewrite.after}",
        )

    def near_misses(
        self, *, shape: SyntaxShape, target: RuleTarget
    ) -> Iterator[UnfixablePlace]:
        """
        :param shape: Code no rewrite fits.
        :return: The code as a place left to a person, where it calls what a rewrite is
            about with arguments no example shows.
        """
        for rewrite in self.rewrites:
            if rewrite.calls_the_same(
                shape=shape, target=target
            ) and not rewrite.is_done(shape=shape):
                yield UnfixablePlace(
                    location=target.module.positions[shape.node],
                    reason="it passes other arguments than the examples show",
                )
                return
