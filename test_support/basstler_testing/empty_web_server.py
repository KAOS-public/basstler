"""
A local web server that holds no repository, for tests of remotes that are not found.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class NotFoundRequestHandler(BaseHTTPRequestHandler):
    """
    Answers every request that nothing is there.
    """

    def do_GET(self) -> None:
        """
        Refuse the request.
        """
        self.send_error(HTTPStatus.NOT_FOUND)

    def log_request(self, code: object = "-", size: object = "-") -> None:
        """
        Keep the requests out of the test's output.
        """


@contextmanager
def empty_web_server() -> Iterator[str]:
    """
    :return: The address of a repository the server does not have, until the block ends.
    """
    with ThreadingHTTPServer(("127.0.0.1", 0), NotFoundRequestHandler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/repository"
        server.shutdown()
