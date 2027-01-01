"""
A web server on this computer that wants a user name and a password for everything.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Self


class PasswordWantingHandler(BaseHTTPRequestHandler):
    """
    Refuses every request.
    """

    def do_GET(self) -> None:
        """
        Ask for a user name and a password.
        """
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("WWW-Authenticate", 'Basic realm="bakery"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_: object) -> None:
        """
        Print nothing.
        """


@dataclass(frozen=True, kw_only=True)
class PasswordWantingServer:
    """
    Such a server, on a free port.
    """

    address: str
    """
    Where it answers, without a slash at the end.
    """

    @classmethod
    @contextmanager
    def answering(cls) -> Iterator[Self]:
        """
        :return: A server answering until the block ends.
        """
        server = ThreadingHTTPServer(("127.0.0.1", 0), PasswordWantingHandler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        yield cls(address=f"http://127.0.0.1:{server.server_port}")
        server.shutdown()
        thread.join()
        server.server_close()
