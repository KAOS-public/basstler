"""
Names that abbreviate a word, each marked on its line.
"""

from __future__ import annotations

from dataclasses import dataclass
import os as ptr  # violation
from os import path as hdr  # violation

CMD_LIMIT = 3  # violation
print(ptr, hdr)


def read_cfg():  # violation
    """
    A function.
    """


async def send_msg(  # violation
    idx,  # violation
    *,
    val=None,  # violation
):
    """
    An asynchronous function.
    """
    for elem in idx:  # violation
        print(elem)
    with open(val) as buf:  # violation
        print(buf)
    try:
        num1 = 1  # violation
        num1 = 2
    except OSError as err:  # violation
        print(err, num1)
    total = [obj for obj in idx]  # violation
    if (ret := len(total)) > 0:  # violation
        print(ret)
    print(lambda tmp: tmp)  # violation


@dataclass
class RepoReader:  # violation
    """
    A class without a base.
    """

    src_dir: str  # violation

    def __init__(self, cfg):  # violation
        self.src_dir = cfg

    def load_msgs(self):  # violation
        """
        A method.
        """


class Named(Exception):
    """
    A class with a base, choosing names of its own.
    """

    env: str = ""  # violation

    def parse_expr(  # violation
        self,
        stmt,  # violation
    ):
        """
        A method no base declares.
        """
        fmt = stmt  # violation
        return fmt


def outer():
    """
    Holds a class that nothing outside can name.
    """

    class Ctx:  # violation
        """
        A class in a function.
        """

        attr = 1  # violation

    return Ctx


class Problem(Exception):
    """
    An initializer with parameters of its own.
    """

    def __init__(
        self,
        msg,  # violation
    ):
        super().__init__(msg)


class Store:
    """
    A method its subclass overrides.
    """

    def save(self, path):
        """
        A method.
        """
        return path


class Formatted(Store):
    """
    Adds a parameter to the method it overrides.
    """

    def save(
        self,
        path,
        fmt=None,  # violation
    ):
        """
        A method.
        """
        return path, fmt
