"""
Finds docstrings that say nothing the name and the type hints do not.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import override

from basstler.code_rules.checker import CodeRuleViolation
from basstler.code_rules.identifier_words import IdentifierWords
from basstler.code_rules.module_source import FunctionNode, ModuleSource
from basstler.code_rules.source_checker import SourceChecker
from basstler.regular_expression import CharacterClass

# %% words


class EmptyWords(Enum):
    """
    The words that carry no content of their own in a docstring.
    """

    ARTICLES = frozenset({"a", "an", "the"})
    """
    They only say whether a noun is known.
    """

    PREPOSITIONS = frozenset(
        {"at", "by", "for", "from", "in", "into", "of", "on", "to", "with"}
    )
    """
    Prepositions, whose sense the words around them carry.
    """

    PRONOUNS = frozenset(
        {"it", "its", "itself", "that", "their", "these", "they", "this", "those"}
        | {"what", "when", "where", "which", "who", "whom", "whose"}
    )
    """
    Pronouns and the words that open a clause.
    """

    AUXILIARIES = frozenset(
        {"are", "be", "been", "being", "can", "do", "does", "has", "have", "is"}
        | {"was", "were", "will"}
    )
    """
    Auxiliary verbs.
    """

    POSSESSIVE = frozenset({"s"})
    """
    What follows the apostrophe of a possessive.
    """

    CONNECTIVES = frozenset({"and", "as", "or", "whether"})
    """
    They join the words that carry the content.
    """

    DOCUMENTATION_VERBS = frozenset(
        {"get", "give", "given", "gives", "gets", "represents", "represent"}
        | {"return", "returned", "returns", "used", "uses"}
    )
    """
    The verbs that only announce a value.
    """

    DOCUMENTATION_NOUNS = frozenset(
        {"argument", "attribute", "class", "field", "function", "instance", "method"}
        | {"object", "parameter", "value"}
    )
    """
    The nouns that only say what kind of code is documented.
    """

    MARKUP = frozenset({"attr", "data", "func", "meth", "mod", "param", "rtype"})
    """
    The names of reStructuredText fields and roles.
    """

    @classmethod
    def include(cls, word: str) -> bool:
        """
        :param word: A word in lower case.
        :return: Whether it is one of them.
        """
        return any(word in group.value for group in cls)


class InflectionSuffix(StrEnum):
    """
    The endings that turn a word into another form of itself, longest first.
    """

    PRESENT_PARTICIPLE = "ing"
    """
    As in *reading*.
    """

    NOUN_OF_ACTION = "ion"
    """
    As in *connection*.
    """

    PLURAL_AFTER_SIBILANT = "es"
    """
    As in *matches*.
    """

    PAST_TENSE = "ed"
    """
    As in *checked*.
    """

    AGENT = "er"
    """
    As in *reader*.
    """

    LATIN_AGENT = "or"
    """
    As in *creator*.
    """

    PLURAL = "s"
    """
    As in *names*.
    """

    SILENT_VOWEL = "e"
    """
    As in *name* beside *naming*.
    """


@dataclass(frozen=True)
class WordStem:
    """
    What the inflected forms of one word have in common.
    """

    word: str
    """
    The word, in lower case.
    """

    minimum_length: int = 3
    """
    How many letters taking an ending off must leave.
    """

    @property
    def text(self) -> str:
        """
        The word without its endings, a doubled last letter written once.

        >>> [WordStem(word).text for word in ("stopped", "stops", "stopping")]
        ['stop', 'stop', 'stop']
        >>> [WordStem(word).text for word in ("entries", "entry", "naming", "name")]
        ['entry', 'entry', 'nam', 'nam']
        """
        if self.word.endswith("ies") and len(self.word) > self.minimum_length + 1:
            return f"{self.word.removesuffix('ies')}y"
        for suffix in InflectionSuffix:
            stem = self.word.removesuffix(suffix)
            if self.word.endswith("ss") or stem == self.word:
                continue
            if len(stem) >= self.minimum_length:
                is_doubled = stem[-1] == stem[-2] and len(stem) > self.minimum_length
                return WordStem(stem[:-1] if is_doubled else stem).text
        return self.word


# %% the documented code


@dataclass(frozen=True)
class DocumentedName:
    """
    A class, function or field with its docstring.
    """

    identifier: str
    """
    What the code calls it.
    """

    docstring: ast.Expr
    """
    The statement holding the docstring.
    """

    context: tuple[str, ...]
    """
    The source text beside it that a reader sees: its owner's name, its parameters and
    its annotations.
    """

    @property
    def text(self) -> str:
        """
        The docstring's text.
        """
        return self.docstring.value.value

    @staticmethod
    def stems(text: str) -> set[str]:
        """
        :param text: Source text or prose.
        :return: The stem of each word in it that carries content.
        """
        word_run = CharacterClass.WORD_CHARACTER.one_or_more().compiled()
        return {
            WordStem(word).text
            for identifier in word_run.findall(text)
            for word in IdentifierWords.split(identifier)
            if not EmptyWords.include(word)
        }

    @property
    def restates_its_name(self) -> bool:
        """
        Whether every content word of the docstring is in the name or beside it.
        """
        seen = self.stems(" ".join((self.identifier, *self.context)))
        return bool(self.text.strip()) and self.stems(self.text) <= seen


@dataclass(frozen=True)
class DocumentedNames:
    """
    Everything documented in one module, the module itself left out.
    """

    module: ModuleSource
    """
    The file whose docstrings are read.
    """

    def found(self) -> Iterator[DocumentedName]:
        """
        :return: Each class, function and assigned name with a docstring.
        """
        for function in self.module.functions:
            owner = () if function.owner is None else (function.owner.node.name,)
            yield from self.definition(
                function.node,
                (
                    *owner,
                    ast.unparse(function.node.args),
                    ast.unparse(function.node.returns or ast.Constant(None)),
                ),
            )
        yield from self.assignments(self.module.tree.body, ())
        for definition in self.module.classes:
            bases = map(ast.unparse, definition.node.bases)
            yield from self.definition(definition.node, tuple(bases))
            yield from self.assignments(definition.node.body, (definition.node.name,))

    @classmethod
    def definition(
        cls, node: FunctionNode | ast.ClassDef, context: tuple[str, ...]
    ) -> Iterator[DocumentedName]:
        """
        :return: *node* with its docstring, where it has one.
        """
        if cls.is_docstring(node.body[0]):
            yield DocumentedName(node.name, node.body[0], context)

    @classmethod
    def assignments(
        cls, body: list[ast.stmt], context: tuple[str, ...]
    ) -> Iterator[DocumentedName]:
        """
        :param body: The body of a module or class.
        :return: Each name assigned or annotated in it that a docstring follows.
        """
        for statement, following in zip(body, body[1:], strict=False):
            if not cls.is_docstring(following):
                continue
            if isinstance(statement, ast.AnnAssign):
                yield DocumentedName(
                    ast.unparse(statement.target),
                    following,
                    (*context, ast.unparse(statement.annotation)),
                )
            if isinstance(statement, ast.Assign):
                yield DocumentedName(
                    ast.unparse(statement.targets[0]), following, context
                )

    @staticmethod
    def is_docstring(statement: ast.stmt) -> bool:
        """
        :return: Whether *statement* is nothing but a string.
        """
        return (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )


# %% the check


@dataclass(frozen=True)
class RestatingDocstringChecker(SourceChecker):
    """
    Reports each docstring whose every content word is already in the name it documents
    or in the source text beside that name.
    """

    @override
    def violations_of_module(self, module: ModuleSource) -> Iterator[CodeRuleViolation]:
        for documented in DocumentedNames(module).found():
            if documented.restates_its_name:
                text = " ".join(documented.text.split())
                yield CodeRuleViolation(
                    module.path,
                    documented.docstring.lineno,
                    documented.docstring.end_lineno or documented.docstring.lineno,
                    f"the docstring of `{documented.identifier}`, `{text}`, only "
                    f"repeats its name and type; say what they do not",
                )
