"""
The plain words a step of a flow is named in, taken from its function's name and
documentation.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.flows_from_tests.call_recorder import StepKind
from basstler.flows_from_tests.call_tree import CallStep
from basstler.flows_from_tests.changed_functions import FunctionCatalog

# %% documentation as plain text


@dataclass(frozen=True, kw_only=True)
class DocumentationText:
    """
    A documentation string, read for the one sentence that says what it documents.
    """

    text: str
    """
    The documentation string.
    """

    longest_sentence: int = 110
    """
    How many characters a sentence keeps before it is cut at a word.
    """

    def sentence(self) -> str:
        """
        :return: Its first sentence, or what the function returns when it says no more,
            without markup; empty when it says neither.
        """
        paragraph = " ".join(self.text.strip().partition("\n\n")[0].split())
        if paragraph.startswith((":param ", ":return:")):
            result = paragraph.partition(":return:")[2].partition(":raises ")[0]
            paragraph = self.returned(words=result.strip()) if result else ""
        if paragraph.startswith((":", ">>>", "..")):
            return ""
        plain = self.without_markup(text=paragraph.partition(" :param ")[0])
        return self.shortened(text=plain.partition(". ")[0].rstrip("."))

    @staticmethod
    def returned(*, words: str) -> str:
        """
        :param words: What a function is documented to return.
        :return: A sentence saying so.
        """
        first, _, others = words.partition(" ")
        is_name = first[1:] != first[1:].lower() or first.startswith((":", "`"))
        start = first if is_name else first.lower()
        return f"Gives {start} {others}".rstrip()

    @staticmethod
    def without_markup(*, text: str) -> str:
        """
        :return: *text* without the roles and marks around the code it names.
        """
        pieces = text.replace("``", "`").split("`")
        plain = []
        for position, piece in enumerate(pieces):
            before, mark, role = piece.rstrip(":").rpartition(":")
            is_role = piece.endswith(":") and mark and role.isalpha()
            if position % 2 == 0 and position + 1 < len(pieces) and is_role:
                piece = before
            if position % 2:
                piece = piece.removeprefix("~").partition(" <")[0]
            plain.append(piece)
        return "".join(plain).replace("*", "")

    def shortened(self, *, text: str) -> str:
        """
        :return: *text*, cut at a word when it is too long.
        """
        if len(text) <= self.longest_sentence:
            return text
        return f"{text[: self.longest_sentence].rpartition(' ')[0].rstrip(',;:')} …"


# %% a step's words


@dataclass(frozen=True, kw_only=True)
class StepWords:
    """
    Names steps in plain words.
    """

    catalogs: tuple[FunctionCatalog, ...]
    """
    Where the functions are looked up, the first that holds one deciding.
    """

    @staticmethod
    def as_words(*, name: str) -> str:
        """
        >>> StepWords.as_words(name="_read_the_plan")
        'Read the plan'

        :return: An identifier as words.
        """
        words = name.strip("_").replace("_", " ")
        return words[:1].upper() + words[1:]

    @staticmethod
    def code_name(*, recorded_name: str) -> str:
        """
        >>> StepWords.code_name(recorded_name="packages/a/src/b/c.py::Plan.read")
        'Plan.read'

        :return: The function's qualified name.
        """
        return recorded_name.rpartition("::")[2]

    def title(self, *, step: CallStep) -> str:
        """
        :return: What the step does, in a few words.
        """
        if step.kind is StepKind.PROGRAM:
            return f"Starts {step.name}"
        if step.kind is StepKind.LOADING:
            return "Loads modules, which runs code itself"
        if step.kind is StepKind.PREPARATION:
            return "Prepares the test"
        sentence = self.function_title(recorded_name=step.name)
        if step.kind is StepKind.CALLBACK:
            return f"Runs code it was handed by: {sentence}"
        return sentence

    def function_title(self, *, recorded_name: str) -> str:
        """
        :return: What a function does: the first sentence of its documentation, or its
            name as words when it has none.
        """
        for catalog in self.catalogs:
            function = catalog.function(recorded_name=recorded_name)
            if function is None:
                continue
            sentence = DocumentationText(text=function.documentation).sentence()
            if sentence:
                return sentence
        code_name = self.code_name(recorded_name=recorded_name)
        owner, _, name = code_name.rpartition(".")
        words = self.as_words(name=name)
        return f"{words} of {owner}" if owner else words

    def test_title(self, *, identifier: str) -> str:
        """
        :param identifier: A test's identifier.
        :return: What the test's name says.
        """
        function, bracket, parameters = (
            identifier.rpartition("::")[2] if "[" not in identifier else identifier
        ).partition("[")
        name = function.rpartition("::")[2].removeprefix("test_")
        return self.as_words(name=name) + (
            f" ({parameters.rstrip(']')})" if bracket else ""
        )
