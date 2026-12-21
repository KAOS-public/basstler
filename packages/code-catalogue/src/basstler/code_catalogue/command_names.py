"""
The names of the ``basstler code-catalogue`` commands.
"""

from __future__ import annotations

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty


class CodeCatalogueCommand(BasstlerCommand):
    """
    The ``basstler code-catalogue`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """
        :attr:`BasstlerCommand.group`, naming what the commands write.
        """
        return "code-catalogue"

    COMMIT = "commit"
    """
    Write every definition of one commit as JSON.
    """
    COMPARE = "compare"
    """
    Write the definitions two commits hold differently as JSON.
    """
    SCHEMA = "schema"
    """
    Write the JSON Schema of both documents.
    """
    DESCRIBE_FORMAT = "describe-format"
    """
    Generate the documentation page describing every field of the documents.
    """
