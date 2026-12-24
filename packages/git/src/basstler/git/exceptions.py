"""
The errors raised for what is handed to git and for reading a branch.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.credential_redaction import CredentialRedaction
from basstler.locations import PluginLocation

# %% a setting for one run


@dataclass(kw_only=True)
class SettingKeyWithEqualsSign(DataclassException, ValueError):
    """
    Raised for a one-run git setting whose key git would end at an equals sign.
    """

    key: str
    """
    The setting's key.
    """

    def error_message(self) -> str:
        key = CredentialRedaction.from_environment().redacted(text=self.key)
        return f"git cannot take {key!r} for one run: it would end the key at its '='"

    def suggest_correction(self) -> str:
        return "write the setting to a git configuration file instead"


# %% the personal-notes branch


@dataclass(kw_only=True)
class NotesBranchMissingError(DataclassException, RuntimeError):
    """
    Raised when no remote tried holds the personal-notes branch.
    """

    branch: str
    """
    The personal-notes branch that was looked for.
    """

    attempted_remotes: tuple[str, ...]
    """
    Every remote it was fetched from, in order.
    """

    def error_message(self) -> str:
        return CredentialRedaction.from_environment().redacted(
            text=f"branch '{self.branch}' doesn't exist yet (tried: "
            f"{', '.join(self.attempted_remotes)})"
        )

    def suggest_correction(self) -> str:
        return f"run {PluginLocation.PERSONAL_NOTES_BRANCH_CREATION_SCRIPT.path_under_exported_root} first"
