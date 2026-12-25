"""
The words the owner's page uses for the policy's areas.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.recommender.priority_policy import PriorityPolicy

PHD_WORD = "PhD"
"""
What the page calls the one area with a least share.
"""

OWN_TOOLS_WORD = "own tools"
"""
What the page calls the one area with a most share.
"""


@dataclass(frozen=True, kw_only=True)
class AreaWords:
    """
    The page's word for each focus area.
    """

    policy: PriorityPolicy
    """
    The policy declaring the areas.
    """

    @property
    def word_by_area_name(self) -> dict[str, str]:
        """
        Each area's word, its own name where the page has no other.
        """
        words = {name: name for name in self.policy.focus_area_names}
        for target, word in (
            (self.policy.leading_target, PHD_WORD),
            (self.policy.capped_target, OWN_TOOLS_WORD),
        ):
            if target is not None:
                words[target.focus_area_name] = word
        return words

    def word_of(self, *, area_name: str | None) -> str:
        """
        :param area_name: An area, ``None`` for work serving none.
        :return: The page's word for it.
        """
        return self.word_by_area_name.get(area_name, "no area")

    def area_named(self, *, word: str | None) -> str | None:
        """
        :param word: A word of the page, whichever letter case it is written in.
        :return: The area it means, ``None`` when it means none.
        """
        if word is None:
            return None
        area_by_word = {
            known.casefold(): name
            for name, area_word in self.word_by_area_name.items()
            for known in (name, area_word)
        }
        return area_by_word.get(word.casefold())
