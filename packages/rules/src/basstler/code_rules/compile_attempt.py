"""
Compiling Python code that may not be valid.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property


@dataclass(frozen=True, kw_only=True)
class CompileAttempt:
    """
    One try to compile Python code, which may fail.
    """

    source_code: str
    """
    The text of a module.
    """

    @cached_property
    def error(self) -> SyntaxError | ValueError | None:
        """
        What says that the code is not valid Python; none when it is valid.
        """
        # A future hands an error over as a value, so none has to be caught here.
        with ThreadPoolExecutor(max_workers=1) as executor:
            attempt = executor.submit(
                compile, self.source_code, "<fixed code>", "exec", dont_inherit=True
            )
        error = attempt.exception()
        return error if isinstance(error, SyntaxError | ValueError) else None
