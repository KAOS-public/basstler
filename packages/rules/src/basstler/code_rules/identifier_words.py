"""
The words an identifier is spelled in, whatever its case convention.
"""

from __future__ import annotations

from basstler.class_name import ClassNameWords


class IdentifierWords:
    """
    The lower-case words of a function's, class's, field's or parameter's name.
    """

    @classmethod
    def split(cls, *, identifier: str) -> list[str]:
        """
        :param identifier: A name in snake, camel or upper case.
        :return: Its words, in order and in lower case.

        >>> IdentifierWords.split(identifier="_paged_reader")
        ['paged', 'reader']
        >>> IdentifierWords.split(identifier="PagedHTTPReader")
        ['paged', 'http', 'reader']
        >>> IdentifierWords.split(identifier="pagedReader2")
        ['paged', 'reader2']
        """
        return [
            word.lower()
            for part in identifier.split("_")
            if part
            for word in cls.split_part(part=part)
        ]

    @staticmethod
    def split_part(*, part: str) -> list[str]:
        """
        :param part: What stands between two underscores.
        :return: Its words, the part itself where it holds a character no word of a
            class name does.
        """
        words = ClassNameWords.split(name=part[0].upper() + part[1:])
        return words if sum(map(len, words)) == len(part) else [part]
