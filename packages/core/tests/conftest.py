"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

from basstler_testing.fixtures import (
    old_git,
    package_environment_of_the_suite,
    python3_directory,
)

# %% the fixtures pytest finds here

__all__ = [
    "old_git",
    "package_environment_of_the_suite",
    "python3_directory",
]
