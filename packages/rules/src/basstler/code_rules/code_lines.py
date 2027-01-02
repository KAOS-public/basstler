"""
The lines of a source file that hold code.
"""

from __future__ import annotations

import io
import tokenize
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.python_source_file import PythonSourceFile


@dataclass(frozen=True, kw_only=True)
class CodeLines:
    """
    The lines of one source file that are more than blank or a comment.
    """

    source_file: PythonSourceFile
    """
    The file, which is valid Python.
    """

    @classproperty
    def types_without_code(cls) -> frozenset[int]:
        """
        The types of the tokens that stand for a comment or for white space.
        """
        return frozenset(
            (
                tokenize.COMMENT,
                tokenize.NL,
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.ENCODING,
                tokenize.ENDMARKER,
            )
        )

    @cached_property
    def numbers(self) -> frozenset[int]:
        """
        The numbers of the lines, counting from one, every line of a string included.
        """
        source = io.BytesIO(self.source_file.path.read_bytes())
        return frozenset(
            line
            for token in tokenize.tokenize(source.readline)
            if token.type not in self.types_without_code
            for line in range(token.start[0], token.end[0] + 1)
        )
