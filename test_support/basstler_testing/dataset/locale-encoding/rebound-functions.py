"""
Decodes output through functions of ``subprocess`` whose names the class or function
calling them binds again.
"""

from __future__ import annotations

from subprocess import check_output, run


class Repository:
    """
    Reads its state while the class is made.
    """

    head = run(["git", "--version"], capture_output=True, text=True).stdout  # violation
    check_output = check_output(["git", "log"], text=True)  # violation

    def run(self) -> None:
        """
        Named as the function called above it.
        """


class ErrorHandling:
    """
    Says what to do with text the encoding cannot hold.
    """

    check_output = check_output(["git", "log"], errors="replace")  # violation


class OtherEncoding:
    """
    Names another encoding.
    """

    check_output = check_output(["git", "log"], encoding="ascii")  # violation


class Annotated:
    """
    Binds the name with its type.
    """

    check_output: str = check_output(["git", "log"], text=True)  # violation
