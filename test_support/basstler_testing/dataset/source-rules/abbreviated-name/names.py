"""
Names, some of them abbreviated.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler

DEFAULT_CFG = "default"  # violation
"""
What is used unless told otherwise.
"""


class RepoReader:  # violation
    """
    Reads repositories.
    """

    msg: str = ""  # violation
    """
    What it says.
    """

    def read(
        self,
        ctx: str,  # violation
        *args: str,
        **kwargs: str,
    ) -> None:
        """
        Python itself names the last two.
        """
        environment = ctx
        tmp = environment  # violation
        tmp = tmp + self.msg
        print(tmp, args, kwargs)


class Handler(BaseHTTPRequestHandler):
    """
    Its base, outside the repository, may have chosen the names.
    """

    def handle_msg(self, req: str) -> None:
        """
        Do nothing.
        """


def message_of(repository_directory: str) -> str:
    """
    Every word is whole.
    """
    return repository_directory
