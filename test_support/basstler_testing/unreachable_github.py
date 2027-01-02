"""
A computer whose way to GitHub fails, for tests of what goes on without an answer.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from basstler.environment import GitHubCredentialVariable


class ProxyVariable(StrEnum):
    """
    The variables naming the proxy of a request, in the spelling that wins.
    """

    HTTPS = "https_proxy"
    """
    The proxy of an encrypted request.
    """

    EXEMPT_HOSTS = "no_proxy"
    """
    The hosts asked without a proxy.
    """


@dataclass(kw_only=True)
class UnreachableGitHub:
    """
    A proxy that opens no connection, and counts those asked of it.
    """

    port: int = 0
    """
    The port the proxy listens on.
    """

    requested_addresses: list[str] = field(default_factory=list)
    """
    The address each request was for, oldest first.
    """

    @property
    def variables(self) -> dict[str, str]:
        """
        What sends a session that holds a token through the proxy.
        """
        return {
            ProxyVariable.HTTPS: f"http://127.0.0.1:{self.port}",
            ProxyVariable.EXEMPT_HOSTS: "",
            GitHubCredentialVariable.GH_TOKEN: "a-token",
        }

    @classmethod
    @contextmanager
    def serve(cls) -> Iterator[UnreachableGitHub]:
        """
        :return: The proxy, until the block ends.
        """
        github = cls()

        class RefusingRequestHandler(BaseHTTPRequestHandler):
            """
            Refuses every connection.
            """

            def do_CONNECT(self) -> None:
                """
                Note the address and refuse it.
                """
                github.requested_addresses.append(self.path)
                self.send_error(HTTPStatus.BAD_GATEWAY)

            def log_request(self, code: object = "-", size: object = "-") -> None:
                """
                Keep the requests out of the test's output.
                """

        with ThreadingHTTPServer(("127.0.0.1", 0), RefusingRequestHandler) as server:
            github.port = server.server_port
            threading.Thread(target=server.serve_forever, daemon=True).start()
            yield github
            server.shutdown()
