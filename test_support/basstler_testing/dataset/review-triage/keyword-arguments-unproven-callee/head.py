"""
Greets through whichever of two functions is given.
"""

from __future__ import annotations


def greeted(chosen, fallback, person):
    return (chosen or fallback)(person=person)
