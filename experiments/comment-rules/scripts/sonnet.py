"""
A sonnet model that is asked one question and remembers nothing.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

# %% asking it


@dataclass(frozen=True, kw_only=True)
class Sonnet:
    """
    The model, without tools, settings, plugins or memory of a project.
    """

    directory: Path | str
    """
    The empty directory it runs in.
    """

    system_prompt: str = "You read and write Python code."
    """
    All it is told before the question.
    """

    def answer(self, *, question: str) -> str:
        """
        :param question: The whole question.
        :return: Its answer.
        :raises subprocess.CalledProcessError: If it gives none.
        """
        command = [
            "claude",
            "--print",
            "--model=sonnet",
            "--tools=",
            "--setting-sources=",
            "--strict-mcp-config",
            "--no-session-persistence",
            f"--system-prompt={self.system_prompt}",
        ]
        return subprocess.run(
            command,
            input=question,
            capture_output=True,
            check=True,
            cwd=self.directory,
            encoding="utf-8",
            env=os.environ,
        ).stdout
