"""
What has a title.
"""

from __future__ import annotations

from abc import abstractmethod

from basstler.class_property import classproperty


class HasTitle:
    """
    Something with a title, which a subclass holds as a field or works out as a
    property.
    """

    title: str
    """
    What people know it by.
    """


class HasTopicTitle(HasTitle):
    """
    A class titled by the topic it covers.
    """

    @classproperty
    @abstractmethod
    def topic_words(cls) -> list[str]:
        """
        The words of the topic, an acronym such as ``CI`` counting as one word.
        """

    @classproperty
    def title(cls) -> str:
        """
        The words of the topic in sentence case, keeping acronyms in capitals, as ``CI
        pipeline``.
        """
        first_word, *other_words = cls.topic_words
        return " ".join(
            [
                first_word,
                *(word if word.isupper() else word.lower() for word in other_words),
            ]
        )
