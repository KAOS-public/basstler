"""
Markdown code blocks: their fences, the languages they name and their indentation.
"""

from __future__ import annotations

from enum import StrEnum

from basstler.class_property import classproperty

# %% what marks a block


class CodeFenceMark(StrEnum):
    """
    The shortest run of a character that opens a fenced code block and closes it.
    """

    BACKTICKS = "```"
    """
    Three backticks.
    """

    TILDES = "~~~"
    """
    Three tildes.
    """


class CodeIndentation(StrEnum):
    """
    The start of a line that makes it part of an indented code block.
    """

    FOUR_SPACES = "    "
    """
    Four spaces; fewer leave the line as prose.
    """

    TAB = "\t"
    """
    One tab.
    """


# %% languages


class CodeBlockLanguage(StrEnum):
    """
    A language a fenced Markdown code block names after its opening fence.
    """

    BASH = "bash"
    """
    Commands for bash.
    """

    YAML = "yaml"
    """
    Data in YAML.
    """

    @classproperty
    def fence(cls) -> CodeFenceMark:
        """
        The run of backticks that opens and closes a code block.
        """
        return CodeFenceMark.BACKTICKS

    @property
    def opening_fence(self) -> str:
        """
        The line that opens a block in this language.
        """
        return f"{CodeBlockLanguage.fence}{self}"

    def fenced(self, *, content: str) -> str:
        """
        >>> print(CodeBlockLanguage.BASH.fenced(content="ls"))
        ```bash
        ls
        ```

        :param content: The lines the block holds.
        :return: The content as a code block in this language.
        """
        return "\n".join([self.opening_fence, content, CodeBlockLanguage.fence])
