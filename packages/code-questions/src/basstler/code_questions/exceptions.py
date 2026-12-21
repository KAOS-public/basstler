"""
The errors asking about a commit's code can end in.
"""

from __future__ import annotations

from dataclasses import dataclass

from krrood.exceptions import DataclassException


@dataclass
class NameNotInCatalogue(DataclassException, LookupError):
    """
    Raised when a question names something the commit neither defines nor refers to.
    """

    qualified_name: str
    """
    The name asked about.
    """

    similar_names: tuple[str, ...]
    """
    The qualified names ending in the same last name.
    """

    def error_message(self) -> str:
        return f"the commit neither defines nor refers to {self.qualified_name!r}"

    def suggest_correction(self) -> str:
        if not self.similar_names:
            return "give the full dotted path it is defined or imported by"
        return f"give its full dotted path: {' or '.join(self.similar_names)}"
