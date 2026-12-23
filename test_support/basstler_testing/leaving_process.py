"""
A process that ends in the middle of the fetch it watches, as a session start does at
its deadline.

Run as ``leaving_process.py <clone> <address> <seconds>``.
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

from basstler.git.commands import GitCommandRunner

if __name__ == "__main__":
    git = GitCommandRunner.build_with_network_timeout(
        working_directory=Path(sys.argv[1])
    )
    fetch = threading.Thread(
        target=git.fetch_branch,
        kwargs={"location": sys.argv[2], "branch": "notes", "tracking_remote": "slow"},
        daemon=True,
    )
    fetch.start()
    fetch.join(timeout=float(sys.argv[3]))
    os._exit(int(fetch.is_alive()))
