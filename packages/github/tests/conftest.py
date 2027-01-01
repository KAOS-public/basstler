"""
The shared fixtures this distribution's tests use.
"""

from __future__ import annotations

from basstler_testing.fixtures import (
    package_environment_of_the_suite,
    python3_directory,
    stub_bin,
)
from basstler_testing.github.reviewed_pull_request import reviewed_history
from basstler_testing.repository_fixtures import (
    fork_checkout,
    fork_checkout_original,
    scratch_repository,
)

# %% the fixtures pytest finds here

__all__ = [
    "fork_checkout",
    "fork_checkout_original",
    "package_environment_of_the_suite",
    "python3_directory",
    "reviewed_history",
    "scratch_repository",
    "stub_bin",
]
