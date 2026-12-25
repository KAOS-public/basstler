"""
The environment variables the GitHub client reads.
"""

from __future__ import annotations

from pathlib import Path

from basstler.environment import GitHubActionsRunnerVariable


class GitHubActionsOutputVariable(GitHubActionsRunnerVariable):
    """
    The runner's variable naming the file a step's outputs go to.
    """

    OUTPUT = "GITHUB_OUTPUT"
    """
    The file a step appends its ``<key>=<value>`` outputs to.
    """

    def append(self, *, name: str, value: str) -> None:
        """
        Set one of the step's outputs, or nothing outside a step.

        :param name: The output's name.
        :param value: Its value, on one line.
        """
        output_path = self.read()
        if output_path is None:
            return
        with Path(output_path).open("a", encoding="utf-8") as output:
            output.write(f"{name}={value}\n")
