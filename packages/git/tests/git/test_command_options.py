"""
Tests for the options of git commands.
"""

from __future__ import annotations

from basstler.git_vocabulary.option import GitOption

# %% an option and its value


def test_an_option_with_a_value_is_one_argument_joined_by_an_equals_sign():
    """
    An option given a value becomes the option, ``=`` and the value, as one argument.
    """
    assert GitOption.PREFIX.join_value(value="plugin") == f"{GitOption.PREFIX}=plugin"
