"""
Invented situations of an orchestrator: the tool calls it made, written as the
transcript Claude Code would keep of them, and the standing that is right for them.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from string import Template
from typing import Annotated, Any, Literal
from uuid import UUID, uuid5

from pydantic import Field

from basstler.json_model import ValidatedJSONModel
from basstler.orchestration.standing.answers.memory import AnswerMemoryFile
from basstler.orchestration.standing.sessions.judgement import StandingState
from basstler.orchestration.standing.orchestrator import Orchestrator
from basstler.orchestration.standing.transcript import OrchestratorTranscript
from basstler.session_tool import ArtifactTool, CloudSessionTool, SessionTool
from basstler.text_file import TextFile

from basstler_testing.constants.paths import OrchestratorSituationLocation

IDENTIFIER_NAMESPACE = UUID("00000000-0000-4000-8000-000000000000")
"""
What the invented identifiers of blocks and events are derived from.
"""

# %% the orchestrator whose calls are written down


@dataclass(kw_only=True)
class SimulatedOrchestrator:
    """
    An orchestrator taking the steps of a situation, whose calls end up in a transcript.
    """

    directory: Path
    """
    Where its transcript and its memory of answers are kept.
    """

    now: datetime
    """
    When the situation is judged, which is when it runs the command last.
    """

    shown_references: dict[str, str] = field(default_factory=dict)
    """
    What the command last printed to confirm each item's answer by.
    """

    raw_results: list[str] = field(default_factory=list)
    """
    The text of every tool result it received, in order.
    """

    @property
    def session(self) -> Orchestrator:
        """
        The orchestrator as the commands see it.
        """
        return Orchestrator(
            transcript=OrchestratorTranscript(path=self.transcript_path),
            memory_file=AnswerMemoryFile(path=self.directory / "answers.json"),
        )

    @property
    def transcript_path(self) -> Path:
        """
        Where its transcript is written.
        """
        return self.directory / "orchestrator.jsonl"

    def invented_identifier(self, *, subject: str) -> str:
        """
        :param subject: What the identifier is of.
        :return: An identifier no other subject of this orchestrator shares.
        """
        return uuid5(IDENTIFIER_NAMESPACE, f"{len(self.raw_results)} {subject}").hex

    def record_call(
        self,
        *,
        tool: SessionTool,
        arguments: dict[str, Any],
        at: datetime,
        text: str,
        kept_in_file: bool = False,
        content: str | list[dict[str, str]] | None = None,
    ) -> None:
        """
        Write one tool call and its result at the end of the transcript.

        :param tool: The tool called.
        :param arguments: Its arguments.
        :param at: When its result arrived.
        :param text: The result's whole text.
        :param kept_in_file: Whether Claude Code put the text in a file instead.
        :param content: What the transcript holds in the text's place, ``None`` for one
            block of it.
        """
        identifier = f"toolu_{self.invented_identifier(subject=tool)}"
        if content is None:
            content = [{"type": "text", "text": text}]
        if kept_in_file:
            kept_path = self.directory / f"{identifier}.txt"
            TextFile(path=kept_path).write(text=text)
            content = Template(
                TextFile(path=OrchestratorSituationLocation.KEPT_IN_A_FILE.value).read()
            ).substitute(length=len(text), path=kept_path.as_posix())
        call = {"type": "tool_use", "id": identifier, "name": tool, "input": arguments}
        result = {
            "type": "tool_result",
            "tool_use_id": identifier,
            "content": content,
        }
        self.raw_results.append(text)
        self.write_entry(role="assistant", block=call, at=at)
        self.write_entry(role="user", block=result, at=at)

    def write_entry(self, *, role: str, block: dict[str, Any], at: datetime) -> None:
        """
        Write one message at the end of the transcript.

        :param role: Who the message is from.
        :param block: Its only block.
        :param at: When it was written.
        """
        self.write_line(
            line=json.dumps(
                {
                    "type": role,
                    "timestamp": at.isoformat(),
                    "message": {"role": role, "content": [block]},
                },
                ensure_ascii=False,
            )
        )

    def write_line(self, *, line: str) -> None:
        """
        :param line: What is written on one line at the end of the transcript.
        """
        earlier = (
            TextFile(path=self.transcript_path).read()
            if self.transcript_path.is_file()
            else ""
        )
        TextFile(path=self.transcript_path).write(text=f"{earlier}{line}\n")

    def record_session_tool_call(
        self,
        *,
        tool: CloudSessionTool,
        arguments: dict[str, Any],
        at: datetime,
        page: dict[str, Any],
        kept_in_file: bool = False,
    ) -> None:
        """
        :meth:`record_call` with a result wrapped as the cloud session tools do it.

        :param page: The JSON object the tool answers with.
        """
        wrapper = Template(
            TextFile(
                path=OrchestratorSituationLocation.UNTRUSTED_SESSION_DATA.value
            ).read()
        )
        note = (
            TextFile(path=OrchestratorSituationLocation.MORE_ROWS.value).read()
            if page.get("has_more")
            else ""
        )
        text = wrapper.substitute(
            nonce=self.invented_identifier(subject="nonce"),
            payload=json.dumps({"ccr": page}),
        )
        self.record_call(
            tool=tool,
            arguments=arguments,
            at=at,
            text=f"{text}{note}",
            kept_in_file=kept_in_file,
        )

    @staticmethod
    def documents_text(
        *,
        documents: list[dict[str, Any]],
        count: int | None = None,
        next_cursor: str = "",
    ) -> str:
        """
        :param documents: The documents of one page of a board.
        :param count: How many the page claims to hold, ``None`` for as many as it does.
        :param next_cursor: What the next page is asked for by.
        :return: The page as the artifact tool answers it.
        """
        wrapper = Template(
            TextFile(
                path=OrchestratorSituationLocation.UNTRUSTED_DOCUMENTS.value
            ).read()
        )
        return wrapper.substitute(
            nonce=uuid5(IDENTIFIER_NAMESPACE, "documents").hex,
            summary=json.dumps(
                {
                    "notice": "The documents follow in an untrusted-document tag.",
                    "count": len(documents) if count is None else count,
                    "nextCursor": next_cursor,
                }
            ),
            documents="\n".join(
                json.dumps(document, ensure_ascii=False) for document in documents
            ),
        )


# %% the steps a situation takes


class SituationStep(ValidatedJSONModel, ABC):
    """
    One thing the orchestrator did.
    """

    @abstractmethod
    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        """
        :param orchestrator: Who takes the step.
        """


class InventedSession(ValidatedJSONModel):
    """
    A row of an invented session list.
    """

    id: str
    """
    The session's id.
    """

    title: str
    """
    Its title.
    """

    status: str
    """
    Its status, without the prefix the tool writes.
    """

    bucket: str
    """
    Its status bucket, without the prefix the tool writes.
    """

    created: datetime
    """
    When it was created.
    """

    updated: datetime
    """
    When the list says it last changed.
    """

    task_summary: str | None = None
    """
    What it is said to work on.
    """

    recent_action: str | None = None
    """
    What it is said to have done last.
    """

    needs_action: str | None = None
    """
    What it is said to need from somebody.
    """

    @property
    def row(self) -> dict[str, Any]:
        """
        The session as the tool lists it.
        """
        summary = {
            key: text
            for key, text in (
                ("recent_action", self.recent_action),
                ("needs_action", self.needs_action),
            )
            if text is not None
        }
        return {
            "id": self.id,
            "title": self.title,
            "session_status": f"SESSION_STATUS_{self.status}",
            "created_at": self.created.isoformat(),
            "updated_at": self.updated.isoformat(),
            "origin": "SESSION_ORIGIN_CLAUDE_CODE_REMOTE",
            "tags": ["harbour"],
            **({"task_summary": self.task_summary} if self.task_summary else {}),
            **({"post_turn_summary": summary} if summary else {}),
            "unread": True,
            "environment_kind": "ENVIRONMENT_KIND_CLOUD",
            "parent_session_id": "session_01harbourmaster",
            "status_bucket": f"SESSION_STATUS_BUCKET_{self.bucket}",
        }


class ListSessionsStep(SituationStep):
    """
    The orchestrator listed the sessions it started.
    """

    kind: Literal["list_sessions"]
    """
    The step's tag.
    """

    at: datetime
    """
    When the list arrived.
    """

    sessions: list[InventedSession]
    """
    The sessions listed.
    """

    has_more: bool = False
    """
    Whether the list has further pages.
    """

    closed_sessions: int = 0
    """
    How many archived sessions follow those listed.
    """

    @property
    def archived_sessions(self) -> list[InventedSession]:
        """
        The :attr:`closed_sessions` further rows.
        """
        return [
            InventedSession(
                id=f"session_01closed{number}",
                title=f"Harbour: closed job number {number}",
                status="ARCHIVED",
                bucket="COMPLETED",
                created=self.at - timedelta(hours=number + 1),
                updated=self.at - timedelta(hours=number),
                recent_action="The job's work is pushed and nothing is left to do",
            )
            for number in range(1, self.closed_sessions + 1)
        ]

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        rows = [session.row for session in [*self.sessions, *self.archived_sessions]]
        orchestrator.record_session_tool_call(
            tool=CloudSessionTool.LIST_SESSIONS,
            arguments={"children": True, "limit": 100},
            at=self.at,
            page={
                "data": rows,
                **({"has_more": True} if self.has_more else {}),
                "first_id": rows[0]["id"],
                "last_id": rows[-1]["id"],
            },
        )


class InventedEvent(ValidatedJSONModel):
    """
    An event of an invented session.
    """

    shape: str
    """
    The template it is written from, without its suffix.
    """

    at: datetime
    """
    When it happened.
    """

    text: str = ""
    """
    What it says.
    """

    resets_at: datetime | None = None
    """
    When the usage limit it reports is lifted.
    """

    def payload(self, *, identifier: str) -> dict[str, Any]:
        """
        :param identifier: The event's identifier.
        :return: The event as the tool lists it.
        """
        shape_path = OrchestratorSituationLocation.EVENT_SHAPES / f"{self.shape}.json"
        return json.loads(
            Template(TextFile(path=shape_path).read()).substitute(
                at=self.at.isoformat(),
                uuid=identifier,
                text=json.dumps(self.text)[1:-1],
                resets_at=int(self.resets_at.timestamp()) if self.resets_at else 0,
            )
        )


class ListEventsStep(SituationStep):
    """
    The orchestrator read the newest events of a session.
    """

    kind: Literal["list_events"]
    """
    The step's tag.
    """

    at: datetime
    """
    When the events arrived.
    """

    session: str
    """
    The session read.
    """

    events: list[InventedEvent]
    """
    Its events, oldest first.
    """

    kept_in_file: bool = False
    """
    Whether the result was too long for the conversation.
    """

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        identifiers = [
            orchestrator.invented_identifier(subject=f"event {number}")
            for number in range(len(self.events))
        ]
        orchestrator.record_session_tool_call(
            tool=CloudSessionTool.LIST_SESSION_EVENTS,
            arguments={"session_id": self.session, "limit": 20},
            at=self.at,
            page={
                "data": [
                    event.payload(identifier=identifier)
                    for event, identifier in zip(self.events, identifiers, strict=True)
                ],
                "first_id": identifiers[0],
                "last_id": identifiers[-1],
            },
            kept_in_file=self.kept_in_file,
        )


class SendMessageStep(SituationStep):
    """
    The orchestrator sent a session a message.
    """

    kind: Literal["send_message"]
    """
    The step's tag.
    """

    at: datetime
    """
    When it was sent.
    """

    session: str
    """
    The session it went to.
    """

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        orchestrator.record_call(
            tool=CloudSessionTool.MESSAGE_SESSION,
            arguments={"session_id": self.session, "message": "Please go on."},
            at=self.at,
            text="Message delivered.",
        )


class ArchiveSessionStep(SituationStep):
    """
    The orchestrator archived a session.
    """

    kind: Literal["archive_session"]
    """
    The step's tag.
    """

    at: datetime
    """
    When it was archived.
    """

    session: str
    """
    The session archived.
    """

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        orchestrator.record_call(
            tool=CloudSessionTool.ARCHIVE_SESSION,
            arguments={"session_id": self.session},
            at=self.at,
            text="Session archived.",
        )


class InventedAnswer(ValidatedJSONModel):
    """
    An answer of the user on an invented board.
    """

    id: str
    """
    The board's item answered.
    """

    version: int
    """
    How often the answer was written.
    """

    option: str
    """
    The option chosen.
    """

    answered: datetime
    """
    When it was written last.
    """

    note: str = ""
    """
    What the user added.
    """

    @property
    def document(self) -> dict[str, Any]:
        """
        The answer as the tool lists it.
        """
        return {
            "id": self.id,
            "data": {
                "option": self.option,
                "note": self.note,
                "at": self.answered.isoformat(),
            },
            "version": self.version,
            "updatedAt": self.answered.isoformat(),
        }


class ListDocumentsStep(SituationStep):
    """
    The orchestrator read the user's answers on a board.
    """

    kind: Literal["list_documents"]
    """
    The step's tag.
    """

    at: datetime
    """
    When the answers arrived.
    """

    board: str
    """
    The board's artifact.
    """

    documents: list[InventedAnswer]
    """
    The answers on it.
    """

    next_cursor: str = ""
    """
    What the next page is asked for by, empty on the last one.
    """

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        orchestrator.record_call(
            tool=ArtifactTool.LIST_DOCUMENTS,
            arguments={"slug": self.board, "collection": "answers"},
            at=self.at,
            text=orchestrator.documents_text(
                documents=[answer.document for answer in self.documents],
                next_cursor=self.next_cursor,
            ),
        )


class ShowStandingStep(SituationStep):
    """
    The orchestrator ran the command.
    """

    kind: Literal["show_standing"]
    """
    The step's tag.
    """

    at: datetime
    """
    When it ran it.
    """

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        report = orchestrator.session.show_standing(now=self.at)
        orchestrator.shown_references |= {
            answer.item_identifier: answer.version.reference
            for answer in report.new_answers
        }


class ConfirmHandledStep(SituationStep):
    """
    The orchestrator confirmed that it acted on answers.
    """

    kind: Literal["confirm_handled"]
    """
    The step's tag.
    """

    board: str
    """
    The board they were given on.
    """

    answers: list[str]
    """
    The board's items whose answers it acted on.
    """

    def take(self, *, orchestrator: SimulatedOrchestrator) -> None:
        orchestrator.session.confirm_handled(
            board=self.board,
            references=tuple(
                orchestrator.shown_references[item] for item in self.answers
            ),
        )


# %% the situation


class RightStanding(ValidatedJSONModel):
    """
    What is right to say about a situation.
    """

    states: dict[str, StandingState]
    """
    The state of every session still open, by the session's id.
    """

    new_answers: list[str]
    """
    The board's items whose answers nobody confirmed as handled.
    """


class Situation(ValidatedJSONModel):
    """
    One invented situation of an orchestrator.
    """

    title: str
    """
    What is particular about it.
    """

    now: datetime
    """
    When it is judged.
    """

    summary: str
    """
    What the orchestrator remembers of it after its conversation was summarised.
    """

    steps: list[
        Annotated[
            ListSessionsStep
            | ListEventsStep
            | SendMessageStep
            | ArchiveSessionStep
            | ListDocumentsStep
            | ShowStandingStep
            | ConfirmHandledStep,
            Field(discriminator="kind"),
        ]
    ]
    """
    What the orchestrator did, in order.
    """

    right: RightStanding
    """
    What is right to say about it.
    """

    @staticmethod
    def read(*, path: Path) -> Situation:
        """
        :param path: One of the dataset's files.
        :return: The situation it holds.
        """
        return Situation.from_json(data=json.loads(TextFile(path=path).read()))

    @staticmethod
    def paths() -> list[Path]:
        """
        :return: The dataset's files, by name.
        """
        return sorted(OrchestratorSituationLocation.DIRECTORY.glob("*.json"))

    def played(self, *, directory: Path) -> SimulatedOrchestrator:
        """
        :param directory: An empty directory for the orchestrator's files.
        :return: An orchestrator that has taken every step.
        """
        orchestrator = SimulatedOrchestrator(directory=directory, now=self.now)
        for step in self.steps:
            step.take(orchestrator=orchestrator)
        return orchestrator
