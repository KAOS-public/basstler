"""
Prompt steps a project's playbook module declares, which write down each prompt and
cannot write down whom it came from.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.playbook.prompt import PromptStep, SubmittedPrompt
from basstler.text_file import TextFile

# %% the steps


@dataclass(frozen=True)
class PromptTextRecord(PromptStep):
    """
    Writes down each prompt, the latest replacing the one before.
    """

    record: Path = Path("latest-prompt.txt")
    """
    The file holding the prompt, relative to the project's root.
    """

    def run(self, project_root: Path, prompt: SubmittedPrompt) -> None:
        TextFile(project_root / self.record).write(prompt.prompt)


@dataclass(frozen=True)
class PromptAuthorRecord(PromptStep):
    """
    Writes down whom a prompt came from, which the input does not say.
    """

    def run(self, project_root: Path, prompt: SubmittedPrompt) -> None:
        raise LookupError("no record of whom the prompt came from")
