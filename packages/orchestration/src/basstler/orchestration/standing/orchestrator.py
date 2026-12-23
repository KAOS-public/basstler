"""
An orchestrator session: what it called, and its memory of the answers it handled.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

from basstler.orchestration.standing.agents import AgentsReport
from basstler.orchestration.standing.answers.boards import BoardAnswers
from basstler.orchestration.standing.answers.memory import AnswerMemoryFile
from basstler.orchestration.standing.answers.report import AnswersReport
from basstler.orchestration.standing.report import StandingReport
from basstler.orchestration.standing.sessions.report import SessionsReport
from basstler.orchestration.standing.sessions.started import StartedSessions
from basstler.orchestration.standing.transcript import OrchestratorTranscript


@dataclass(frozen=True)
class Orchestrator:
    """
    A Claude Code session that starts other sessions and reads the user's answers.
    """

    transcript: OrchestratorTranscript
    """
    What it called and was answered.
    """

    memory_file: AnswerMemoryFile = field(kw_only=True)
    """
    Which answers it was shown and handled, and which boards are its own.
    """

    @classmethod
    def running(cls) -> Orchestrator:
        """
        :return: The orchestrator whose session the program runs in.
        :raises OrchestratorTranscriptNotFound: If the session keeps no transcript.
        """
        transcript = OrchestratorTranscript.of_running_session()
        return cls(
            transcript=transcript,
            memory_file=AnswerMemoryFile.of_session(
                session_identifier=transcript.session_identifier
            ),
        )

    def standing(self, *, now: datetime) -> StandingReport:
        """
        :param now: When it is asked for.
        :return: Where its sessions stand, which answers it has not handled and which
            agents run in it.
        """
        return StandingReport(
            sessions_report=SessionsReport(
                now=now, started=StartedSessions(self.transcript)
            ),
            answers_report=AnswersReport(
                now=now,
                boards=tuple(BoardAnswers.of_transcript(transcript=self.transcript)),
                memory=self.memory_file.read(),
                memory_is_damaged=self.memory_file.is_damaged,
            ),
            agents=AgentsReport(now=now, transcript=self.transcript),
            damaged_line_count=self.transcript.damaged_line_count,
        )

    def show_standing(self, *, now: datetime) -> StandingReport:
        """
        :meth:`standing`, remembering that its answers were shown.
        """
        report = self.standing(now=now)
        self.memory_file.write(
            memory=self.memory_file.read().with_shown(answers=report.new_answers)
        )
        return report

    def watch(self, *, boards: tuple[str, ...]) -> None:
        """
        Remember which boards are the orchestrator's, in place of those named before.

        :param boards: The boards.
        """
        self.memory_file.write(
            memory=replace(self.memory_file.read(), watched_boards=frozenset(boards))
        )

    def confirm_handled(self, *, board: str, references: tuple[str, ...]) -> None:
        """
        Remember that answers were acted on.

        :param board: The board they were given on.
        :param references: What the answers acted on were printed with.
        :raises AnswerNotShown: If one of them was never printed; none is then
            remembered.
        """
        memory = self.memory_file.read()
        for reference in references:
            memory = memory.with_handled(board=board, reference=reference)
        self.memory_file.write(memory=memory)
