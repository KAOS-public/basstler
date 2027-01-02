"""
The functions and classes the tests of moved code move.
"""

from __future__ import annotations

from basstler.locations import PathEnumeration
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation


class DefinitionSnippet(PathEnumeration):
    """
    Python sources holding at most one function or class each, some with an import.
    """

    DIRECTORY = DatasetLocation.DIRECTORY / "moved-definitions"
    """
    The directory holding them.
    """

    SHORT_FUNCTION = DIRECTORY / "short-function.py"
    """
    A function of two lines.
    """

    DECORATED_FUNCTION = DIRECTORY / "decorated-function.py"
    """
    A function with a decorator, a docstring and a blank line in its body.
    """

    CLASS_WITH_METHOD = DIRECTORY / "class-with-method.py"
    """
    A class with one method.
    """

    OTHER_CLASS_WITH_METHOD = DIRECTORY / "other-class-with-method.py"
    """
    Another class with the method of :attr:`CLASS_WITH_METHOD`.
    """

    CLASS_WITH_DECORATED_METHOD = DIRECTORY / "class-with-decorated-method.py"
    """
    A class whose method is :attr:`DECORATED_FUNCTION`, indented.
    """

    TYPE_CHECKING_IMPORT = DIRECTORY / "type-checking-import.py"
    """
    A class imported under ``TYPE_CHECKING``, and a function using it as a type.
    """

    RUN_TIME_IMPORT = DIRECTORY / "run-time-import.py"
    """
    The same class imported as usual, and a function using it when it runs.
    """

    FUNCTION_BELOW_COMMENT = DIRECTORY / "function-below-comment.py"
    """
    A function that a comment and a blank line part from its decorator, and a comment
    that is not indented from its last line.
    """

    FUNCTION_IN_A_STRING = DIRECTORY / "function-in-a-string.py"
    """
    A string literal holding :attr:`SHORT_FUNCTION`.
    """

    COROUTINE_FUNCTION = DIRECTORY / "coroutine-function.py"
    """
    A function defined with ``async def``.
    """

    DOCUMENTED_MODULE_START = DIRECTORY / "documented-module-start.py"
    """
    What a module holds in front of its functions, and no function.
    """

    @property
    def source(self) -> str:
        """
        Its whole text.
        """
        return TextFile(path=self).read()

    @property
    def definition(self) -> str:
        """
        Its function or class alone, which two blank lines part from its imports.
        """
        _, definition = self.source.split("\n\n\n", maxsplit=1)
        return definition
