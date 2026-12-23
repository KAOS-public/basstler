"""
Recomputes every number of the orchestrator standing experiment from its invented
situations, and prepares and grades the questions put to fresh agents.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory

from cyclopts import App

from basstler.json_model import ValidatedJSONModel
from basstler.locations import PathEnumeration
from basstler.orchestration.standing.judgement import StandingState
from basstler.text_file import TextFile

from basstler_testing.constants.paths import OrchestratorSituationLocation
from basstler_testing.orchestrator_situations import ListSessionsStep, Situation

# %% the files


class ExperimentFile(PathEnumeration):
    """
    The files of the experiment.
    """

    QUESTION = Path(__file__).parent / "question.txt"
    """
    The question put to a fresh agent.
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
    The answers nobody handled, written down before the command was built.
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
        situation = Situation.read(path=path)
        with TemporaryDirectory() as directory:
            orchestrator = situation.played(directory=Path(directory))
            report = orchestrator.session.standing(now=situation.now)
        states = {
            standing.session_identifier: standing.state for standing in report.sessions
        }
        labels = {
            session.id: LABEL_STATES[session.bucket]
            for step in situation.steps
            if isinstance(step, ListSessionsStep)
            for session in step.sessions
        }
        return cls(
            name=path.stem,
            situation=situation,
            printed_text=report.text,
            result=SituationResult(
                name=path.stem,
                sessions=[
                    SessionResult(
                        session_identifier=identifier,
                        right=right,
                        command=states.get(identifier),
                        label=labels[identifier],
                    )
                    for identifier, right in situation.right.states.items()
                ],
                right_new_answers=sorted(situation.right.new_answers),
                command_new_answers=sorted(
                    answer.item_identifier for answer in report.new_answers
                ),
                extra_sessions=sorted(set(states) - set(situation.right.states)),
                raw_length=sum(len(text) for text in orchestrator.raw_results),
                printed_length=len(report.text),
            ),
        )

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
    results = [measured.result for measured in play_all()]
    TextFile(path=ExperimentFile.RESULTS.value).write(
        text=json.dumps([result.to_json() for result in results], indent=2) + "\n"
    )
    sessions = [session for result in results for session in result.sessions]
    checked = [
        session for session in sessions if session.right != StandingState.NOT_CHECKED
    ]
    raw_length = sum(result.raw_length for result in results)
    printed_length = sum(result.printed_length for result in results)
    worst = max(results, key=lambda result: result.printed_length / result.raw_length)
    longest = max(results, key=lambda result: result.raw_length)
    return "\n".join(
        [
            "H1 situations wholly right: "
            + share(
                part=sum(result.is_right for result in results), whole=len(results)
            ),
            "H1 open sessions given the right state: "
            + share(
                part=sum(session.command is session.right for session in sessions),
                whole=len(sessions),
            ),
            "H2 open sessions the list's label gets wrong, of those that can be told: "
            + share(
                part=sum(session.label is not session.right for session in checked),
                whole=len(checked),
            ),
            "H2 the same, counting those that cannot be told as wrong: "
            + share(
                part=sum(session.label is not session.right for session in sessions),
                whole=len(sessions),
            ),
            "H3 characters printed: " + share(part=printed_length, whole=raw_length),
            f"H3 worst situation, {worst.name}: "
            + share(part=worst.printed_length, whole=worst.raw_length),
            f"H3 all but the longest situation, {longest.name}: "
            + share(
                part=printed_length - longest.printed_length,
                whole=raw_length - longest.raw_length,
            ),
        ]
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
    Count a session's state and a situation's set of answers as one question each.

    :param answers: A directory holding each agent's JSON, named as its question with
        the suffix ``.json``.
    :return: How many questions were answered wrongly with each knowledge.
    """
    lines = []
    for knowledge in Knowledge:
        wrong = asked = 0
        for path in Situation.paths():
            right = Situation.read(path=path).right
            answer = AgentAnswer.from_json(
                data=json.loads(
                    TextFile(path=answers / f"{path.stem}.{knowledge}.json").read()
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
