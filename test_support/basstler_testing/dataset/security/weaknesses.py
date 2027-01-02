"""
Weaknesses next to the safe way to do the same.
"""

from __future__ import annotations

import hashlib
import subprocess
from enum import StrEnum

import yaml


class SettingName(StrEnum):
    """
    The names of settings, no secrets.
    """

    TOKEN = "ACCESS_TOKEN"


def run_in_a_shell(command: str) -> int:
    return subprocess.run(command, shell=True).returncode  # violation


def run_without_a_shell(arguments: list[str]) -> int:
    return subprocess.run(["git", *arguments]).returncode


def evaluate(text: str) -> object:
    return eval(text)  # violation


def load_any_object(text: str) -> object:
    return yaml.load(text, Loader=yaml.Loader)  # violation


def load_plain_data(text: str) -> object:
    return yaml.safe_load(text)


def weak_digest(content: bytes) -> str:
    return hashlib.md5(content).hexdigest()  # violation


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
