"""
The failures of reading a branch.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.credential_redaction import CredentialRedaction
from basstler.locations import PluginLocation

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
