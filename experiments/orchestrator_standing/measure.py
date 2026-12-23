"""
Recomputes every number of the orchestrator standing experiment from its invented
situations, and prepares and grades the questions put to fresh agents.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory

from cyclopts import App

from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration
from basstler.orchestration.standing.sessions.judgement import StandingState
from basstler.text_file import TextFile

from basstler_testing.constants.paths import OrchestratorSituationLocation
from basstler_testing.orchestrator_situations import (
    InventedSession,
    ListSessionsStep,
    RightStanding,
    Situation,
)

# %% the files


class ExperimentFile(PathEnumeration):
    """
    The files of the experiment.
    """

    QUESTION = Path(__file__).parent / "question.txt"
    """
    The question put to a fresh agent.
    """

    FIRST_ANSWER_KEY = Path(__file__).parent / "first_answer_key.json"
    """
    The right answers written down before the command was built, by situation.
    """

    RESULTS = Path(__file__).parent / "results.json"
    """
    The numbers of each situation.
    """

    QUESTIONS = Path(__file__).parent / "questions"
    """
    The questions, one file each.
    """


# %% what the list's own label says

LABEL_STATES = {
    "WORKING": StandingState.RUNS,
    "BLOCKED": StandingState.ASKS,
    "REVIEW_READY": StandingState.DONE,
    "COMPLETED": StandingState.DONE,
    "FAILED": StandingState.STOPPED_ON_ERROR,
}
"""
The state each label of the session list stands for when read literally.
"""


WHOLE_MORNING = "whole-morning"
"""
The situation with the longest session list.
"""

CLOSED_SESSION_COUNTS = (45, 20, 10, 0)
"""
How many closed sessions the longest list is given, as written first, then fewer.
"""


@dataclass(frozen=True)
class ListReader:
    """
    A reader who judges a session by the list alone.
    """

    now: datetime
    """
    When it judges.
    """

    trusted_for: timedelta = timedelta(hours=1)
    """
    How long a running session may show no change before the simple rule doubts it.
    """

    @staticmethod
    def literal_state(*, session: InventedSession) -> StandingState:
        """
        :param session: A row of the list.
        :return: The state its label stands for.
        """
        return LABEL_STATES[session.bucket]

    def simple_rule_state(self, *, session: InventedSession) -> StandingState:
        """
        :param session: A row of the list.
        :return: The state its label stands for, or that its events have to be read:
            when it is pending, failed, or running and unchanged for long.
        """
        is_doubtful = (
            session.status == "PENDING"
            or session.bucket == "FAILED"
            or (
                session.status == "RUNNING"
                and self.now - session.updated > self.trusted_for
            )
        )
        if is_doubtful:
            return StandingState.NOT_CHECKED
        return self.literal_state(session=session)


def first_answer_key() -> dict[str, RightStanding]:
    """
    :return: The right answers written down before the command was built, by situation.
    """
    key = json.loads(TextFile(path=ExperimentFile.FIRST_ANSWER_KEY.value).read())
    return {name: RightStanding.from_json(data=right) for name, right in key.items()}


# %% the numbers of a situation


class SessionResult(ValidatedJSONModel):
    """
    What was said of one open session.
    """

    session_identifier: str
    """
    The session.
    """

    right: StandingState
    """
    The state that is right for the command as it is now.
    """

    first_right: StandingState
    """
    The state written down before the command was built.
    """

    command: StandingState | None
    """
    The state the command gives, ``None`` when it leaves the session out.
    """

    label: StandingState
    """
    The state the list's own label stands for.
    """

    simple_rule: StandingState
    """
    The state the label stands for, not checked where a simple rule doubts it.
    """


class SituationResult(ValidatedJSONModel):
    """
    What was said in one situation, and how long it was.
    """

    name: str
    """
    The situation's file, without its suffix.
    """

    sessions: list[SessionResult]
    """
    Its open sessions.
    """

    right_new_answers: list[str]
    """
    The answers nobody handled.
    """

    command_new_answers: list[str]
    """
    The answers the command calls new.
    """

    extra_sessions: list[str]
    """
    The closed sessions the command names all the same.
    """

    raw_length: int
    """
    How many characters the tools answered.
    """

    printed_length: int
    """
    How many characters the command printed.
    """

    @property
    def is_right(self) -> bool:
        """
        Whether every state and the set of new answers are right.
        """
        return (
            all(session.command is session.right for session in self.sessions)
            and self.command_new_answers == self.right_new_answers
            and not self.extra_sessions
        )


@dataclass(frozen=True)
class MeasuredSituation:
    """
    A situation with what the command printed of it.
    """

    name: str
    """
    Its file, without its suffix.
    """

    situation: Situation
    """
    The situation.
    """

    printed_text: str
    """
    What the command printed.
    """

    result: SituationResult
    """
    Its numbers.
    """

    @classmethod
    def play(cls, *, path: Path) -> MeasuredSituation:
        """
        :param path: A situation's file.
        :return: The situation after the command ran in it.
        """
        return cls.of(name=path.stem, situation=Situation.read(path=path))

    @classmethod
    def of(cls, *, name: str, situation: Situation) -> MeasuredSituation:
        """
        :param name: The situation's file, without its suffix.
        :param situation: The situation.
        :return: The situation after the command ran in it.
        """
        with TemporaryDirectory() as directory:
            orchestrator = situation.played(directory=Path(directory))
            report = orchestrator.session.standing(now=situation.now)
            printed_text = report.text
            states = {
                standing.session_identifier: standing.state
                for standing in report.sessions
            }
        rows = {
            session.id: session
            for step in situation.steps
            if isinstance(step, ListSessionsStep)
            for session in step.sessions
        }
        reader = ListReader(now=situation.now)
        first_states = first_answer_key()[name].states
        return cls(
            name=name,
            situation=situation,
            printed_text=printed_text,
            result=SituationResult(
                name=name,
                sessions=[
                    SessionResult(
                        session_identifier=identifier,
                        right=right,
                        first_right=first_states[identifier],
                        command=states.get(identifier),
                        label=reader.literal_state(session=rows[identifier]),
                        simple_rule=reader.simple_rule_state(session=rows[identifier]),
                    )
                    for identifier, right in situation.right.states.items()
                ],
                right_new_answers=sorted(situation.right.new_answers),
                command_new_answers=sorted(
                    answer.item_identifier for answer in report.new_answers
                ),
                extra_sessions=sorted(set(states) - set(situation.right.states)),
                raw_length=sum(len(text) for text in orchestrator.raw_results),
                printed_length=len(printed_text),
            ),
        )

    def with_closed_sessions(self, *, count: int) -> MeasuredSituation:
        """
        :param count: How many closed sessions every list ends with.
        :return: The situation played again with those lists.
        """
        steps = [
            replace(step, closed_sessions=count)
            if isinstance(step, ListSessionsStep)
            else step
            for step in self.situation.steps
        ]
        return self.of(name=self.name, situation=replace(self.situation, steps=steps))

    def question(self, *, knowledge: str) -> str:
        """
        :param knowledge: What the agent is told of the situation.
        :return: The question put to it.
        """
        titles = {
            session.id: session.title
            for step in self.situation.steps
            if isinstance(step, ListSessionsStep)
            for session in step.sessions
        }
        asked = [
            f"- {identifier} ({titles[identifier]})"
            for identifier in self.situation.right.states
        ]
        return Template(TextFile(path=ExperimentFile.QUESTION.value).read()).substitute(
            now=f"{self.situation.now:%Y-%m-%d %H:%M} UTC",
            knowledge=knowledge.strip(),
            sessions="\n".join(asked) or "(none)",
        )


def play_all() -> list[MeasuredSituation]:
    """
    :return: Every situation after the command ran in it.
    """
    return [MeasuredSituation.play(path=path) for path in Situation.paths()]


# %% the fresh agents


class Knowledge(StrEnum):
    """
    What a fresh agent is told of a situation.
    """

    MEMORY = "memory"
    """
    The orchestrator's summary alone.
    """

    COMMAND = "command"
    """
    What the command prints.
    """


class AgentAnswer(ValidatedJSONModel):
    """
    What a fresh agent answered.
    """

    states: dict[str, str]
    """
    The word it gave each session, by the session's id.
    """

    new_answers: list[str]
    """
    The items it still has to act on.
    """


# %% the commands

measure_app = App(help="Recompute the numbers of the orchestrator standing experiment.")
"""
The commands of the experiment.
"""


def share(*, part: int, whole: int) -> str:
    """
    :param part: A count.
    :param whole: What it is a part of.
    :return: Both, with the percentage.
    """
    return f"{part} of {whole} ({part / whole:.1%})"


@measure_app.default
def measure() -> str:
    """
    Play every situation and keep its numbers.

    :return: What they say of each hypothesis.
    """
    played = play_all()
    results = [measured.result for measured in played]
    TextFile(path=ExperimentFile.RESULTS.value).write(
        text=json.dumps([result.to_json() for result in results], indent=2) + "\n"
    )
    return "\n".join(
        [
            *correctness_lines(results=results),
            *list_reader_lines(results=results),
            *length_lines(played=played),
        ]
    )


def correctness_lines(*, results: list[SituationResult]) -> list[str]:
    """
    :param results: The numbers of every situation.
    :return: What they say of H1.
    """
    sessions = [session for result in results for session in result.sessions]
    changed = [
        session for session in sessions if session.command is not session.first_right
    ]
    withheld = [
        session for session in changed if session.command is StandingState.NOT_CHECKED
    ]
    return [
        "H1 situations wholly right: "
        + share(part=sum(result.is_right for result in results), whole=len(results)),
        "H1 open sessions given the right state: "
        + share(
            part=sum(session.command is session.right for session in sessions),
            whole=len(sessions),
        ),
        "H1 open sessions given another state than was written down before building: "
        + f"{share(part=len(changed), whole=len(sessions))}, "
        + f"{len(withheld)} of them called not checked",
    ]


def list_reader_lines(*, results: list[SituationResult]) -> list[str]:
    """
    :param results: The numbers of every situation.
    :return: What they say of H2, over the sessions whose state could be told before the
        command was built.
    """
    told = [
        session
        for result in results
        for session in result.sessions
        if session.first_right is not StandingState.NOT_CHECKED
    ]
    ruled_wrong = [
        session
        for session in told
        if session.simple_rule not in (session.first_right, StandingState.NOT_CHECKED)
    ]
    read = [
        session for session in told if session.simple_rule is StandingState.NOT_CHECKED
    ]
    return [
        "H2 sessions the list's label gets wrong: "
        + share(
            part=sum(session.label is not session.first_right for session in told),
            whole=len(told),
        ),
        "H2 sessions the simple rule gets wrong: "
        + share(part=len(ruled_wrong), whole=len(told))
        + f", after reading the events of {len(read)}",
    ]


def length_lines(*, played: list[MeasuredSituation]) -> list[str]:
    """
    :param played: Every situation after the command ran in it.
    :return: What they say of H3.
    """
    results = [measured.result for measured in played]
    worst = max(results, key=lambda result: result.printed_length / result.raw_length)
    lines = [f"H3 worst situation, {worst.name}: {printed_share(results=[worst])}"]
    for count in CLOSED_SESSION_COUNTS:
        changed = [
            measured.with_closed_sessions(count=count).result
            if measured.name == WHOLE_MORNING
            else measured.result
            for measured in played
        ]
        lines.append(
            f"H3 characters printed, with {count} closed sessions in {WHOLE_MORNING}: "
            + printed_share(results=changed)
        )
    return lines


def printed_share(*, results: list[SituationResult]) -> str:
    """
    :param results: The numbers of some situations.
    :return: How much of what the tools answered in them the command prints.
    """
    return share(
        part=sum(result.printed_length for result in results),
        whole=sum(result.raw_length for result in results),
    )


@measure_app.command
def show(name: str) -> str:
    """
    :param name: A situation's file, without its suffix.
    :return: What the command prints in it.
    """
    path = OrchestratorSituationLocation.DIRECTORY / f"{name}.json"
    return MeasuredSituation.play(path=path).printed_text


@measure_app.command
def write_questions() -> None:
    """
    Write the question for every situation, once with the summary and once with what the
    command prints.
    """
    for measured in play_all():
        for knowledge, text in (
            (Knowledge.MEMORY, measured.situation.summary),
            (Knowledge.COMMAND, measured.printed_text),
        ):
            path = ExperimentFile.QUESTIONS / f"{measured.name}.{knowledge}.txt"
            path.parent.mkdir(exist_ok=True)
            TextFile(path=path).write(text=measured.question(knowledge=text))


@measure_app.command
def grade(answers: Path) -> str:
    """
    Count a session's state and a situation's set of answers as one question each,
    against the right answers the questions were written with.

    :param answers: A directory holding each agent's JSON, named as its question with
        the suffix ``.json``.
    :return: How many questions were answered wrongly with each knowledge.
    """
    lines = []
    for knowledge in Knowledge:
        wrong = asked = 0
        for name, right in first_answer_key().items():
            answer = AgentAnswer.from_json(
                data=json.loads(
                    TextFile(path=answers / f"{name}.{knowledge}.json").read()
                )
            )
            wrong += sum(
                answer.states.get(identifier) != state
                for identifier, state in right.states.items()
            )
            wrong += sorted(answer.new_answers) != sorted(right.new_answers)
            asked += len(right.states) + 1
        lines.append(f"H4 wrong with {knowledge}: {share(part=wrong, whole=asked)}")
    return "\n".join(lines)


if __name__ == "__main__":
    measure_app()
