"""
Calls functions of objects that have the name of a module, and prints what each gives.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

if sys.argv:
    lzma = None
else:
    import lzma


# %% objects named as modules


@dataclass
class Tool:
    """
    A tool whose functions are named as those of files and commands, and take no text
    encoding.
    """

    name: str
    """
    What its functions give.
    """

    def open(self, page: str = "", mode: str = "") -> str:
        """
        :return: What was opened.
        """
        return f"{self.name}: {page} {mode}"

    def run(self, command: str, errors: str = "", text: bool = False) -> str:
        """
        :return: What was run.
        """
        return f"{self.name}: {command} {errors} {text}"


io = Tool("io")
gzip = Tool("gzip")
builtins = Tool("builtins")
subprocess = Tool("subprocess")
if lzma is None:
    lzma = Tool("lzma")


print(io.open("page"), io.open("page", "r"), io.open(page="page"), io.open())
print(builtins.open("page"), builtins.open(page="page", mode="r"))
print(gzip.open("page", "rt"), lzma.open("page", "rt"), lzma.open("page", mode="rt"))
print(subprocess.run("list", errors="replace"), subprocess.run("list", text=True))
