"""
Records two finished runs of bash and the error of one, and starts none.
"""

from __future__ import annotations

import subprocess

subprocess.CompletedProcess(["bash", "-c", "true"], 0)
subprocess.CompletedProcess(returncode=0, args=["bash", "-c", "true"])
subprocess.CalledProcessError(1, ["bash", "-c", "false"])
