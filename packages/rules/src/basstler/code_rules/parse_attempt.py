"""
Parsing Python code that may not be valid.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property


@dataclass(frozen=True, eq=False, kw_only=True)
class ParseAttempt:
    """
    One try to parse Python code, which may fail.
    """

    parse: Callable[[], ast.Module]
    """
    Parses the code.
    """

    @cached_property
    def error(self) -> SyntaxError | ValueError | None:
        """
        What says that the code is not valid Python, bytes that are no text included;
        none when it is valid.
        """
        # A future hands an error over as a value, so none has to be caught here.
        with ThreadPoolExecutor(max_workers=1) as executor:
            error = executor.submit(self.parse).exception()
        return error if isinstance(error, SyntaxError | ValueError) else None
