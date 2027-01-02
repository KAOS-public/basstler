"""
Reading the files a plan site publishes, as a browser is served them.
"""

from __future__ import annotations

import string
import urllib.parse
import urllib.request
import urllib.response
from dataclasses import dataclass
from enum import StrEnum
from http.client import HTTPMessage, HTTPResponse, IncompleteRead
from io import BytesIO
from typing import IO

from pydantic import HttpUrl, TypeAdapter

from basstler.github.client import (
    ErrorResponsePassThrough,
    GitHubResponse,
    HttpMethod,
    UnauthenticatedGitHubRestClient,
)
from basstler.github.exceptions import REDIRECTION_STATUSES

# %% the addresses a site can be read from


class WebAddressPrefix(StrEnum):
    """
    What the address of a site's file starts with.
    """

    PLAIN = "http://"
    """
    Read without encryption.
    """

    ENCRYPTED = "https://"
    """
    Read with encryption.
    """


# %% following a site that moved


@dataclass(kw_only=True)
class RedirectionFollower(ErrorResponsePassThrough, urllib.request.HTTPRedirectHandler):
    """
    Follows a redirection to another address, and hands every other response back once
    its body arrived whole.
    """

    longest_body_length: int
    """
    The most bytes read of a body; what lies beyond them is left out.
    """

    def http_response(
        self, request: urllib.request.Request, response: HTTPResponse
    ) -> HTTPResponse | urllib.response.addinfourl:
        """
        :meth:`ErrorResponsePassThrough.http_response`, following a redirection.

        :raises IncompleteRead: If a body ends before the length it declares.
        """
        if response.status not in REDIRECTION_STATUSES:
            return self.read_whole(response=response)
        target = response.headers.get("Location") or response.headers.get("URI")
        if target and not self.leads_to_a_web_address(target=target):
            return response
        return self.parent.error(
            "http", request, response, response.status, response.msg, response.headers
        )

    https_response = http_response

    def read_whole(self, *, response: HTTPResponse) -> urllib.response.addinfourl:
        """
        :param response: An answer whose body is not read yet.
        :return: The same answer, its body read.
        :raises IncompleteRead: If it ends before the length it declares.
        """
        body = response.read(self.longest_body_length)
        # a read of at most so many bytes does not raise for a short answer itself
        if response.length and len(body) < self.longest_body_length:
            raise IncompleteRead(body, response.length)
        response.close()
        return urllib.response.addinfourl(
            BytesIO(body), response.headers, response.url, response.status
        )

    @staticmethod
    def leads_to_a_web_address(*, target: str) -> bool:
        """
        :param target: Where a redirection points, whole or relative to its own address.
        :return: Whether following it reads a web address.
        """
        # a request takes no host name outside ASCII, as it is or percent-encoded
        host_name = RedirectionFollower.host_name_of(target=target)
        if not urllib.parse.unquote(host_name).isascii():
            return False
        # percent-encoded as urllib encodes it before following it
        target = urllib.parse.quote(
            target, encoding="iso-8859-1", safe=string.punctuation
        )
        if target.startswith("//"):
            return SiteFileClient.can_read(
                address=f"{WebAddressPrefix.ENCRYPTED}{target.removeprefix('//')}"
            )
        scheme, colon, _ = target.partition(":")
        if colon and "/" not in scheme:
            return SiteFileClient.can_read(address=target)
        return True

    @staticmethod
    def host_name_of(*, target: str) -> str:
        """
        :param target: Where a redirection points.
        :return: The host the address names, with what is written beside it; empty for
            an address relative to the redirected one.
        """
        scheme, colon, rest = target.partition(":")
        if target.startswith("//"):
            rest = target
        elif not colon or "/" in scheme:
            return ""
        authority = rest.removeprefix("//").partition("/")[0]
        return authority.partition("?")[0].partition("#")[0]

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        """
        :meth:`HTTPRedirectHandler.redirect_request`, without the credential of the
        proxy the first address was asked through.
        """
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        redirected.remove_header("Proxy-authorization")
        return redirected


# %% reading a file


@dataclass(frozen=True, kw_only=True)
class SiteFileClient(UnauthenticatedGitHubRestClient):
    """
    Requests for a site's files, which send no token and give each file as its bytes.
    """

    longest_body_length: int = 16 * 1024 * 1024
    """
    The most bytes read of a file; what lies beyond them is left out.
    """

    @staticmethod
    def can_read(*, address: str) -> bool:
        """
        :param address: A site's address, or a file's.
        :return: Whether it is a whole web address a request can be made to, with a
            path in ASCII without spaces.
        """
        return (
            address.lower().startswith(tuple(WebAddressPrefix))
            and all(part.isascii() for part in address.split("/", 3)[3:])
            and address.isprintable()
            and " " not in address
            and TypeAdapter(HttpUrl).validator.isinstance_python(address)
        )

    @staticmethod
    def requested_address(*, address: str) -> str:
        """
        :param address: An address :meth:`can_read`.
        :return: The address as a request takes it, its host name in ASCII.
        """
        return str(TypeAdapter(HttpUrl).validate_python(address))

    @property
    def status_handler(self) -> urllib.request.HTTPErrorProcessor:
        """
        :attr:`GitHubHttpClient.status_handler`, following a redirection.
        """
        return RedirectionFollower(longest_body_length=self.longest_body_length)

    @staticmethod
    def read_body(*, method: HttpMethod, path: str, raw_body: bytes) -> GitHubResponse:
        """
        :meth:`GitHubHttpClient.read_body`, for a file of any type.
        """
        return GitHubResponse(body=raw_body)
