"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

from basstler_testing.browser_fixtures import (
    browser,
    browser_page,
)
from basstler_testing.fixtures import (
    package_environment_of_the_suite,
    python3_directory,
)
from basstler_testing.notes_fixtures import git_calls, notes_repository
from basstler_testing.repository_fixtures import (
    fork_checkout,
    fork_checkout_original,
    scratch_repository,
    signed_commits_shown,
)

# %% the fixtures pytest finds here

__all__ = [
    "browser",
    "browser_page",
    "fork_checkout",
    "fork_checkout_original",
    "git_calls",
    "notes_repository",
    "package_environment_of_the_suite",
    "python3_directory",
    "scratch_repository",
    "signed_commits_shown",
]
