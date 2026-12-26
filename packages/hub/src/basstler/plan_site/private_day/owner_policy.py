"""
The priority policy the owner's own day is ordered by.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.plan_site.checkout_registry import CheckoutRegistry
from basstler.plan_site.exceptions import RegistryFileMissing
from basstler.plan_site.local_repositories import RepositorySelection
from basstler.plan_site.locations import PrivateFolderLocation
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class OwnerPolicy:
    """
    The policy of the owner's private folder, or else the one of the registry.
    """

    private_folder: Path
    """
    The folder with the owner's private inputs.
    """

    selection: RepositorySelection
    """
    The repositories, with the registry.
    """

    @property
    def own_file(self) -> Path:
        """
        Where the owner may keep a policy nobody else reads.
        """
        return self.private_folder / PrivateFolderLocation.PRIORITY_POLICY

    @property
    def policy(self) -> PriorityPolicy | None:
        """
        The policy, ``None`` when neither place holds one.

        :raises RegistryUnreadableError: If the registry cannot be read.
        :raises pydantic.ValidationError: If the policy breaks a rule of the policy.
        """
        if self.own_file.exists():
            return PriorityPolicy.from_yaml(text=TextFile(path=self.own_file).read())
        return self.selection.priority_policy()

    def written_file(self) -> Path:
        """
        :raises NoRegistryNamed: If the folder holds no policy and no registry is named.
        :raises RegistryFileMissing: If neither place holds a policy.
        :raises RegistryUnreadableError: If the registry cannot be read.
        :raises pydantic.ValidationError: If the policy breaks a rule of the policy.
        :return: A file of the private folder that holds the policy.
        """
        if self.own_file.exists():
            return self.own_file
        policy = self.selection.priority_policy()
        if policy is None:
            raise RegistryFileMissing(
                registry=self.selection.registry
                or CheckoutRegistry.registry_of_working_directory(),
                path=RecommenderProjectLocation.PRIORITY_POLICY,
            )
        copy = self.private_folder / PrivateFolderLocation.REGISTRY_POLICY
        copy.parent.mkdir(exist_ok=True)
        TextFile(path=copy).write_whole(text=policy.render())
        return copy
