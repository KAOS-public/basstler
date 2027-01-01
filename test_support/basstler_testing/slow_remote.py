"""
A remote that sends its side of a fetch slowly, for tests of what stops a git command.

Run as a program, it stands in for ``ssh`` and for the remote's ``git upload-pack``.
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from enum import StrEnum
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

from basstler.bash import LocatedProgram
from basstler.git.commands import GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git_configuration import (
    GitConfigurationKey,
    NamedConfigurationKey,
)
from basstler.git_subcommand import GitSubcommand

SILENCE_PATIENCE = timedelta(seconds=90)
"""
How long a silent server of the tests lets a program wait before it hangs up: longer
than anything tested waits, so a program that would wait for ever fails its test
instead.
"""

# %% what the remote sends


@dataclass(frozen=True, kw_only=True)
class SlowUploadPack:
    """
    The remote's side of a fetch, sent in small pieces with a pause after each.
    """

    repository: Path
    """
    The repository fetched from.
    """

    bytes_before_silence: int
    """
    How much is sent before the remote falls silent, with its connection still open.
    """

    piece_size: int = 16 * 1024
    """
    The most bytes sent at once.
    """

    pause: timedelta = timedelta(seconds=0.1)
    """
    How long the remote waits after each piece.
    """

    def falls_silent(self, *options: str, request: BinaryIO, answer: BinaryIO) -> bool:
        """
        Send what the repository answers, up to :attr:`bytes_before_silence`.

        :param options: The options of ``git upload-pack``.
        :param request: What the fetching git sent.
        :param answer: Where the fetching git reads.
        :return: Whether some of the answer was left unsent.
        """
        left = self.bytes_before_silence
        with self.answer_stream(*options, request=request) as stream:
            while left > 0 and (piece := stream.read1(self.piece_size)):
                answer.write(piece)
                answer.flush()
                left -= len(piece)
                time.sleep(self.pause.total_seconds())
        return left <= 0

    @contextmanager
    def answer_stream(self, *options: str, request: BinaryIO) -> Iterator[BinaryIO]:
        """
        :param options: The options of ``git upload-pack``.
        :param request: What the fetching git sent.
        :return: What the repository answers, until the block ends.
        """
        upload_pack = subprocess.Popen(
            [
                LocatedProgram.GIT,
                GitSubcommand.UPLOAD_PACK,
                *options,
                self.repository.as_posix(),
            ],
            stdin=request,
            stdout=subprocess.PIPE,
            env={
                name: value
                for name, value in os.environ.items()
                if name not in (GitVariable.TRACE_PACKETS, GitVariable.TRACE_PACKFILE)
            },
        )
        yield upload_pack.stdout
        upload_pack.kill()
        upload_pack.wait()


@dataclass(frozen=True, kw_only=True)
class PreparedUploadPack(SlowUploadPack):
    """
    A remote that answers a request it has answered before from memory, so it starts
    sending at once however long git takes to answer.

    .. note:: It keeps its answers only over :attr:`SlowTransport.HTTP`.
    """

    answers: dict[tuple[tuple[str, ...], bytes], bytes] = field(default_factory=dict)
    """
    What the repository answered, by the options and the request it answered.
    """

    @contextmanager
    def answer_stream(self, *options: str, request: BinaryIO) -> Iterator[BinaryIO]:
        """
        As :meth:`SlowUploadPack.answer_stream`, from memory once it has answered.
        """
        asked = (options, request.read())
        if asked not in self.answers:
            request.seek(0)
            with super().answer_stream(*options, request=request) as stream:
                self.answers[asked] = stream.read()
        yield BytesIO(self.answers[asked])


# %% reaching the remote over each transport


class SlowHTTPRequestHandler(BaseHTTPRequestHandler):
    """
    Answers a fetch over HTTP from the :class:`SlowUploadPack` of its server.
    """

    server: SlowHTTPServer
    """
    The server that received the request.
    """

    timeout = SILENCE_PATIENCE.total_seconds()
    """
    How long a silent remote lets git wait, in seconds, before it hangs up.
    """

    def do_GET(self) -> None:
        """
        List the repository's references.
        """
        self.start_answer(content="advertisement")
        self.wfile.write(b"001e# service=git-upload-pack\n0000")
        self.send_upload_pack("--stateless-rpc", "--advertise-refs", request=b"")

    def do_POST(self) -> None:
        """
        Send the pack the request asks for.
        """
        self.start_answer(content="result")
        request = self.rfile.read(int(self.headers["Content-Length"]))
        self.send_upload_pack("--stateless-rpc", request=request)

    def start_answer(self, *, content: str) -> None:
        """
        :param content: What part of a fetch the answer is, as git names its type.
        """
        self.send_response(200)
        self.send_header("Content-Type", f"application/x-git-upload-pack-{content}")
        self.end_headers()

    def send_upload_pack(self, *options: str, request: bytes) -> None:
        """
        Send the repository's answer, then wait for git to leave if it fell silent.

        :param options: The options of ``git upload-pack``.
        :param request: What the fetching git sent.
        """
        with tempfile.TemporaryFile() as request_file:
            request_file.write(request)
            request_file.seek(0)
            if self.server.upload_pack.falls_silent(
                *options, request=request_file, answer=self.wfile
            ):
                self.rfile.read()

    def log_request(self, code: object = "-", size: object = "-") -> None:
        """
        Keep the requests out of the test's output.
        """


class SlowHTTPServer(ThreadingHTTPServer):
    """
    Serves one repository over HTTP.
    """

    def __init__(self, *, upload_pack: SlowUploadPack) -> None:
        """
        :param upload_pack: What answers each fetch.
        """
        super().__init__(("127.0.0.1", 0), SlowHTTPRequestHandler)
        self.upload_pack = upload_pack


class SlowTransport(StrEnum):
    """
    The ways git reaches a remote that the slow one can be reached over.
    """

    LOCAL = "local"
    """
    A path, whose ``git upload-pack`` git starts itself.
    """

    SSH = "ssh"
    """
    A host git runs ``ssh`` for.
    """

    HTTP = "http"
    """
    A web server.
    """

    @contextmanager
    def serve(
        self, *, upload_pack: SlowUploadPack, reader: GitCommandRunner
    ) -> Iterator[str]:
        """
        :param upload_pack: What answers each fetch.
        :param reader: The clone that fetches, whose configuration is changed.
        :return: The address to fetch from, until the block ends.
        """
        program = shlex.join(
            [
                Path(sys.executable).as_posix(),
                Path(__file__).as_posix(),
                str(upload_pack.bytes_before_silence),
            ]
        )
        path = upload_pack.repository.as_posix()
        match self:
            case SlowTransport.LOCAL:
                reader.run(
                    GitSubcommand.CONFIGURATION,
                    NamedConfigurationKey.REMOTE_URL.key(name="slow"),
                    path,
                )
                reader.run(
                    GitSubcommand.CONFIGURATION,
                    NamedConfigurationKey.REMOTE_UPLOAD_PACK.key(name="slow"),
                    program,
                )
                yield "slow"
            case SlowTransport.SSH:
                reader.run(
                    GitSubcommand.CONFIGURATION,
                    GitConfigurationKey.SSH_COMMAND,
                    program,
                )
                reader.run(
                    GitSubcommand.CONFIGURATION,
                    GitConfigurationKey.SSH_VARIANT,
                    "simple",
                )
                yield f"host.invalid:{path}"
            case SlowTransport.HTTP:
                with SlowHTTPServer(upload_pack=upload_pack) as server:
                    threading.Thread(target=server.serve_forever, daemon=True).start()
                    yield f"http://127.0.0.1:{server.server_port}/repository"
                    server.shutdown()


# %% standing in for ssh and git upload-pack

if __name__ == "__main__":
    slow = SlowUploadPack(
        repository=Path(shlex.split(sys.argv[-1])[-1]),
        bytes_before_silence=int(sys.argv[1]),
    )
    if slow.falls_silent(request=sys.stdin.buffer, answer=sys.stdout.buffer):
        time.sleep(SILENCE_PATIENCE.total_seconds())
