"""
Calls functions and methods named as those of files and paths on what the program does
not prove to be one, and prints what each gives.
"""

from __future__ import annotations

import builtins
import codecs
from pathlib import Path


class Resolver:
    """
    An object that is no path and whose methods are named as a path's.
    """

    def resolve(self, name: str = "") -> str:
        """:return: The address of the name."""
        return f"/resolved/{name}"

    def absolute(self) -> str:
        """:return: The address of the resolver."""
        return "/absolute"


class Store:
    """
    An object that is no path and gives the encoding a meaning of its own.
    """

    def open(self, name: str = "", encoding: str | None = "own") -> str:
        """:return: What it is given."""
        return f"{name} {encoding}"

    def read_text(self, encoding: str | None = "own") -> str:
        """:return: What it is given."""
        return f"{encoding}"

    def write_text(self, text: str, encoding: str | None = "own") -> str:
        """:return: What it is given."""
        return f"{text} {encoding}"


resolver = Resolver()
store = Store()
Path("page.txt").write_text("→", encoding="utf-8")

# %% file URLs of what is no path

address = resolver.resolve("page")
print("file:///" + resolver.resolve("page"), "file:///" + address)
print(f"file:///{resolver.resolve()}", f"file://{resolver.absolute()}")
print("file://" + str(resolver.resolve()), "file:///" + str(address))
print("file:///" + resolver.resolve("page") + "/end", f"file:///{address}")

# %% encodings given a meaning of their own

print(store.open("page", encoding=None), store.open(encoding=None))
print(store.read_text(encoding=None), store.write_text("text", encoding=None))
print(codecs.open("page.txt", "rb", encoding=None).read())
print(builtins.open("page.txt", "rb", encoding=None).read())
print(builtins.open("page.txt", "rb").read(), builtins.open("page.txt").read())


# %% names bound where a path is bound too


def read_matched(value: object) -> str:
    """
    :return: What the value reads, once it took the place of a path.
    """
    page = Path("page.txt")
    match value:
        case page:
            return page.read_text()


def read_matched_as(value: object) -> str:
    """
    :return: What the value reads, once it took the place of a path.
    """
    page = Path("page.txt")
    match value:
        case Store() as page:
            return page.read_text()
    return page.read_text()


def open_starred(values: list[object]) -> int:
    """
    :return: How many values took the place of a path.
    """
    page = Path("page.txt").resolve()
    match values:
        case [_, *page]:
            return len(f"file:///{page}")
    return 0


def list_rest(values: dict[str, object]) -> str:
    """
    :return: The values that took the place of a path.
    """
    page = Path("page.txt").resolve()
    match values:
        case {"first": _, **page}:
            return "file:///" + str(page)
    return ""


def read_named(value: object) -> str:
    """
    :return: What the value reads, once a comprehension put it in the place of a path.
    """
    page = Path("page.txt")
    found = [page for _ in range(1) if (page := value)]
    return page.read_text() if found else ""


def open_matched(value: object) -> str:
    """
    :return: What a function gives that took the name of the built-in one.
    """
    match value:
        case open:
            return open("page")


class Page:
    """
    A class whose body reads a name of the module before it binds it itself.
    """

    source = store
    text = source.read_text()


print(read_matched(store), read_matched_as(store), read_named(store))
print(open_starred([1, 2]), list_rest({"first": 1, "second": 2}))
print(open_matched(store.open), Page.text)
