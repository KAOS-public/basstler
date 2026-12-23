"""
The page that shows a person every place a rule would change.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property

from basstler.class_property import classproperty
from basstler.code_learning.checks import PlaceChange, RepositoryRun
from basstler.code_rules.locations import CodeRulesPackageLocation
from basstler.render_common import TemplatePage


@dataclass(frozen=True, kw_only=True)
class PlaceGroup:
    """
    Places that look alike.
    """

    outline: str
    """
    What their code has in common.
    """

    places: tuple[PlaceChange, ...]
    """
    The places.
    """

    is_rare: bool
    """
    Whether so few places look like this that each is worth a look.
    """


@dataclass(frozen=True, kw_only=True)
class RulePlacesPage(TemplatePage):
    """
    Every place a rule would change as code before and after, those alike together and
    the rarest first.
    """

    title: str
    """
    What the page is called.
    """

    rule_source: str
    """
    The rule as code.
    """

    run: RepositoryRun
    """
    What the rule does.
    """

    rare_share: float = 0.05
    """
    A group with at most this share of all places, and not all of them, is rare.
    """

    @classproperty
    def template(cls) -> str:
        return CodeRulesPackageLocation.RULE_PLACES_TEMPLATE.name

    @cached_property
    def groups(self) -> Sequence[PlaceGroup]:
        """
        The places by what they look like, the smallest group first.
        """
        by_outline: dict[str, list[PlaceChange]] = {}
        for place in self.run.places:
            by_outline.setdefault(place.outline, []).append(place)
        most = max(1.0, self.rare_share * len(self.run.places))
        return [
            PlaceGroup(
                outline=outline,
                places=tuple(places),
                is_rare=len(places) <= most and len(by_outline) > 1,
            )
            for outline, places in sorted(
                by_outline.items(), key=lambda group: (len(group[1]), group[0])
            )
        ]

    def render(self) -> str:
        """
        :return: The page's HTML.
        """
        return self.render_template(
            title=self.title,
            rule_source=self.rule_source,
            run=self.run,
            groups=self.groups,
            problems=self.run.problems(),
            changed_file_count=len({place.path for place in self.run.places}),
        )
