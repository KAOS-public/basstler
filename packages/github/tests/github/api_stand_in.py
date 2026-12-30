"""
A local HTTP server answering REST calls from canned responses, recording every request.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, make_server
from wsgiref.types import StartResponse

from basstler.github.client import HasEntityTag, HttpMethod, ResponseHeader

# %% what the server answers and records


@dataclass(frozen=True, kw_only=True)
class CannedResponse(HasEntityTag):
    """
    One response the stand-in answers a request line with.
    """

    body: Any
    """
    The JSON body, ``None`` for an empty body.
    """

    is_json: bool = True
    """
    Whether :attr:`body` is sent as JSON; otherwise it is a text sent as it is.
    """

    status: HTTPStatus = HTTPStatus.OK
    """
    The status the response carries.
    """

    next_page_link: bool = False
    """
    Whether the response carries a ``Link`` header naming a next page.
    """

    further_headers: Mapping[ResponseHeader, str] = field(default_factory=dict)
    """
    The headers the response carries besides those above.
    """

    withheld_length: int = 0
    """
    How many bytes of the body the response announces and never sends, as when the
    connection drops on the way.
    """

    @classmethod
    def rate_limited(
        cls,
        *,
        status: HTTPStatus = HTTPStatus.FORBIDDEN,
        message: str = "API rate limit exceeded for user ID 1.",
        headers: Mapping[ResponseHeader, str],
    ) -> CannedResponse:
        """
        :param status: The status GitHub refuses the call with.
        :param message: What it says.
        :param headers: The headers telling when to call again.
        :return: The answer to a call over the rate limit.
        """
        return cls(body={"message": message}, status=status, further_headers=headers)

    @classmethod
    def bad_gateway(cls) -> CannedResponse:
        """
        :return: A server error with an empty body.
        """
        return cls(body=None, status=HTTPStatus.BAD_GATEWAY)


@dataclass(frozen=True, kw_only=True)
class RequestLine:
    """
    The method and target a stand-in response is keyed by.
    """

    method: HttpMethod
    """
    The HTTP method.
    """

    target: str
    """
    The path and query.
    """

    @classmethod
    def get(cls, *, target: str) -> RequestLine:
        """
        :param target: The path and query.
        :return: The request line of a read.
        """
        return cls(method=HttpMethod.GET, target=target)

    @classmethod
    def post(cls, *, target: str) -> RequestLine:
        """
        :param target: The path and query.
        :return: The request line of a creation.
        """
        return cls(method=HttpMethod.POST, target=target)

    def page(self, *, number: int) -> RequestLine:
        """
        :param number: The page of a listing, counting from one.
        :return: The request line asking for that page, as the client spells it.
        """
        separator = "&" if "?" in self.target else "?"
        return RequestLine(
            method=self.method, target=f"{self.target}{separator}page={number}"
        )

    def __str__(self) -> str:
        """:return: The key the stand-in looks responses up by."""
        return f"{self.method} {self.target}"


@dataclass(frozen=True, kw_only=True)
class ReceivedRequest(HasEntityTag):
    """
    One request the stand-in received.
    """

    method: str
    """
    The HTTP method.
    """

    target: str
    """
    The path and query, as sent.
    """

    authorization: str | None
    """
    The ``Authorization`` header, ``None`` when absent.
    """

    body: Any
    """
    The decoded JSON body, ``None`` when there was none.
    """


@dataclass(kw_only=True)
class RecordingApiServer:
    """
    Answers each ``<method> <path and query>`` from :attr:`responses`, with 404 for any
    other, and records every request in :attr:`requests`.
    """

    responses: dict[str, CannedResponse] = field(default_factory=dict)
    """
    The response for each request line, keyed ``"<method> <path and query>"``.
    """

    queued_responses: dict[str, list[CannedResponse]] = field(default_factory=dict)
    """
    Responses a request line is answered with once each, oldest first, before
    :attr:`responses` answers it.
    """

    requests: list[ReceivedRequest] = field(default_factory=list)
    """
    Every request received, oldest first.
    """

    root: str = ""
    """
    The URL the server answers under, set once it is serving.
    """

    @contextmanager
    def serving(self) -> Iterator[RecordingApiServer]:
        """
        :return: This stand-in, answering on a free local port until the block ends.
        """
        server = make_server(
            "127.0.0.1",
            0,
            lambda environment, start_response: self._answer(
                environment=environment, start_response=start_response
            ),
            handler_class=QuietRequestHandler,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.root = f"http://127.0.0.1:{server.server_port}"
        yield self
        server.shutdown()
        server.server_close()

    def _answer(
        self, *, environment: dict[str, Any], start_response: StartResponse
    ) -> list[bytes]:
        """
        Record one request and answer it; the server calls this for each request.

        :param environment: The request.
        :param start_response: What the status and headers are handed to.
        :return: The body.
        """
        query = environment.get("QUERY_STRING", "")
        target = environment["PATH_INFO"] + (f"?{query}" if query else "")
        length = int(environment.get("CONTENT_LENGTH") or 0)
        raw_body = environment["wsgi.input"].read(length) if length else b""
        method = environment["REQUEST_METHOD"]
        self.requests.append(
            ReceivedRequest(
                method=method,
                target=target,
                authorization=environment.get("HTTP_AUTHORIZATION"),
                body=json.loads(raw_body) if raw_body else None,
                entity_tag=environment.get("HTTP_IF_NONE_MATCH"),
            )
        )
        request_line = f"{method} {target}"
        queue = self.queued_responses.get(request_line)
        response = (
            queue.pop(0)
            if queue
            else self.responses.get(
                request_line,
                CannedResponse(
                    body={"message": "Not Found"}, status=HTTPStatus.NOT_FOUND
                ),
            )
        )
        text = json.dumps(response.body) if response.is_json else response.body
        payload = b"" if response.body is None else text.encode()
        headers = [("Content-Length", str(len(payload) + response.withheld_length))]
        if response.next_page_link:
            headers.append(
                (ResponseHeader.LINK.value, '<https://example.invalid/2>; rel="next"')
            )
        if response.entity_tag is not None:
            headers.append((ResponseHeader.ENTITY_TAG.value, response.entity_tag))
        headers.extend(
            (header.value, value) for header, value in response.further_headers.items()
        )
        start_response(f"{response.status.value} {response.status.phrase}", headers)
        return [payload]


class QuietRequestHandler(WSGIRequestHandler):
    """
    Serves requests without logging each one to the test output.
    """

    def log_message(self, message_format: str, *arguments: Any) -> None:
        return
