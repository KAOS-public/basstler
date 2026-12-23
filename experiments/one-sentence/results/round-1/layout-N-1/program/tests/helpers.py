"""What several test files use to render texts."""
import pytest

from errors import TextError
from render import render


def printed(text, width=40):
    """Return the printed lines of the text."""
    return render(text, width=width).splitlines()


def error_of(text, width=40):
    """Return the message of the error the text has."""
    with pytest.raises(TextError) as caught:
        render(text, width=width)
    return str(caught.value)
