"""
A fresh run of a language model without any tool, in an empty directory.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass

from basstler.json_model import ValidatedJSONModel
from pydantic import TypeAdapter

MODEL_VARIABLE = "EXPERIMENT_MODEL"
"""
The environment variable that names the model to ask.
"""

HIDDEN_VARIABLES = ("BASSTLER_", "CLAUDE_CODE_USER", "GH_", "GITHUB_")
"""
How the names of the environment variables start that the model's process does not get.
"""


class ModelAnswer(ValidatedJSONModel):
    """
    What the command line of the model prints.
    """

    result: str
    """
    The answer.
    """

    duration_ms: int
    """
    How long it took, in milliseconds.
    """

    is_error: bool
    """
    Whether the run failed.
    """


@dataclass(frozen=True, kw_only=True)
class IsolatedModel:
    """
    A model that sees one prompt and nothing else: no tools, no settings, no files.
    """

    system_prompt: str
    """
    What the model is told it does.
    """

    def answer(self, *, prompt: str) -> ModelAnswer:
        """
        :param prompt: The whole of what the model sees.
        :return: Its answer.
        """
        environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith(HIDDEN_VARIABLES)
        }
        with tempfile.TemporaryDirectory() as empty_directory:
            finished = subprocess.run(
                (
                    *("claude", "--print", "--tools", ""),
                    *("--model", os.environ[MODEL_VARIABLE]),
                    *("--setting-sources", "", "--strict-mcp-config"),
                    *("--output-format", "json"),
                    *("--system-prompt", self.system_prompt),
                ),
                input=prompt,
                cwd=empty_directory,
                env=environment,
                capture_output=True,
                encoding="utf-8",
            )
        return TypeAdapter(ModelAnswer).validate_json(finished.stdout)
