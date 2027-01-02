"""
Calls over several lines, the last of them a weakness.
"""

from __future__ import annotations

import subprocess

import requests


def start(command: str) -> int:
    return subprocess.run(
        command,
        check=True,
    ).returncode


def start_naming_the_shelf(command: str) -> tuple[str, int]:
    return "Bücher", subprocess.call(
        command,
        close_fds=True,
    )


def fetch(address: str) -> bytes:
    return requests.get(
        address,
        timeout=30,
    ).content


def read_output(command: str) -> str:
    return subprocess.run(
        command,
        shell=True,
        encoding="utf-8",
    ).stdout.replace(
        "\r\n",
        "\n",
    )
