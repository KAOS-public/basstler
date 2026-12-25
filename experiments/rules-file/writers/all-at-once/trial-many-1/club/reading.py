"""Turning the text of the member file into a Club and a list of errors."""
from dataclasses import dataclass
from typing import Callable

from club import values
from club.errors import LineError
from club.model import Club
from club.words import split_words

# Statements are applied in these rounds, so that each one finds everything
# it may refer to, wherever in the file that stands.
DECLARATIONS, FACTS, LEADERS = range(3)


def read_new_id(club, word):
    return values.read_id(word)


def read_text(club, word):
    return word[1:-1]


def known(kind, things, word):
    ident = values.read_id(word)
    if ident not in things:
        raise LineError(f"unknown {kind} {ident}")
    return ident


def read_member(club, word):
    return known("member", club.members, word)


def read_group(club, word):
    return known("group", club.groups, word)


def read_year(club, word):
    return values.read_year(word)


def read_amount(club, word):
    return values.read_amount(word)


def read_percentage(club, word):
    return values.read_percentage(word)


def fits(reader, word):
    """Whether the word is quoted exactly if the reader expects a text."""
    if reader is read_text:
        return word.startswith('"') and len(word) > 2
    return not word.startswith('"')


@dataclass(frozen=True)
class Kind:
    add: Callable
    round: int
    readers: tuple
    optional: tuple = ()

    def accepts(self, words):
        readers = self.readers + self.optional
        if not len(self.readers) <= len(words) <= len(readers):
            return False
        return all(map(fits, readers, words))

    def apply(self, club, line, words):
        readers = self.readers + self.optional
        read = [reader(club, word) for reader, word in zip(readers, words)]
        self.add(club, line, *read)


KINDS = {
    "member": Kind(Club.add_member, DECLARATIONS, (read_new_id, read_text)),
    "group": Kind(Club.add_group, DECLARATIONS, (read_new_id, read_text)),
    "join": Kind(Club.add_join, FACTS, (read_member, read_group),
                 (read_year, read_year)),
    "fee": Kind(Club.add_fee, FACTS, (read_group, read_year, read_amount)),
    "discount": Kind(Club.add_discount, FACTS, (read_member, read_percentage)),
    "paid": Kind(Club.add_payment, FACTS,
                 (read_member, read_year, read_amount)),
    "leader": Kind(Club.add_leader, LEADERS, (read_member, read_group)),
}


def parse_line(line):
    """The kind and the other words of a statement, or None if empty."""
    words = split_words(line)
    if not words:
        return None
    kind = KINDS.get(words[0])
    if kind is None or not kind.accepts(words[1:]):
        raise LineError("bad statement")
    return kind, words[1:]


def parse(text, errors):
    """All well-shaped statements as (line number, kind, words)."""
    statements = []
    for number, line in enumerate(text.split("\n"), start=1):
        try:
            statement = parse_line(line)
        except LineError as error:
            errors[number] = str(error)
            continue
        if statement:
            statements.append((number, *statement))
    return statements


def read_club(text):
    """The club of all correct lines, and the error lines in order."""
    club = Club()
    errors = {}
    statements = parse(text, errors)
    for number, kind, words in sorted(statements, key=lambda s: s[1].round):
        try:
            kind.apply(club, number, words)
        except LineError as error:
            errors[number] = str(error)
    return club, [f"line {n}: {errors[n]}" for n in sorted(errors)]
