"""
The names of code and files a text mentions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import PurePosixPath

from basstler.locations import FileSuffix
from basstler.regular_expression import (
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)

# %% one name


@dataclass(frozen=True, kw_only=True)
class CodeName:
    """
    A name only code has: written with an underscore, in camel case or as a file.
    """

    text: str
    """
    The name as mentioned, with the modules or directories it is in.
    """

    @staticmethod
    @cache
    def mention_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of a word that may be a name, with what it is in.
        """
        first = CharacterSet.any_of(CharacterRange.ASCII_LETTER, "_")
        name = RegularExpression.sequence(
            first,
            CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "-").zero_or_more(),
        )
        return RegularExpression.sequence(
            RegularExpression.negative_lookbehind(
                piece=CharacterSet.any_of(CharacterClass.WORD_CHARACTER, "/@#.-")
            ),
            RegularExpression.sequence(name, CharacterSet.any_of("/.")).zero_or_more(),
            name,
        ).compiled()

    @staticmethod
    @cache
    def address_pattern() -> re.Pattern[str]:
        """
        :return: The pattern of a web address.
        """
        return RegularExpression.sequence(
            "http",
            RegularExpression.literal(text="s").optional(),
            "://",
            CharacterClass.NON_WHITESPACE.one_or_more(),
        ).compiled()

    @staticmethod
    @cache
    def code_pattern() -> re.Pattern[str]:
        """
        :return: The pattern found only in a word that prose does not use.
        """
        return RegularExpression.either(
            "_",
            RegularExpression.sequence(
                CharacterRange.ASCII_LOWERCASE_LETTER,
                CharacterRange.ASCII_UPPERCASE_LETTER,
            ),
        ).compiled()

    @classmethod
    def mentioned_in(cls, *, text: str) -> tuple[CodeName, ...]:
        """
        >>> text = "Move `Oven.set_heat` of kitchen/oven.py, see https://a.example/b_c"
        >>> [name.text for name in CodeName.mentioned_in(text=text)]
        ['Oven.set_heat', 'kitchen/oven.py']

        :param text: Prose.
        :return: The names it mentions, each once, web addresses aside.
        """
        mentions = cls.mention_pattern().findall(cls.address_pattern().sub(" ", text))
        names = (cls(text=mention) for mention in dict.fromkeys(mentions))
        return tuple(name for name in names if name.parts)

    @property
    def parts(self) -> tuple[str, ...]:
        """
        What the default branch holds under a name of its own: the file, or each of the
        dotted names prose does not use. A file of one plain word named without its
        directory has none, as any directory may hold one.

        >>> [CodeName(text=text).parts for text in ("kitchen/oven.py", "oven.py")]
        [('oven.py',), ()]
        """
        path = PurePosixPath(self.text)
        if path.suffix in FileSuffix:
            is_plain_word = path.stem.isalpha() and path.stem.islower()
            return () if is_plain_word and len(path.parts) == 1 else (path.name,)
        return tuple(
            part
            for part in path.name.split(".")
            if part.isidentifier() and self.code_pattern().search(part)
        )
