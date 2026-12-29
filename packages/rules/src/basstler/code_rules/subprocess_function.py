"""
The pattern of a :mod:`subprocess` function, which the checkers of commands and of their
output share.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern
from basstler.code_modification.references import ReferenceTo

# %% the pattern


@dataclass(frozen=True, kw_only=True)
class SubprocessFunction(CodePattern):
    """
    A function of :mod:`subprocess`, whichever way the file imports it, the module
    itself, or a call of one.

        >>> SubprocessFunction.sources_in(source="import subprocess; subprocess.run(command)")
        ['subprocess.run(command)', 'subprocess.run', 'subprocess']
    """

    @classproperty
    def matcher(cls) -> matchers.MatchMetadataIfTrue:
        return ReferenceTo(qualified_name=subprocess.__name__).matcher
