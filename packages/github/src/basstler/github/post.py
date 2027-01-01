"""
The bodies basstler posts on GitHub as issues and comments, each declared once as a
class whose titled sections render its Markdown and read it back.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Self

from basstler.class_name import ClassNameWords
from basstler.class_property import classproperty
from basstler.github.exceptions import (
    PostKindMismatch,
    SectionlessPostField,
    BodyIsNotAKnownTemplate,
)
from basstler.github.locations import GitHubTemplate
from basstler.github.repository import HasRepository
from basstler.github.wire_form import WireForm
from basstler.json_model import ValidatedJSONModel
from basstler.render_common import TemplatePage

MAXIMUM_BODY_LENGTH = 65_536
"""
The most characters GitHub accepts in the body of an issue or a comment.
"""

# %% markers


class GitHubPostMarker(StrEnum):
    """
    The two ends of the hidden line every post opens with, around its kind.
    """

    OPENING = "<!-- basstler:"
    CLOSING = " -->"


# %% sections


@dataclass(frozen=True, kw_only=True)
class PostSection:
    """
    The title of one part of a post, annotating the field that holds the part's text.
    """

    label: str
    """
    The section's title, as its heading shows it.
    """

    @property
    def heading(self) -> str:
        """
        The line the section's text follows, as GitHub writes an issue form's answers.
        """
        return f"### {self.label}"


@dataclass(frozen=True, kw_only=True)
class FilledSection(PostSection):
    """
    A section with the text a post holds in it.
    """

    text: str
    """
    Its text, in Markdown.
    """


# %% posts


class GitHubPost(ValidatedJSONModel, TemplatePage, ABC):
    """
    A body basstler posts on GitHub, whose fields are the texts of its sections, each
    annotated with its :class:`PostSection`; a field that may be ``None`` is a section
    the post may leave out.
    """

    @classproperty
    def kind(cls) -> str:
        """
        The name of the post's template in its :attr:`marker`: the words of its class
        name before ``Post``, in lower case and joined by hyphens.

        .. note:: A class renamed once posts of it exist keeps its old name as its kind.
        """
        words = ClassNameWords.split(name=cls.__name__.removesuffix("Post"))
        return "-".join(word.lower() for word in words)

    @classproperty
    def template(cls) -> str:
        return GitHubTemplate.POST.name

    @classproperty
    def marker(cls) -> str:
        """
        The hidden line every post of this kind opens with.
        """
        return f"{GitHubPostMarker.OPENING}{cls.kind}{GitHubPostMarker.CLOSING}"

    @classproperty
    def sections(cls) -> dict[str, PostSection]:
        """
        Each section, by the name of the field holding its text, in rendering order.

        :raises SectionlessPostField: If a field is annotated with no section.
        """
        sections = {}
        for name, field_info in cls.__pydantic_fields__.items():
            annotations = [
                annotation
                for annotation in field_info.metadata
                if isinstance(annotation, PostSection)
            ]
            if not annotations:
                raise SectionlessPostField(post=cls.__name__, field_name=name)
            sections[name] = annotations[0]
        return sections

    @property
    def markdown(self) -> str:
        """
        The post as it is sent: its marker, then each section it holds under its
        heading.
        """
        texts = self.to_json()
        return self.render_template(
            marker=self.marker,
            sections=[
                FilledSection(label=section.label, text=texts[name])
                for name, section in self.sections.items()
                if texts[name] is not None
            ],
        )

    @staticmethod
    def is_marked(*, markdown: str) -> bool:
        """
        :param markdown: A body posted on GitHub.
        :return: Whether it opens with a marker, after any blank space, so a post is not taken for something else.
        """
        return markdown.lstrip().startswith(GitHubPostMarker.OPENING)

    @classmethod
    def opens_with_marker(cls, *, markdown: str) -> bool:
        """
        :param markdown: A body posted on GitHub.
        :return: Whether it is a post of this kind.
        """
        return markdown.splitlines()[:1] == [cls.marker]

    @classmethod
    def from_markdown(cls, *, markdown: str) -> Self:
        """
        Read a post back, taking its sections in the order the post declares them, so a
        section's text may hold the heading of its own or of an earlier one.

        :param markdown: A body posted on GitHub.
        :return: The post it renders.
        :raises PostKindMismatch: If the body does not open with this kind's marker.
        :raises pydantic.ValidationError: If it lacks a section the post must hold.
        """
        if not cls.opens_with_marker(markdown=markdown):
            raise PostKindMismatch(kind=cls.kind)
        lines = markdown.splitlines()
        heading_lines: dict[str, int] = {}
        unread_from = 0
        for name, section in cls.sections.items():
            if section.heading in lines[unread_from:]:
                heading_lines[name] = lines.index(section.heading, unread_from)
                unread_from = heading_lines[name] + 1
        section_ends = [*heading_lines.values(), len(lines)][1:]
        texts = {
            name: "\n".join(lines[heading_line + 1 : section_end]).strip()
            for (name, heading_line), section_end in zip(
                heading_lines.items(), section_ends, strict=True
            )
        }
        return cls.from_json(data=texts)


# %% the wire form of a body


@dataclass(frozen=True, kw_only=True)
class PostMarkdown(WireForm[GitHubPost]):
    """
    A field annotation sending a :class:`GitHubPost` as its Markdown, refusing any other
    body.
    """

    def read(self, *, value: Any, read: HasRepository | None) -> GitHubPost:
        raise BodyIsNotAKnownTemplate(given_type=type(value).__name__)

    def write(self, *, owned: GitHubPost) -> str:
        return owned.markdown
