"""
The throwaway containers, without network, that all outside code runs in.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.text_file import UTF_8

REPOSITORY_DIRECTORY = "/testbed"
"""
Where every image keeps the project.
"""

ACTIVATE_ENVIRONMENT = (
    "source /opt/conda/etc/profile.d/conda.sh; conda activate testbed"
)
"""
Puts the project's interpreter and dependencies on the path.
"""

# %% states of the code


class CodeState(StrEnum):
    """
    The states of the project a container can be switched to, each a git tag.
    """

    BEFORE = "before"
    """
    Without the fix.
    """

    AFTER = "after"
    """
    With the fix.
    """


# %% the container


@dataclass(frozen=True, kw_only=True)
class Container:
    """
    A running container holding one project, cut off from the network.
    """

    image: str
    """
    The image it runs.
    """

    container_name: str
    """
    The name it is addressed by.
    """

    def start(self) -> None:
        """
        Start it and replace the project's git history by one commit, so no later change
        can be read out of it.
        """
        subprocess.run(
            [
                *("docker", "run", "--detach", "--rm", "--network", "none"),
                *("--memory", "4g", "--pids-limit", "2000"),
                *("--name", self.container_name, self.image, "sleep", "infinity"),
            ],
            check=True,
            capture_output=True,
        )
        self.run_script(
            script=f"""rm -rf .git
            git init -q
            git config user.name project
            git config user.email project@localhost
            git add -A
            git commit -q -m {CodeState.BEFORE}
            git tag {CodeState.BEFORE}"""
        )

    def run_script(self, *, script: str) -> str:
        """
        :param script: Shell commands, run in the project with its environment active.
        :return: What they printed.
        """
        completed = subprocess.run(
            [
                *("docker", "exec", "--interactive", self.container_name),
                *("/bin/bash", "-s"),
            ],
            input=f"{ACTIVATE_ENVIRONMENT}\ncd {REPOSITORY_DIRECTORY}\n{script}\n",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding=UTF_8,
            errors="replace",
        )
        return completed.stdout

    def copy_in(self, *, source: Path, target: str) -> None:
        """
        :param source: A file on this machine.
        :param target: Its path in the container.
        """
        subprocess.run(
            ["docker", "cp", source.as_posix(), f"{self.container_name}:{target}"],
            check=True,
            capture_output=True,
        )

    def copy_repository_out(self, *, target: Path) -> None:
        """
        :param target: The directory to create with the project's files.
        """
        subprocess.run(
            [
                *("docker", "cp", f"{self.container_name}:{REPOSITORY_DIRECTORY}"),
                target.as_posix(),
            ],
            check=True,
            capture_output=True,
        )

    def accepts_change(self, *, change: Path) -> bool:
        """
        :param change: A change, as git writes one.
        :return: Whether git can apply it to the code without the fix.
        """
        self.switch(state=CodeState.BEFORE)
        self.copy_in(source=change, target="/tmp/checked_change.diff")
        checked = subprocess.run(
            [
                *("docker", "exec", "--workdir", REPOSITORY_DIRECTORY),
                *(self.container_name, "git", "apply", "--check"),
                "/tmp/checked_change.diff",
            ],
            capture_output=True,
        )
        return checked.returncode == 0

    def record_state(self, *, state: CodeState, change: Path) -> None:
        """
        Apply a change to the code without the fix and tag the result.

        :param state: The tag to put on it.
        :param change: The change, as git writes one.
        :raises subprocess.CalledProcessError: If the change does not apply.
        """
        self.switch(state=CodeState.BEFORE)
        self.copy_in(source=change, target="/tmp/change.diff")
        subprocess.run(
            [
                *("docker", "exec", "--workdir", REPOSITORY_DIRECTORY),
                *(self.container_name, "git", "apply", "--whitespace=nowarn"),
                "/tmp/change.diff",
            ],
            check=True,
            capture_output=True,
        )
        self.run_script(
            script=f"""rm /tmp/change.diff
            git add -A
            git commit -q -m {state}
            git tag --force {state}"""
        )

    def switch(self, *, state: CodeState) -> None:
        """
        Bring the project's files to a recorded state.
        """
        self.run_script(script=f"git checkout -q -f {state} && git clean -fdq")

    def remove(self) -> None:
        """
        Stop and delete it.
        """
        subprocess.run(
            ["docker", "rm", "--force", self.container_name],
            check=True,
            capture_output=True,
        )
