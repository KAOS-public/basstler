"""
YAML documents the personal-notes branch holds, and the store that reads and writes one.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Self

import yaml

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.github.repository_resources import TypeBinding
from basstler.json_model import ValidatedJSONModel
from basstler.git.personal_notes import PersonalNotesBranch, PersonalNotesLocation
from basstler.personal_notes.branch import (
    NotesBranchWriter,
    NotesEdit,
    NotesFileChanges,
    NotesWriteOutcome,
)
from basstler.shell_configuration import FetchedBranchReference
from basstler.text_file import TextFile
from basstler.git_vocabulary.option import GitOption

# %% the document


class NotesDocument(ValidatedJSONModel):
    """
    A YAML document of the notes branch, which reads as its defaults where there is no
    file.
    """

    @classmethod
    def from_yaml(cls, *, text: str) -> Self:
        """
        :param text: The document's YAML; empty when there is no file.
        :raises pydantic.ValidationError: If the YAML does not hold a valid document.
        :return: The document it holds.
        """
        return cls.from_json(data=yaml.safe_load(text) or {})

    @classmethod
    def from_file(cls, *, path: Path) -> Self:
        """
        :param path: Where the document's file is, or would be.
        :raises pydantic.ValidationError: If the file does not hold a valid document.
        :return: The document it holds; its defaults if there is no such file.
        """
        return cls.from_yaml(text=TextFile(path=path).read() if path.exists() else "")

    def render(self) -> str:
        """
        :return: The document's YAML.
        """
        return yaml.safe_dump(
            self.to_json(),
            sort_keys=False,
            allow_unicode=True,
            width=92,
        )


@dataclass(frozen=True, kw_only=True)
class NotesDocumentChange[DocumentType: NotesDocument](NotesEdit):
    """
    A change made to a document as the branch it is saved to holds it, never to a copy
    read before.
    """

    path: PurePosixPath
    """
    The document's path, relative to the notes branch's root.
    """

    document_type: type[DocumentType]
    """
    The model the document parses into.
    """

    change: Callable[[DocumentType], DocumentType]
    """
    Gives the document the branch is to hold for the one it holds.
    """

    def apply(self, *, root: Path) -> None:
        held = self.document_type.from_file(path=root / self.path)
        changed = self.change(held)
        if changed != held:
            NotesFileChanges(changes={self.path: changed.render()}).apply(root=root)


# %% the store


@dataclass(frozen=True, kw_only=True)
class NotesDocumentStore[DocumentType: NotesDocument](TypeBinding, ABC):
    """
    Reads and writes one document on a notes branch, bound to the document's model.
    """

    branch: PersonalNotesBranch
    """
    The notes branch holding the document.
    """

    @classproperty
    @abstractmethod
    def document_path(cls) -> PurePosixPath:
        """
        The document's path, relative to the notes branch's root.
        """

    @classproperty
    def document_type(cls) -> type[DocumentType]:
        """
        The model this store's document parses into.
        """
        return cls.bound_type_argument(generic_base=NotesDocumentStore)

    @classmethod
    def from_project_root(cls, *, project_root: Path) -> Self:
        """
        :param project_root: The clone whose settings say where the notes are.
        :return: The store over that clone's notes branch.
        """
        return cls(
            branch=PersonalNotesBranch(
                location=PersonalNotesLocation.resolve(
                    project_root=project_root, environment=os.environ
                ),
                git=GitCommandRunner(working_directory=project_root),
            )
        )

    def has_fetched_document(self) -> bool:
        """
        :return: Whether the notes branch, as last fetched, holds the document's file.
        """
        file = FetchedBranchReference.PERSONAL_NOTES.file_at(path=self.document_path)
        return self.branch.git.attempt(
            GitSubcommand.CAT_FILE, GitOption.OBJECT_EXISTS, file
        ).succeeded

    def read_fetched(self) -> DocumentType:
        """
        :return: The document on the notes branch as last fetched; its defaults if the
            branch holds no such file.
        """
        if not self.has_fetched_document():
            return self.document_type()
        file = FetchedBranchReference.PERSONAL_NOTES.file_at(path=self.document_path)
        return self.document_type.from_yaml(
            text=self.branch.git.run(GitSubcommand.SHOW, file)
        )

    def read(self) -> DocumentType:
        """
        Fetch the notes branch, then read its document.

        :raises NotesBranchMissingError: If no remote has the notes branch.
        :return: The latest document.
        """
        self.branch.fetch()
        return self.read_fetched()

    def edit(
        self, *, change: Callable[[DocumentType], DocumentType]
    ) -> NotesDocumentChange[DocumentType]:
        """
        :param change: Gives the document the branch is to hold for the one it holds.
        :return: The edit of the notes branch that makes that change.
        """
        return NotesDocumentChange(
            path=self.document_path, document_type=self.document_type, change=change
        )

    def update(
        self, *, change: Callable[[DocumentType], DocumentType], message: str
    ) -> NotesWriteOutcome:
        """
        Change the document the notes branch holds and push it.

        :param change: Gives the document the branch is to hold for the one it holds.
        :param message: The commit message.
        :raises NotesRepositoryNotSavedToError: If the repository the notes are kept in
            cannot be read, since its document may differ from any copy.
        :return: Whether anything was pushed.
        """
        return NotesBranchWriter(branch=self.branch).write(
            edit=self.edit(change=change), message=message
        )

    def write(self, *, document: DocumentType, message: str) -> NotesWriteOutcome:
        """
        Replace the document on the notes branch and push it.

        :param document: The document the branch is to hold.
        :param message: The commit message.
        :return: Whether anything was pushed.
        """
        return NotesBranchWriter(branch=self.branch).write(
            edit=NotesFileChanges(changes={self.document_path: document.render()}),
            message=message,
        )
