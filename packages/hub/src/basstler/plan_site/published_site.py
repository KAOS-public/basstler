"""
Reading the files a plan site publishes, as a browser is served them.
"""

from __future__ import annotations

import urllib.request
from dataclasses import dataclass
from http.client import HTTPMessage, HTTPResponse
from typing import IO

from basstler.github.client import (
    ErrorResponsePassThrough,
    GitHubResponse,
    HttpMethod,
    UnauthenticatedGitHubRestClient,
)
from basstler.github.exceptions import REDIRECTION_STATUSES

# %% following a site that moved


class RedirectionFollower(ErrorResponsePassThrough, urllib.request.HTTPRedirectHandler):
    """
    Follows a redirection to another address, and hands every other response back.
    """

    def http_response(
        self, request: urllib.request.Request, response: HTTPResponse
    ) -> HTTPResponse:
        """
        :meth:`ErrorResponsePassThrough.http_response`, following a redirection.
        """
        if response.status not in REDIRECTION_STATUSES:
            return response
        return self.parent.error(
            "http", request, response, response.status, response.msg, response.headers
        )

    https_response = http_response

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

    @property
    def status_handler(self) -> urllib.request.HTTPErrorProcessor:
        """
        :attr:`GitHubHttpClient.status_handler`, following a redirection.
        """
        return RedirectionFollower()

    @staticmethod
    def read_body(*, method: HttpMethod, path: str, raw_body: bytes) -> GitHubResponse:
        """
        :meth:`GitHubHttpClient.read_body`, for a file of any type.
        """
        return GitHubResponse(body=raw_body)
