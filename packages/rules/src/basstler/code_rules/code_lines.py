"""
The lines of a source file that hold code.
"""

from __future__ import annotations

import io
import tokenize
from dataclasses import dataclass
from functools import cached_property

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

    @cached_property
    def numbers(self) -> frozenset[int]:
        """
        The numbers of the lines, counting from one, every line of a string included.
        """
        source = io.BytesIO(self.source_file.path.read_bytes())
        return frozenset(
            line
            for token in tokenize.tokenize(source.readline)
            if token.string.strip() and token.type != tokenize.COMMENT
            for line in range(token.start[0], token.end[0] + 1)
        )
