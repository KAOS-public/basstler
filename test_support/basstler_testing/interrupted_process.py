"""
A process whose main thread fetches, for tests that interrupt it as Ctrl-C does.

Run as ``interrupted_process.py <clone> <address>``.
"""

from __future__ import annotations

import sys
from pathlib import Path

from basstler.git.commands import GitCommandRunner

if __name__ == "__main__":
    GitCommandRunner.build_with_network_timeout(
        working_directory=Path(sys.argv[1])
    ).fetch_branch(location=sys.argv[2], branch="notes", tracking_remote="slow")
