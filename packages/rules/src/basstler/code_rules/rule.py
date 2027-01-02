"""
The rules agents follow and the sections of ``AGENTS.md`` that list them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import PurePosixPath
from types import ModuleType
from typing import Any

from basstler.class_name import ClassNameWords
from basstler.class_property import classproperty
from basstler.code_rules.checker import CodeRuleChecker
from basstler.code_rules.configurable_checker import ConfigurableChecker
from basstler.code_rules.settings import CodeRulesSettings

# %% code named by rules


@dataclass(frozen=True, kw_only=True)
class CodeReference:
    """
    A module, class or function a rule names, rendered as inline Markdown code, so the
    rule follows a rename of it.
    """

    target: ModuleType | type | Callable[..., Any]
    """
    The object the rule names.
    """

    public_module: ModuleType | None = None
    """
    The module the object is imported from, where that is not the module defining it.
    """

    @property
    def path(self) -> str:
        """
        The import path of the object, as inline code.
        """
        if isinstance(self.target, ModuleType):
            return f"`{self.target.__name__}`"
        module = self.public_module or self.target
        module_name = (
            module.__name__ if isinstance(module, ModuleType) else module.__module__
        )
        return f"`{module_name}.{self.target.__qualname__}`"


# %% rules


@dataclass(frozen=True)
class AgentRule:
    """
    One rule agents follow, rendered as a Markdown list item.
    """

    statement: str
    """
    The rule itself.
    """

    details: tuple[str, ...] = ()
    """
    The points that spell the rule out, rendered as a nested list below it.
    """

    checker: CodeRuleChecker | None = None
    """
    The checker finding the code that breaks the rule; ``None`` for a rule no checker
    enforces.
    """

    def configured_by(self, *, settings: CodeRulesSettings) -> AgentRule:
        """
        :param settings: What a project states for the check of its code.
        :return: The rule as that project follows it, its text and checker alike.
        """
        if not isinstance(self.checker, ConfigurableChecker):
            return self
        checker = self.checker.configured_by(settings=settings)
        return AgentRule(
            statement=checker.statement, details=self.details, checker=checker
        )


# %% sections


class Section(AgentRule, Enum):
    """
    A section of ``AGENTS.md`` on one topic, whose members are the rules it lists.

    Its name is the topic followed by ``Rules``. A section nested under another
    overrides :attr:`parent` to return it.
    """

    @classproperty
    def parent(cls) -> type[Section] | None:
        """
        The section this one is nested under; none for a top-level section.
        """
        return None

    @classproperty
    def title(cls) -> str:
        """
        The text of the section's heading: the words of the topic in sentence case,
        keeping acronyms such as ``CI`` in capitals, as ``CI pipeline`` for
        ``CIPipelineRules``.
        """
        first_word, *other_words = ClassNameWords.split(
            name=cls.__name__.removesuffix("Rules")
        )
        return " ".join(
            [
                first_word,
                *(word if word.isupper() else word.lower() for word in other_words),
            ]
        )

    @classproperty
    def subsections(cls) -> list[type[Section]]:
        """
        The sections nested directly under this one, in definition order.
        """
        return [
            section for section in Section.__subclasses__() if section.parent is cls
        ]

    @classproperty
    def descendants(cls) -> list[type[Section]]:
        """
        This section and every section nested under it, at any depth.
        """
        return [
            cls,
            *(
                descendant
                for subsection in cls.subsections
                for descendant in subsection.descendants
            ),
        ]

    @property
    def qualified_name(self) -> str:
        """
        The rule's name after its section's, such as
        ``DocumentationRules.SHORT_DOCSTRINGS``.
        """
        return f"{type(self).__qualname__}.{self.name}"

    @classproperty
    def checked_rules(cls) -> tuple[Section, ...]:
        """
        Every rule in this section and the sections nested under it that has a checker.
        """
        return tuple(
            rule
            for section in cls.descendants
            for rule in section
            if rule.checker is not None
        )

    @classmethod
    def enabled_rules(cls, *, disabled_rules: tuple[Section, ...]) -> list[Section]:
        """
        :param disabled_rules: The rules a project does not follow.
        :return: The other rules of this section, without those of nested sections.
        """
        return [rule for rule in cls if rule not in disabled_rules]

    @classmethod
    def enabled_subsections(
        cls, *, disabled_rules: tuple[Section, ...]
    ) -> list[type[Section]]:
        """
        :param disabled_rules: The rules a project does not follow.
        :return: The sections nested directly under this one that hold another rule,
            themselves or in a section nested under them.
        """
        return [
            subsection
            for subsection in cls.subsections
            if subsection.has_enabled_rules(disabled_rules=disabled_rules)
        ]

    @classmethod
    def has_enabled_rules(cls, *, disabled_rules: tuple[Section, ...]) -> bool:
        """
        :param disabled_rules: The rules a project does not follow.
        :return: Whether this section or one nested under it holds another rule.
        """
        return any(
            section.enabled_rules(disabled_rules=disabled_rules)
            for section in cls.descendants
        )

    @classproperty
    def depth(cls) -> int:
        """
        How deeply the section is nested, counting a top-level section as depth 1.
        """
        return 1 if cls.parent is None else cls.parent.depth + 1

    @classproperty
    def heading(cls) -> str:
        """
        The section's heading as a line of Markdown.
        """
        return f"{'#' * cls.depth} {cls.title}"

    @classproperty
    def source_path(cls) -> PurePosixPath:
        """
        The path of the module declaring the section, relative to the directory its top-
        level package or module lies in, written with forward slashes on every platform.
        """
        return PurePosixPath(*cls.__module__.split(".")).with_suffix(".py")
