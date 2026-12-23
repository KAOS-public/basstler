"""
The names of the ``basstler code-questions`` commands.
"""

from __future__ import annotations

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty


class CodeQuestionsCommand(BasstlerCommand):
    """
    The ``basstler code-questions`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """
        :attr:`BasstlerCommand.group`, naming what the commands answer.
        """
        return "code-questions"

    SUBCLASSES = "subclasses"
    """
    List the classes inheriting from a class.
    """
    FIELDS_OF_TYPE = "fields-of-type"
    """
    List the classes holding a field of a type.
    """
    FUNCTIONS_USING_TYPE = "functions-using-type"
    """
    List the functions taking or returning a type.
    """
    FUNCTIONS = "functions"
    """
    List the functions a condition on what they do holds for.
    """
    EFFECTS = "effects"
    """
    Describe what one function does.
    """
    CHANGED_BODIES = "changed-bodies"
    """
    List the definitions that changed body between two commits.
    """
