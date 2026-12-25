"""
Text a private file says to the owner on their page.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator

from basstler.recommender.exceptions import OwnerNotAddressed
from basstler.regular_expression import RegularExpression

# %% how it addresses them

OWNER_AS_SOMEONE_ELSE = RegularExpression.whole_word(
    text="the owner"
).case_insensitive()
"""
How a text speaks of the owner as if somebody else read it.
"""


def refuse_owner_as_someone_else(text: str) -> str:
    """
    :param text: A text as read.
    :raises OwnerNotAddressed: If it speaks of the owner instead of to them.
    :return: The same text.
    """
    if OWNER_AS_SOMEONE_ELSE.compiled().search(text):
        raise OwnerNotAddressed(text=text)
    return text


type TextToOwner = Annotated[str, AfterValidator(refuse_owner_as_someone_else)]
"""
A text the page shows as it is written, which calls the owner "you".
"""
