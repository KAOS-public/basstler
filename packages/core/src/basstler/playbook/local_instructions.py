"""
The marked sections a project's local instructions are made of.
"""

from __future__ import annotations

from enum import StrEnum

# %% the sections


class MarkedSection(StrEnum):
    """
    The name of a section standing between two markers, from which it is read back.
    """

    def around(self, *, content: str) -> str:
        """
        >>> print(LocalInstructionsSection.PERSONAL_NOTES.around(content="a rule"))
        <!-- BEGIN-PERSONAL-NOTES -->
        a rule
        <!-- END-PERSONAL-NOTES -->
        <BLANKLINE>

        :param content: The section's content; a line break is added where its last line
            has none.
        :return: The content between the section's markers.
        """
        line_break = "" if content.endswith("\n") or not content else "\n"
        return (
            f"{self.comment(text=f'BEGIN-{self}')}\n"
            f"{content}{line_break}{self.comment(text=f'END-{self}')}\n"
        )

    @staticmethod
    def comment(*, text: str) -> str:
        """
        :param text: What the comment says.
        :return: The HTML comment saying it.
        """
        return f"<!-- {text} -->"


class LocalInstructionsSection(MarkedSection):
    """
    The sections a session start writes into the project's local instructions.
    """

    SESSION_RULES = "SESSION-RULES"
    """
    The rules every session using basstler's skills follows.
    """

    PERSONAL_NOTES = "PERSONAL-NOTES"
    """
    The personal notes, which :file:`save-personal-notes.sh` reads back.
    """
