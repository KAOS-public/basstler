"""Helpers that several test files share."""

import pytest

from errors import TextError
from render import render


def error_of(text, width=60):
    with pytest.raises(TextError) as raised:
        render(text, width)
    return str(raised.value)
