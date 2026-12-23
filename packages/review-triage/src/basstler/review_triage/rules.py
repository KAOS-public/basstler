"""
The rules of the review triage, and how a project and the command line choose them.
"""

from __future__ import annotations

from enum import StrEnum

# %% the rules


class TriageRule(StrEnum):
    """
    A rule widening what the triage counts as mechanical.
    """

    MODULE_DOCUMENTATION = "module-documentation"
    """
    Any change to the documentation at the top of a module is mechanical.
    """
