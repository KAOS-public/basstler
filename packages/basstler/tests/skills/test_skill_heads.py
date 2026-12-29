"""
Tests that a YAML reader gets from the head of every ``SKILL.md`` what its skill
declares.
"""

from __future__ import annotations

import pytest
import yaml
from basstler_testing.constants.paths import RepositoryLocation

from basstler.playbook.playbook import DefaultPlaybook
from basstler.playbook.skill import MarkdownMarkup, Skill, SkillInstructions
from basstler.plugin_root import PluginRoot
from basstler.text_file import TextFile
from basstler.yaml_text import YAMLText

# %% every skill of the plugin


@pytest.mark.parametrize(
    "skill",
    DefaultPlaybook().components_of(kind=Skill),
    ids=lambda skill: skill.skill_name,
)
def test_the_head_of_a_skill_reads_as_what_the_skill_declares(skill: Skill):
    """
    The head is valid YAML, whatever punctuation the description holds.
    """
    instructions = SkillInstructions(
        plugin_root=PluginRoot(directory=RepositoryLocation.PLUGIN), skill=skill
    )
    _, head, _ = (
        TextFile(path=instructions.path)
        .read()
        .split(MarkdownMarkup.FRONTMATTER_DELIMITER, 2)
    )

    assert yaml.safe_load(head) == {
        "name": skill.skill_name,
        "description": skill.description,
        "allowed-tools": ", ".join(skill.allowed_tools),
    }


# %% texts YAML reads as something else


@pytest.mark.parametrize(
    ("text", "is_plain"),
    [
        ('Judge "it" - {plan} [mode], a|b & more? Yes/no: "Start now"', False),
        ('Judge "it" - {plan} [mode], a|b & more? Yes/no, "Start now"', True),
        ("Start one item: gather its context", False),
        ("Start one item:gather its context", True),
        ("Ends in a colon:", False),
        ("Work on issue #1", False),
        ("Work on issue#1", True),
        ('"Start now" is a link', False),
        ("- not a list", False),
        ("yes", False),
        ("", False),
        ("The plan page's item: start it", False),
        ("Trailing space ", False),
    ],
)
def test_a_text_is_quoted_only_where_yaml_would_read_something_else(
    text: str, is_plain: bool
):
    """
    Either way, a YAML reader gets the text back.
    """
    written = YAMLText(text=text)

    assert yaml.safe_load(f"key: {written.scalar}") == {"key": text}
    assert (written.scalar == text) == is_plain


def test_a_line_break_is_read_as_a_space():
    """
    Text of two lines leaves the document valid YAML.
    """
    written = YAMLText(text="Two\nlines")

    assert yaml.safe_load(f"key: {written.scalar}\nnext: 1") == {
        "key": "Two lines",
        "next": 1,
    }
