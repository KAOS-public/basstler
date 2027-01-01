"""
Naming a script a function chooses.
"""

from __future__ import annotations

from tool.scripts import scripts


def first_script():
    """
    :return: The first of the plugin's scripts.
    """
    return scripts()[0]


def first_file_name() -> str:
    """
    :return: The name of the first script.
    """
    return first_script().file_name
