"""
Tests for :mod:`basstler.github.repository_mentions`: which texts name a repository.
"""

from __future__ import annotations

import pytest

from basstler.github.repository import Repository
from basstler.github.repository_mentions import RepositoryMentions


# %% which repositories a text names


@pytest.mark.parametrize(
    ("text", "named"),
    [
        ("Follow acme/parts#12.", ["acme/parts"]),
        ("After (acme/parts:faster-parts/cache)", ["acme/parts"]),
        ("See https://github.com/acme/my.parts/pull/3", ["acme/my.parts"]),
        ("acme/parts#1, acme/tools#2 and acme/parts#3", ["acme/parts", "acme/tools"]),
        ("Clone https://github.com/acme/parts.git.", ["acme/parts"]),
        ("Clone https://github.com/acme/parts.git", ["acme/parts"]),
        ("See https://github.com/acme/v2", ["acme/v2"]),
        ("Use acme/widgets.", ["acme/widgets"]),
        ("Use Acme/Widgets", ["acme/widgets"]),
        ("Use acme/parts", []),
        ("Speed up CI/CD and/or tests", []),
        ("Move src/acme/widgets/main.py", []),
        ("See https://example.com/acme/parts", []),
        ("See https://github.com/orgs/acme/projects/3", []),
        ("See https://github.com/users/acme/projects/3", []),
        ("See https://github.com/features/actions", []),
        ("See https://github.com/login/device", []),
        ("See https://github.com/search/advanced", []),
        ("See https://github.com/collections/learn-to-code", []),
        ("See https://github.com/stars/acme/lists/tools", []),
        ("Call api/v2#3", []),
        ("CI/CD: faster", []),
        ("", []),
    ],
)
def test_a_text_names_the_repositories_no_other_words_could_be(
    text: str, named: list[str]
):
    """
    Two words with a slash name only a repository that is known.
    """
    mentions = RepositoryMentions(
        text=text, known=(Repository(owner="acme", name="widgets"),)
    )

    assert mentions.repositories == tuple(
        Repository.parse(text=full_name) for full_name in named
    )
