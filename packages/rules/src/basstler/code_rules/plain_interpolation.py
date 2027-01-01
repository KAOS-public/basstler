"""
The pattern of a value interpolated in an f-string as it is, which the checkers of text
built from paths share.
"""

from __future__ import annotations

from dataclasses import dataclass

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern

# %% the pattern


@dataclass(frozen=True, kw_only=True)
class PlainInterpolation(CodePattern):
    """
    An f-string field interpolating a value as it is, unconverted and unformatted.

        >>> PlainInterpolation.sources_in(source="f'{path} {path!r} {path:>9} {path=}'")
        ['{path}']
    """

    @classproperty
    def matcher(cls) -> matchers.FormattedStringExpression:
        return matchers.FormattedStringExpression(
            conversion=None, format_spec=None, equal=None
        )
