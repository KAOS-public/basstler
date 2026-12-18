"""
Reading one REST resource of a repository into the model of its type, and writing a
resource or a setting with the step that takes it by hand when GitHub refuses.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from basstler.class_property import classproperty
from basstler.github.client import GitHubAttemptReader, GitHubResponse, RepositoryWrite
from basstler.github.repository import HasRepository
from basstler.github.user_steps import UserStep
from basstler.json_model import ValidatedJSONModel
from basstler.type_binding import TypeBinding

# %% reading a resource


@dataclass(frozen=True)
class ResourceReading[ResourceType: ValidatedJSONModel]:
    """
    GitHub's answer to one read, with the resource parsed when it was served.
    """

    response: GitHubResponse
    """
    GitHub's answer.
    """

    resource: ResourceType | None
    """
    The resource read, ``None`` when GitHub refused or found none.
    """


@dataclass(frozen=True)
class RepositoryRead[ResourceType: ValidatedJSONModel](HasRepository, TypeBinding, ABC):
    """
    A read of one REST resource of a repository, bound to the model the resource parses
    into.
    """

    @property
    @abstractmethod
    def path(self) -> str:
        """
        The resource's REST path.
        """

    @classproperty
    def resource_type(cls) -> type[ResourceType]:
        """
        The model this read is bound to.
        """
        return cls.bound_type_argument(RepositoryRead)

    def parse(self, body: Any) -> ResourceType:
        """
        :param body: GitHub's answer, served.
        :return: The resource it describes.
        """
        return self.resource_type.from_json(body, self)

    def attempt(self, client: GitHubAttemptReader) -> ResourceReading[ResourceType]:
        """
        :param client: Reads the repository.
        :return: GitHub's answer, with the resource parsed when it was served.
        """
        response = client.attempt_get(self.path)
        if response.failure is not None:
            return ResourceReading(response, None)
        return ResourceReading(response, self.parse(response.body))


# %% writing a resource


class ResourceWrite[ResourceType: ValidatedJSONModel](
    TypeBinding, RepositoryWrite, ABC
):
    """
    A change to one resource of a repository, bound to the model of the resource it
    changes.
    """

    @classproperty
    def resource_type(cls) -> type[ResourceType]:
        """
        The model of the resource this write changes.
        """
        return cls.bound_type_argument(ResourceWrite)


class SettingWrite[ResourceType: ValidatedJSONModel](ResourceWrite[ResourceType], ABC):
    """
    A change to one setting of a repository, which the user can make by hand where
    GitHub refuses it.
    """

    @property
    @abstractmethod
    def manual_step(self) -> UserStep:
        """
        The same change, as the step the user takes when GitHub refuses the write.
        """
