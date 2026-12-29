"""
Prints, as a JSON list, the names of the environment variables a suite's tests see once
its ``conftest.py`` imported the shared fixtures.
"""

from __future__ import annotations

import json
import os

from basstler_testing.fixtures import package_environment_of_the_suite

__all__ = ["package_environment_of_the_suite"]

if __name__ == "__main__":
    print(json.dumps(sorted(os.environ)))
