"""
Parameters, defaults, annotations, decorators and bases of matched definitions.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import (
    Action,
    ActionInPlaces,
    Effect,
    Judgement,
    Recognition,
    Transition,
    grouped,
    listed,
    quoted,
)
from semantic_diff.code_base import CodeBase, DefinitionPlace
from semantic_diff.comma_list import CommaList
from semantic_diff.source_file import (
    FUNCTION_NODES,
    CharacterEdit,
    CharacterSpan,
    DefinitionNode,
    SourceFile,
    code_of,
)

ANNOTATION_READERS = (
    "get_type_hints",
    "signature",
    "__annotations__",
    "singledispatch",
)
"""
The words that show a repository reading annotations while it runs.
"""

# %% parameters as written


class ParameterKind(StrEnum):
    """
    How a parameter takes its argument.
    """

    POSITIONAL_ONLY = "positional only"
    """
    By place alone.
    """

    ORDINARY = "ordinary"
    """
    By place or by name.
    """

    POSITIONAL_REST = "rest of the positional"
    """
    Every further argument given by place.
    """

    KEYWORD_ONLY = "keyword only"
    """
    By name alone.
    """

    KEYWORD_REST = "rest of the keywords"
    """
    Every further argument given by name.
    """


class ParameterSign(StrEnum):
    """
    A sign standing among the parameters.
    """

    END_OF_POSITIONAL_ONLY = "/"
    """
    The parameters before it are taken by place alone.
    """

    START_OF_KEYWORD_ONLY = "*"
    """
    The parameters after it are taken by name alone.
    """


@dataclass(frozen=True)
class Parameter:
    """
    A parameter of a function.
    """

    node: ast.arg
    """
    Its name and annotation.
    """

    kind: ParameterKind
    """
    How it takes its argument.
    """

    default: ast.expr | None
    """
    What it is when nothing is passed.
    """

    @property
    def name(self) -> str:
        """
        Its name.
        """
        return self.node.arg


@dataclass(frozen=True)
class Signature:
    """
    The parameters of a function with their places in the file.
    """

    source: SourceFile
    """
    The file.
    """

    node: DefinitionNode
    """
    The function.
    """

    @cached_property
    def parameters(self) -> tuple[Parameter, ...]:
        """
        The parameters in order.
        """
        arguments = self.node.args
        positional = [
            *((one, ParameterKind.POSITIONAL_ONLY) for one in arguments.posonlyargs),
            *((one, ParameterKind.ORDINARY) for one in arguments.args),
        ]
        without = len(positional) - len(arguments.defaults)
        defaults = (*(None for _ in range(without)), *arguments.defaults)
        found = [
            Parameter(one, kind, default)
            for (one, kind), default in zip(positional, defaults, strict=True)
        ]
        if arguments.vararg:
            found.append(
                Parameter(arguments.vararg, ParameterKind.POSITIONAL_REST, None)
            )
        found += [
            Parameter(one, ParameterKind.KEYWORD_ONLY, default)
            for one, default in zip(
                arguments.kwonlyargs, arguments.kw_defaults, strict=True
            )
        ]
        if arguments.kwarg:
            found.append(Parameter(arguments.kwarg, ParameterKind.KEYWORD_REST, None))
        return tuple(found)

    @cached_property
    def by_name(self) -> dict[str, Parameter]:
        """
        The parameters by their names.
        """
        return {one.name: one for one in self.parameters}

    @cached_property
    def written(self) -> CommaList:
        """
        The parameters as written.
        """
        return CommaList.of_parameters(self.source, self.node)

    @cached_property
    def index_by_name(self) -> dict[str, int]:
        """
        The index of each parameter among the written pieces.
        """
        found: dict[str, int] = {}
        for parameter in self.parameters:
            start = self.source.span_of(parameter.node).start
            for index, piece in enumerate(self.written.pieces):
                if piece.start <= start < piece.end:
                    found[parameter.name] = index
        return found

    def text_of(self, name: str) -> str:
        """
        :param name: A parameter's name.
        :return: It as written, on one line.
        """
        return " ".join(self.written.texts[self.index_by_name[name]].split())


@dataclass(frozen=True)
class SignaturePair:
    """
    A matched function in both versions.
    """

    place: DefinitionPlace
    """
    Where the state has it.
    """

    before: Signature
    """
    The state's parameters.
    """

    after: Signature
    """
    The head's parameters.
    """

    @classmethod
    def found(cls, recognition: Recognition) -> Iterator[SignaturePair]:
        """
        :param recognition: The state beside the head.
        :return: Every matched function whose parameters or result differ.
        """
        for pair in recognition.matcher.pairs:
            before = recognition.state.definition(pair.before).node
            after = recognition.head.definition(pair.after).node
            if not isinstance(before, FUNCTION_NODES) or (
                code_of(before.args) == code_of(after.args)
                and [ast.dump(one) for one in (before.returns, after.returns) if one]
                in ([], [ast.dump(before.returns or ast.Pass())] * 2)
            ):
                continue
            yield cls(
                pair.before,
                Signature(recognition.state.files[pair.before.file], before),
                Signature(recognition.head.files[pair.after.file], after),
            )


def signature_at(code: CodeBase, place: DefinitionPlace) -> Signature | None:
    """
    :param code: Some code.
    :param place: A place in it.
    :return: The parameters of the function there, ``None`` when there is none.
    """
    definition = code.definition(place)
    if definition is None or not definition.is_function:
        return None
    return Signature(code.files[place.file], definition.node)


# %% parameters


class ParameterPlace(ValidatedJSONModel):
    """
    Where a function gets a new parameter.
    """

    function: DefinitionPlace
    """
    The function.
    """

    after: str
    """
    The parameter it goes after, empty for the first one of its kind.
    """


class AddParameter(ActionInPlaces):
    """
    A new parameter of some functions.
    """

    name: str
    """
    Its name.
    """

    text: str
    """
    It as written, with annotation and default.
    """

    kind: ParameterKind
    """
    How it takes its argument.
    """

    places: tuple[ParameterPlace, ...]
    """
    The functions.
    """

    @classproperty
    def order(cls) -> int:
        return 50

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        added = []
        for pair in SignaturePair.found(recognition):
            previous = ""
            for parameter in pair.after.parameters:
                if parameter.name in pair.before.by_name:
                    previous = parameter.name
                    continue
                text = pair.after.text_of(parameter.name)
                added.append(
                    (
                        (parameter.name, text, parameter.kind),
                        ParameterPlace(pair.place, previous),
                    )
                )
                break
        for key, places in grouped(added):
            yield cls(*key, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            signature = signature_at(code, place.function)
            edit = self.edit(signature, place.after) if signature else None
            if edit is None:
                return None
            edits.setdefault(place.function.file, []).append(edit)
        return code.edited(edits)

    def edit(self, signature: Signature, after: str) -> CharacterEdit | None:
        """
        :param signature: The parameters of one function.
        :param after: The parameter the new one goes after.
        :return: The edit adding it, ``None`` when it has no place there.
        """
        if self.name in signature.by_name or (after and after not in signature.by_name):
            return None
        written = signature.written
        index = signature.index_by_name[after] + 1 if after else 0
        if self.kind is not ParameterKind.KEYWORD_ONLY:
            return written.insertion(index, self.text)
        kinds = {one.kind for one in signature.parameters}
        has_start = bool(
            kinds & {ParameterKind.KEYWORD_ONLY, ParameterKind.POSITIONAL_REST}
        )
        if not has_start:
            sign = ParameterSign.START_OF_KEYWORD_ONLY
            return written.insertion(index, f"{sign}, {self.text}")
        if ParameterSign.START_OF_KEYWORD_ONLY in written.texts:
            start = written.texts.index(ParameterSign.START_OF_KEYWORD_ONLY)
            index = max(index, start + 1)
        return written.insertion(index, self.text)

    @property
    def sentence(self) -> str:
        functions = listed(quoted(one.function.label) for one in self.places)
        return f"Add parameter {quoted(self.text)} to {functions}"

    def judge(self, transition: Transition) -> Judgement:
        if self.kind in (ParameterKind.POSITIONAL_REST, ParameterKind.KEYWORD_REST):
            return Judgement(
                Effect.CHANGES, "calls that failed before are accepted now"
            )
        for place in self.places:
            node = transition.before.definition(place.function).node
            signature = Signature(
                transition.after.files[place.function.file],
                transition.after.definition(place.function).node,
            )
            parameter = signature.by_name[self.name]
            if parameter.default is None:
                return Judgement(Effect.CHANGES, "every call has to pass it")
            is_last = all(
                one.kind is not ParameterKind.ORDINARY
                for one in signature.parameters[
                    signature.parameters.index(parameter) + 1 :
                ]
            )
            if self.kind is not ParameterKind.KEYWORD_ONLY and not is_last:
                return Judgement(
                    Effect.CHANGES,
                    "arguments passed by place land on another parameter",
                )
            used = {one.id for one in ast.walk(node) if isinstance(one, ast.Name)}
            if (
                self.name in used
                or node.decorator_list
                or node.args.vararg
                or node.args.kwarg
                or not isinstance(parameter.default, ast.Constant)
            ):
                return Judgement(
                    Effect.UNKNOWN,
                    "the body, a decorator or the default may make a difference",
                )
        return Judgement(
            Effect.KEEPS,
            "a call that does not pass it gets the default, and nothing reads the list of "
            "parameters; what the function does with it is not part of this action",
        )


class RemoveParameter(ActionInPlaces):
    """
    A parameter some functions no longer have.
    """

    name: str
    """
    Its name.
    """

    places: tuple[DefinitionPlace, ...]
    """
    The functions.
    """

    @classproperty
    def order(cls) -> int:
        return 51

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        removed = []
        for pair in SignaturePair.found(recognition):
            gone = [
                one.name
                for one in pair.before.parameters
                if one.name not in pair.after.by_name
            ]
            if gone:
                removed.append((gone[0], pair.place))
        for name, functions in grouped(removed):
            yield cls(name, functions)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            signature = signature_at(code, place)
            if signature is None or self.name not in signature.by_name:
                return None
            written = signature.written
            index = signature.index_by_name[self.name]
            kinds = [one.kind for one in signature.parameters]
            sign = ParameterSign.START_OF_KEYWORD_ONLY
            is_last_keyword = (
                signature.by_name[self.name].kind is ParameterKind.KEYWORD_ONLY
                and kinds.count(ParameterKind.KEYWORD_ONLY) == 1
                and sign in written.texts
            )
            if is_last_keyword and len(written.pieces) > index + 1:
                span = CharacterSpan(
                    written.pieces[index - 1].start, written.pieces[index + 1].start
                )
                edit = CharacterEdit(span, "")
            elif is_last_keyword:
                start = (
                    written.pieces[index - 2].end
                    if index > 1
                    else (written.inside.start)
                )
                edit = CharacterEdit(
                    CharacterSpan(start, written.pieces[index].end), ""
                )
            else:
                edit = written.removal(index)
            edits.setdefault(place.file, []).append(edit)
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        functions = listed(quoted(one.label) for one in self.places)
        return f"Remove parameter {quoted(self.name)} from {functions}"

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.CHANGES, "a call that still passes it no longer works")


# %% defaults and annotations


class SignatureEdit(ActionInPlaces):
    """
    One written part of some signatures replaced by another.
    """

    name: str
    """
    The parameter, empty for the function's result.
    """

    before: str
    """
    The part as it was, empty when there was none.
    """

    after: str
    """
    The part as it is, empty when there is none.
    """

    places: tuple[DefinitionPlace, ...]
    """
    The functions.
    """

    @property
    def subject(self) -> str:
        """
        What the sentence calls the parameter or result, with its functions.
        """
        functions = listed(quoted(one.label) for one in self.places)
        return f"{quoted(self.name)} of {functions}" if self.name else functions


class ChangeDefault(SignatureEdit):
    """
    Another default of a parameter.
    """

    @classproperty
    def order(cls) -> int:
        return 52

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        changed = [
            (
                (
                    old.name,
                    pair.before.source.written(old.default) if old.default else "",
                    pair.after.source.written(new.default) if new.default else "",
                ),
                pair.place,
            )
            for pair in SignaturePair.found(recognition)
            for old in pair.before.parameters
            for new in (pair.after.by_name.get(old.name),)
            if new is not None
            and old.kind is new.kind
            and [code_of(one) for one in (old.default, new.default) if one]
            not in ([], [code_of(old.default or ast.Pass())] * 2)
        ]
        for key, functions in grouped(changed):
            yield cls(*key, functions)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            signature = signature_at(code, place)
            parameter = signature.by_name.get(self.name) if signature else None
            if parameter is None or bool(parameter.default) != bool(self.before):
                return None
            source = signature.source
            end = source.span_of(parameter.node).end
            if not self.before:
                sign = " = " if parameter.node.annotation else "="
                edit = CharacterEdit(CharacterSpan(end, end), f"{sign}{self.after}")
            elif self.after:
                edit = CharacterEdit(source.span_of(parameter.default), self.after)
            else:
                last = signature.written.pieces[signature.index_by_name[self.name]].end
                edit = CharacterEdit(CharacterSpan(end, last), "")
            edits.setdefault(place.file, []).append(edit)
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        if not self.before:
            return f"Give {self.subject} the default {quoted(self.after)}"
        if not self.after:
            return f"Take the default {quoted(self.before)} from {self.subject}"
        return (
            f"Change the default of {self.subject} from {quoted(self.before)} to "
            f"{quoted(self.after)}"
        )

    def judge(self, transition: Transition) -> Judgement:
        if not self.before:
            return Judgement(
                Effect.CHANGES, "calls that failed before are accepted now"
            )
        return Judgement(
            Effect.CHANGES, "a call that does not pass it does something else"
        )


class ChangeAnnotation(SignatureEdit):
    """
    Another type written at a parameter or at a function's result.
    """

    @classproperty
    def order(cls) -> int:
        return 53

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        changed = []
        for pair in SignaturePair.found(recognition):
            parts = [
                (
                    one.name,
                    one.node.annotation,
                    pair.after.by_name[one.name].node.annotation,
                )
                for one in pair.before.parameters
                if one.name in pair.after.by_name
            ]
            parts.append(("", pair.before.node.returns, pair.after.node.returns))
            for name, before, after in parts:
                texts = (
                    pair.before.source.written(before) if before else "",
                    pair.after.source.written(after) if after else "",
                )
                codes = {code_of(one) if one else "" for one in (before, after)}
                if len(codes) > 1:
                    changed.append(((name, *texts), pair.place))
        for key, functions in grouped(changed):
            yield cls(*key, functions)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            signature = signature_at(code, place)
            edit = self.edit(signature) if signature else None
            if edit is None:
                return None
            edits.setdefault(place.file, []).append(edit)
        return code.edited(edits)

    def edit(self, signature: Signature) -> CharacterEdit | None:
        """
        :param signature: The parameters of one function.
        :return: The edit of its type, ``None`` when it has another one than expected.
        """
        source = signature.source
        if self.name:
            parameter = signature.by_name.get(self.name)
            if parameter is None:
                return None
            annotation = parameter.node.annotation
            start = source.span_of(parameter.node).start + len(self.name)
            sign = ": "
        else:
            annotation = signature.node.returns
            start = source.text.index(")", signature.written.inside.end) + 1
            sign = " -> "
        if bool(annotation) != bool(self.before):
            return None
        if not self.before:
            return CharacterEdit(CharacterSpan(start, start), f"{sign}{self.after}")
        span = source.span_of(annotation)
        if self.after:
            return CharacterEdit(span, self.after)
        return CharacterEdit(CharacterSpan(start, span.end), "")

    @property
    def sentence(self) -> str:
        what = "type" if self.name else "result type"
        if not self.before:
            return f"Annotate the {what} of {self.subject} as {quoted(self.after)}"
        if not self.after:
            return f"Remove the {what} {quoted(self.before)} of {self.subject}"
        return (
            f"Change the {what} of {self.subject} from {quoted(self.before)} to "
            f"{quoted(self.after)}"
        )

    def judge(self, transition: Transition) -> Judgement:
        for place in self.places:
            node = transition.before.definition(place).node
            if node.decorator_list:
                return Judgement(Effect.UNKNOWN, "a decorator may read the types")
            source = transition.head.files.get(place.file)
            if source is None or not self.are_unread(source):
                return Judgement(
                    Effect.UNKNOWN,
                    "Python evaluates the type when it reads the function",
                )
        if any(map(transition.repository.mentions_after, ANNOTATION_READERS)):
            return Judgement(Effect.UNKNOWN, "the repository reads types while it runs")
        return Judgement(
            Effect.KEEPS, "no library reads the types while the program runs"
        )

    @staticmethod
    def are_unread(source: SourceFile) -> bool:
        """
        :param source: A file.
        :return: Whether it leaves annotations unevaluated.
        """
        return source.parses and any(
            isinstance(one, ast.ImportFrom)
            and one.module == "__future__"
            and any(alias.name == "annotations" for alias in one.names)
            for one in source.tree.body
        )


# %% decorators and bases


class DecoratorPlace(ValidatedJSONModel):
    """
    One decorator of a definition.
    """

    definition: DefinitionPlace
    """
    The definition.
    """

    index: int
    """
    The decorator's index, counted from the top.
    """


class DecoratorAction(ActionInPlaces):
    """
    A decorator put on or taken off some definitions.
    """

    text: str
    """
    The decorator without its ``@``.
    """

    places: tuple[DecoratorPlace, ...]
    """
    Where it stands.
    """

    @staticmethod
    def pairs(
        recognition: Recognition,
    ) -> Iterator[tuple[DefinitionPlace, list[str], list[str]]]:
        """
        :param recognition: The state beside the head.
        :return: Each matched definition decorated by other functions, with both
            versions of its decorators.
        """
        for pair in recognition.matcher.pairs:
            before = recognition.state.definition(pair.before).node.decorator_list
            after = recognition.head.definition(pair.after).node.decorator_list
            names, head_names = (
                [
                    ast.unparse(one.func if isinstance(one, ast.Call) else one)
                    for one in decorators
                ]
                for decorators in (before, after)
            )
            if names != head_names:
                yield (
                    pair.before,
                    [ast.unparse(one) for one in before],
                    [ast.unparse(one) for one in after],
                )

    @property
    def owners(self) -> str:
        """
        The definitions as the sentence lists them.
        """
        return listed(quoted(one.definition.label) for one in self.places)

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.UNKNOWN, "what the decorator does is not read")


class AddDecorator(DecoratorAction):
    """
    A decorator put on some definitions.
    """

    @classproperty
    def order(cls) -> int:
        return 55

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        added = [
            (text, DecoratorPlace(place, index))
            for place, before, after in cls.pairs(recognition)
            for index, text in enumerate(after)
            if text not in before
        ]
        for text, places in grouped(added):
            yield cls(text, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            definition = code.definition(place.definition)
            if definition is None:
                return None
            node, source = definition.node, code.files[place.definition.file]
            index = min(place.index, len(node.decorator_list))
            line = (*(one.lineno for one in node.decorator_list), node.lineno)[index]
            start = source.line_starts[line - 1]
            edits.setdefault(place.definition.file, []).append(
                CharacterEdit(
                    CharacterSpan(start, start),
                    f"{' ' * node.col_offset}@{self.text}\n",
                )
            )
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        return f"Add decorator {quoted(f'@{self.text}')} to {self.owners}"


class RemoveDecorator(DecoratorAction):
    """
    A decorator taken off some definitions.
    """

    @classproperty
    def order(cls) -> int:
        return 54

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        removed = [
            (text, DecoratorPlace(place, index))
            for place, before, after in cls.pairs(recognition)
            for index, text in enumerate(before)
            if text not in after
        ]
        for text, places in grouped(removed):
            yield cls(text, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            definition = code.definition(place.definition)
            decorators = definition.node.decorator_list if definition else []
            if (
                place.index >= len(decorators)
                or ast.unparse(decorators[place.index]) != self.text
            ):
                return None
            source, node = code.files[place.definition.file], decorators[place.index]
            span = CharacterSpan(
                source.line_starts[node.lineno - 1], source.line_starts[node.end_lineno]
            )
            edits.setdefault(place.definition.file, []).append(CharacterEdit(span, ""))
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        return f"Remove decorator {quoted(f'@{self.text}')} from {self.owners}"


class ChangeBases(ActionInPlaces):
    """
    Other base classes, or class arguments, of some classes.
    """

    before: str
    """
    What stood between the brackets.
    """

    after: str
    """
    What stands there now.
    """

    places: tuple[DefinitionPlace, ...]
    """
    The classes.
    """

    @classproperty
    def order(cls) -> int:
        return 56

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        changed = [
            ((before, after), pair.before)
            for pair in recognition.matcher.pairs
            for before, after in (
                (
                    cls.bases_text(recognition.state.definition(pair.before).node),
                    cls.bases_text(recognition.head.definition(pair.after).node),
                ),
            )
            if before != after
        ]
        for (before, after), classes in grouped(changed):
            yield cls(before, after, classes)

    @staticmethod
    def bases_text(node: DefinitionNode) -> str:
        """
        :param node: A definition.
        :return: The bases and arguments of a class, empty for none or for a function.
        """
        if not isinstance(node, ast.ClassDef):
            return ""
        return ", ".join(ast.unparse(one) for one in (*node.bases, *node.keywords))

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            definition = code.definition(place)
            if definition is None or self.bases_text(definition.node) != self.before:
                return None
            source, node = code.files[place.file], definition.node
            start = source.span_of(node).start
            signs = source.signs_in(start, source.span_of(node.body[0]).start)
            first = signs[1].span.end
            if node.type_params:
                first = (
                    source.text.index("]", source.span_of(node.type_params[-1]).end) + 1
                )
            last = [sign for sign in signs if sign.text == ":"][-1].span.start
            text = f"({self.after})" if self.after else ""
            edits.setdefault(place.file, []).append(
                CharacterEdit(CharacterSpan(first, last), text)
            )
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        classes = listed(quoted(one.label) for one in self.places)
        if not self.before:
            return f"Give {classes} the bases {quoted(self.after)}"
        if not self.after:
            return f"Remove the bases {quoted(self.before)} of {classes}"
        return (
            f"Change the bases of {classes} from {quoted(self.before)} to "
            f"{quoted(self.after)}"
        )

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.UNKNOWN, "what the bases do is not read")
