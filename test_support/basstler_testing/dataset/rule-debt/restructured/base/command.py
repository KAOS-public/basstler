"""
A module of the example.
"""

from __future__ import annotations


class CommandLine:
    """
    Runs one command.
    """

    def run(self, *, words: list[str]) -> int:
        """
        Run it.
        """
        try:
            text = "\n".join(word.strip() for word in words)
            print(text)
        except OSError as failure:
            print(f"failed: {failure}")
            return 1
        return 0
