"""
The errors raised for what is handed to git.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException

from basstler.credential_redaction import CredentialRedaction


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
