"""Reading a record of a game."""

import re
from dataclasses import dataclass

from board import Cell
from game import Game, Header, Refusal, refuse_if
from rules import Rules

HEADER_PATTERN = re.compile(
    r"players (?P<players>[2-4])(?P<teams> teams)?"
    r"(?: size (?P<columns>[3-9])x(?P<rows>[3-9]))?"
    r"(?: stones (?P<stones>[1-9]|[1-4][0-9]|50))?"
)
"""The form of a header with everything it can hold."""

SETUP_WORDS = ("wall", "gem")
"""Words that begin a line which prepares the board."""

CELL_COUNTS = {
    "place": (1, 1),
    "raise": (1, 1),
    "move": (2, 2),
    "jump": (2, None),
    "pass": (0, 0),
    "resign": (0, 0),
}
"""Least and greatest number of cells after each word of play."""


@dataclass(frozen=True)
class RecordReader:
    """Replays the text of a record."""

    rules: Rules
    """The rules that hold."""

    def replay(self, text):
        """:return: The game after the last line of the record."""
        game = None
        lines = text.split("\n")
        if lines[-1] == "":
            lines.pop()
        for number, line in enumerate(lines, start=1):
            if self.is_note(line):
                continue
            try:
                if game is None:
                    game = Game(self.read_header(line), self.rules)
                else:
                    self.apply(game, line, number)
            except Refusal as refusal:
                raise Refusal(f"line {number}: {refusal}") from None
        refuse_if(game is None, "line 1: bad header")
        return game

    def is_note(self, line):
        """:return: Whether the line is skipped."""
        return self.rules.notes_allowed and (not line.strip(" ") or line[0] == "#")

    def read_header(self, line):
        """:return: What the header line says."""
        match = HEADER_PATTERN.fullmatch(line)
        refuse_if(match is None, "bad header")
        player_count = int(match["players"])
        refuse_if(match["teams"] and player_count != 4, "bad header")
        refuse_if(match["columns"] and self.rules.step < 2, "bad header")
        refuse_if(match["stones"] and self.rules.step < 9, "bad header")
        refuse_if(match["teams"] and self.rules.step < 18, "bad header")
        return Header(
            player_count,
            teams=bool(match["teams"]),
            columns=int(match["columns"] or 5),
            rows=int(match["rows"] or 5),
            stones=int(match["stones"]) if match["stones"] else None,
        )

    def apply(self, game, line, number):
        """Carry out one line after the header."""
        words = line.split(" ")
        if words[0] in SETUP_WORDS:
            self.apply_setup(game, words)
        elif words[0] == "undo":
            refuse_if(len(words) != 1 or not self.rules.knows("undo"), "bad move")
            game.undo()
        else:
            self.apply_play(game, words, number)

    def apply_setup(self, game, words):
        """Carry out a wall or gem line."""
        word = words[0]
        refuse_if(not self.rules.knows(word), "bad move")
        refuse_if(len(words) != (2 if word == "wall" else 3), "bad move")
        cell = self.read_cell(words[1])
        if word == "wall":
            game.add_wall(cell)
            return
        refuse_if(not re.fullmatch("[1-9]", words[2]), "bad move")
        game.add_gem(cell, int(words[2]))

    def apply_play(self, game, words, number):
        """Carry out a line of play."""
        refuse_if(len(words) < 2 or words[0] not in list("ABCD"), "bad move")
        letter, word, *cell_words = words
        refuse_if(word not in CELL_COUNTS or not self.rules.knows(word), "bad move")
        least, greatest = CELL_COUNTS[word]
        refuse_if(len(cell_words) < least, "bad move")
        refuse_if(greatest is not None and len(cell_words) > greatest, "bad move")
        cells = [self.read_cell(cell_word) for cell_word in cell_words]
        if word == "place":
            game.place(letter, cells[0], number)
        elif word == "raise":
            game.raise_tower(letter, cells[0])
        elif word == "move":
            game.move(letter, cells[0], cells[1], number)
        elif word == "jump":
            game.jump(letter, cells, number)
        elif word == "pass":
            game.pass_turn(letter)
        else:
            game.resign(letter)

    def read_cell(self, text):
        """:return: The cell the text names."""
        cell = Cell.parse(text)
        refuse_if(cell is None, "bad move")
        return cell
