"""The one way a call is refused."""

from __future__ import annotations

from typing import Any


class Refusal(Exception):
    """A call that cannot be carried out; it leaves everything as it was."""

    def __init__(self, code: str, **details: Any) -> None:
        super().__init__(code)
        self.code = code
        """The text after ``error`` in the answer."""
        self.details = details
        """The further keys of the answer."""

    def answer(self) -> dict[str, Any]:
        """The answer object for this refusal."""
        return {"error": self.code, **self.details}
