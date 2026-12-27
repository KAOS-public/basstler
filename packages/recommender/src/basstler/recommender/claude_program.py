"""
Asking the program ``claude`` one question without tools, and what may come back.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Self

from pydantic import Field, Json, TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.recommender.session_judgements import NoAnswer, NoAnswerReason

# %% what comes back


class ClaudeReply(ValidatedJSONModel):
    """
    What ``claude --print --output-format json`` prints.
    """

    is_error: bool = False
    """
    Whether it gave up.
    """

    result: str | None = None
    """
    What it says in words.
    """

    structured_output: Any = None
    """
    The answer in the form it was asked for, not yet checked.
    """

    @classmethod
    def printed(cls, *, output: str) -> Self | None:
        """
        :param output: Everything the program printed.
        :return: The reply, ``None`` when it is none.
        """
        data = TypeAdapter(
            Annotated[Json[Any] | str, Field(union_mode="left_to_right")]
        ).validate_python(output)
        return cls.from_json_if_valid(data=data)


# %% asking


@dataclass(frozen=True, kw_only=True)
class ClaudeProgram:
    """
    The installed program, asked as a plain answering machine: no tools, nothing of a
    project or of its user's settings.
    """

    executable: Path
    """
    The program.
    """

    model: str = "sonnet"
    """
    The model asked.
    """

    time_limit: timedelta = timedelta(minutes=5)
    """
    How long it may take to answer.
    """

    most_characters_said: int = 120
    """
    How much is kept of what it says instead of an answer.
    """

    @classmethod
    def on_search_path(cls) -> Self | None:
        """
        :return: The program of the ``PATH``, ``None`` when there is none.
        """
        found = shutil.which("claude")
        return None if found is None else cls(executable=Path(found))

    def ask[Answer: ValidatedJSONModel](
        self,
        *,
        instructions: str,
        question: ValidatedJSONModel,
        answer_type: type[Answer],
    ) -> Answer | NoAnswer:
        """
        :param instructions: How to answer.
        :param question: What is asked.
        :param answer_type: The shape of the answer.
        :return: The answer, or why there is none.
        """
        schema = json.dumps(TypeAdapter(answer_type).json_schema())
        with (
            TemporaryDirectory() as empty_directory,
            subprocess.Popen(
                [
                    self.executable,
                    "--print",
                    *("--model", self.model),
                    *("--tools", ""),
                    *("--output-format", "json"),
                    *("--json-schema", schema),
                    *("--system-prompt", instructions),
                    "--safe-mode",
                    "--strict-mcp-config",
                    "--disable-slash-commands",
                    "--no-session-persistence",
                ],
                cwd=empty_directory,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                encoding="utf-8",
                errors="replace",
            ) as process,
            ThreadPoolExecutor(max_workers=1) as reader,
        ):
            printed = reader.submit(process.communicate, json.dumps(question.to_json()))
            answered_in_time = wait(
                [printed], timeout=self.time_limit.total_seconds()
            ).done
            if not answered_in_time:
                process.kill()
                return NoAnswer(reason=NoAnswerReason.TOO_SLOW)
            output, error_output = printed.result()
        reply = ClaudeReply.printed(output=output)
        if process.returncode != 0 or reply is None or reply.is_error:
            said = (reply and reply.result) or error_output or output
            return self._refusal(said=said)
        answer = answer_type.from_json_if_valid(data=reply.structured_output)
        return answer or NoAnswer(reason=NoAnswerReason.UNREADABLE)

    def _refusal(self, *, said: str) -> NoAnswer:
        """
        :param said: What the program printed.
        :return: That it gave no answer, with the beginning of the first line.
        """
        first_line = next(iter(said.strip().splitlines()), "")
        return NoAnswer(
            reason=NoAnswerReason.REFUSED,
            said=first_line[: self.most_characters_said] or None,
        )
