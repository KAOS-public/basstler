"""
The commands a shell command line runs, read apart from the text it only mentions:
quoted text, here-documents and comments.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.bash import (
    ShellExpansionCharacter,
    ShellListOperator,
    ShellMetacharacter,
    ShellQuote,
)
from basstler.json_model import ValidatedJSONModel

# %% the words of the shell's grammar


class ShellSyntax(StrEnum):
    """
    The texts, beside single metacharacters, that shape a command line.
    """

    COMMAND_SUBSTITUTION = "$("
    """
    Opens a command whose output replaces it.
    """

    PARAMETER_BRACE = "${"
    """
    Opens a parameter expansion.
    """

    PARAMETER_BRACE_END = "}"
    """
    Closes a parameter expansion.
    """

    HERE_DOCUMENT = "<<"
    """
    Starts a here-document, whose text follows on the next lines.
    """

    HERE_STRING = "<<<"
    """
    Gives a command its next word as input.
    """

    INDENTED_DOCUMENT = "-"
    """
    Right after :attr:`HERE_DOCUMENT`, lets the document be indented by tabs.
    """

    COMMENT = "#"
    """
    At a word's start, makes the rest of the line a comment.
    """

    LINE_END = "\n"
    """
    Ends a command.
    """


class ShellReservedWord(StrEnum):
    """
    The words that stand before or after commands without being a program.
    """

    IF = "if"
    THEN = "then"
    ELSE_IF = "elif"
    ELSE = "else"
    WHILE = "while"
    UNTIL = "until"
    END_IF = "fi"
    DO = "do"
    END_DO = "done"
    NOT = "!"
    GROUP = "{"
    END_GROUP = "}"
    TIME = "time"


class CommandRunner(StrEnum):
    """
    The programs that run the command given as their arguments.
    """

    ENVIRONMENT = "env"
    SUPERUSER = "sudo"
    COMMAND = "command"
    EXECUTE = "exec"
    KEEP_RUNNING = "nohup"
    TIME_LIMIT = "timeout"
    PRIORITY = "nice"
    BUFFERING = "stdbuf"
    EACH_ARGUMENT = "xargs"


class ScriptRunner(StrEnum):
    """
    The programs that run a script given as text.
    """

    BASH = "bash"
    SHELL = "sh"
    EVALUATE = "eval"

    @property
    def needs_option(self) -> bool:
        """
        Whether the script is text only after an option, and a file's path without it.
        """
        return self is not ScriptRunner.EVALUATE


SCRIPT_OPTION_LETTER = "c"
"""
The short option after which :class:`ScriptRunner` programs take a script as text.
"""


# %% a command


class ShellArguments(ValidatedJSONModel):
    """
    What a session's shell tool is called with.
    """

    command: str
    """
    The command line as the session wrote it.
    """


@dataclass(frozen=True)
class ShellCommand:
    """
    One command as the shell runs it: a program and its arguments, unquoted.
    """

    words: tuple[str, ...]
    """
    The program, then its arguments; a substitution stands as it was written.
    """

    @property
    def program_name(self) -> str:
        """
        The program, without the directory it is in.
        """
        return PurePosixPath(self.words[0]).name

    @property
    def script_text(self) -> str | None:
        """
        The script the command runs, ``None`` when it is given none as text.
        """
        if self.program_name not in tuple(ScriptRunner):
            return None
        arguments = self.words[1:]
        if not ScriptRunner(self.program_name).needs_option:
            return " ".join(arguments)
        for position, argument in enumerate(arguments):
            if not argument.startswith("-"):
                return None
            if not argument.startswith("--") and SCRIPT_OPTION_LETTER in argument:
                return next(iter(arguments[position + 1 :]), None)
        return None

    def calls_of(self, program_name: str) -> list[ShellCommand]:
        """
        :param program_name: A program.
        :return: The calls of that program this command makes, itself or by running
            another command or script.
        """
        if self.program_name == program_name:
            return [ShellCommand((program_name, *self.words[1:]))]
        if self.script_text is not None:
            return ShellScript(self.script_text).calls_of(program_name)
        if self.program_name not in tuple(CommandRunner):
            return []
        for position, word in enumerate(self.words):
            if PurePosixPath(word).name in (program_name, *ScriptRunner):
                return ShellCommand(self.words[position:]).calls_of(program_name)
        return []


# %% a script


@dataclass(frozen=True)
class ShellScript:
    """
    Text the shell runs, such as a session's command line.
    """

    text: str
    """
    The script as written.
    """

    @cached_property
    def commands(self) -> tuple[ShellCommand, ...]:
        """
        Every command the script runs, a substituted one before the command it is in; a
        script the shell would refuse is read as far as it goes.
        """
        reader = ShellReader(self.text)
        reader.read_commands()
        return tuple(reader.commands)

    def calls_of(self, program_name: str) -> list[ShellCommand]:
        """
        :param program_name: A program.
        :return: Every call of that program the script makes, in order.
        """
        return [
            call for command in self.commands for call in command.calls_of(program_name)
        ]


# %% reading a script


@dataclass
class CommandWords:
    """
    The words of the command being read.
    """

    words: list[str] = field(default_factory=list)
    """
    The words read so far.
    """

    word: str | None = None
    """
    The word being read, ``None`` between words.
    """

    awaits_target: bool = False
    """
    Whether the next word is a redirection's target, which is no argument.
    """

    def extend(self, text: str) -> None:
        """
        Add *text* to the word being read, starting one where there is none.
        """
        self.word = (self.word or "") + text

    def end_word(self) -> None:
        """
        Finish the word being read, leaving out a redirection's target.
        """
        if self.word is None:
            return
        if not self.awaits_target:
            self.words.append(self.word)
        self.awaits_target = False
        self.word = None

    def start_redirection(self) -> None:
        """
        Finish the word before a redirection, unless it is the redirected descriptor.
        """
        if self.word is not None and self.word.isdigit():
            self.word = None
        self.end_word()

    def command(self) -> ShellCommand | None:
        """
        :return: The command read, without the reserved words and variable assignments
            before its program; ``None`` when there is no program.
        """
        self.end_word()
        for position, word in enumerate(self.words):
            name, assignment, _ = word.partition("=")
            is_assignment = assignment and name.isidentifier()
            if not is_assignment and word not in tuple(ShellReservedWord):
                return ShellCommand(tuple(self.words[position:]))
        return None


@dataclass(frozen=True)
class HereDocument:
    """
    A here-document whose text is still to come.
    """

    delimiter: str
    """
    The line ending it.
    """

    is_indented: bool
    """
    Whether tabs before :attr:`delimiter` are ignored.
    """


@dataclass
class ShellReader:
    """
    Reads a script from its start, collecting the commands it runs.
    """

    text: str
    """
    The script.
    """

    position: int = 0
    """
    How far it is read.
    """

    commands: list[ShellCommand] = field(default_factory=list)
    """
    The commands read so far.
    """

    @property
    def is_finished(self) -> bool:
        """
        Whether the whole script is read.
        """
        return self.position >= len(self.text)

    def takes(self, expected: str) -> bool:
        """
        :return: Whether *expected* comes next, which is then read.
        """
        if not self.text.startswith(expected, self.position):
            return False
        self.position += len(expected)
        return True

    def take_character(self) -> str:
        """
        :return: The next character, empty at the script's end.
        """
        character = self.text[self.position : self.position + 1]
        self.position += 1
        return character

    def take_until(self, closing: str) -> str:
        """
        :return: The text up to *closing*, which is read too, or to the script's end.
        """
        found = self.text.find(closing, self.position)
        end = len(self.text) if found < 0 else found
        taken = self.text[self.position : end]
        self.position = end + len(closing)
        return taken

    def written_by(self, read: Callable[[], object]) -> str:
        """
        :param read: Reads on from the present position.
        :return: The script's text it read.
        """
        start = self.position
        read()
        return self.text[start : self.position]

    # %% commands

    def read_commands(self, closing: str | None = None) -> None:
        """
        Read commands up to *closing*, or to the script's end without one.
        """
        current = CommandWords()
        documents: list[HereDocument] = []
        while not self.is_finished:
            if closing is not None and self.takes(closing):
                break
            if self.takes(ShellSyntax.LINE_END):
                self.finish(current)
                self.skip_documents(documents)
                current, documents = CommandWords(), []
            elif self.takes_separator():
                self.finish(current)
                current = CommandWords()
            elif self.takes(ShellMetacharacter.SUBSHELL_START):
                self.finish(current)
                current = CommandWords()
                self.read_commands(ShellMetacharacter.SUBSHELL_END)
            elif self.is_at_redirection():
                self.read_redirection(current, documents)
            else:
                self.read_word_part(current)
        self.finish(current)

    def finish(self, current: CommandWords) -> None:
        """
        Collect the command *current* holds, if any.
        """
        command = current.command()
        if command is not None:
            self.commands.append(command)

    def takes_separator(self) -> bool:
        """
        :return: Whether one command ends here and another may start; the separator is
            then read.
        """
        redirects_both = self.text.startswith(
            f"{ShellMetacharacter.BACKGROUND}{ShellMetacharacter.OUTPUT_REDIRECTION}",
            self.position,
        )
        if redirects_both:
            return False
        return any(
            self.takes(separator)
            for separator in (
                *ShellListOperator,
                ShellMetacharacter.PIPE,
                ShellMetacharacter.BACKGROUND,
                ShellMetacharacter.SUBSHELL_END,
            )
        )

    # %% words

    def read_word_part(self, current: CommandWords) -> None:
        """
        Read the next piece of a word, or what stands between two words.
        """
        if self.takes(ShellQuote.SINGLE_QUOTE):
            current.extend(self.take_until(ShellQuote.SINGLE_QUOTE))
        elif self.takes(ShellQuote.DOUBLE_QUOTE):
            current.extend(self.double_quoted())
        elif self.takes(f"{ShellQuote.ESCAPE}{ShellSyntax.LINE_END}"):
            return
        elif self.takes(ShellQuote.ESCAPE):
            current.extend(self.take_character())
        elif self.is_at_expansion():
            current.extend(self.written_by(self.read_expansion))
        elif current.word is None and self.takes(ShellSyntax.COMMENT):
            self.take_until(ShellSyntax.LINE_END)
            self.position -= len(ShellSyntax.LINE_END)
        else:
            character = self.take_character()
            if character.isspace():
                current.end_word()
            else:
                current.extend(character)

    def double_quoted(self) -> str:
        """
        :return: The text up to the closing double quote, its substitutions' commands
            read.
        """
        text = ""
        while not self.is_finished and not self.takes(ShellQuote.DOUBLE_QUOTE):
            if self.takes(ShellQuote.ESCAPE):
                escaped = self.take_character()
                is_special = escaped in (
                    *ShellExpansionCharacter,
                    ShellQuote.DOUBLE_QUOTE,
                    ShellQuote.ESCAPE,
                )
                text += escaped if is_special else f"{ShellQuote.ESCAPE}{escaped}"
            elif self.is_at_expansion():
                text += self.written_by(self.read_expansion)
            else:
                text += self.take_character()
        return text

    def is_at_expansion(self) -> bool:
        """
        :return: Whether an expansion enclosing text comes next.
        """
        return self.text.startswith(
            (
                ShellSyntax.COMMAND_SUBSTITUTION,
                ShellSyntax.PARAMETER_BRACE,
                ShellExpansionCharacter.COMMAND_SUBSTITUTION,
            ),
            self.position,
        )

    def read_expansion(self) -> None:
        """
        Read an expansion, collecting the commands a substitution runs.
        """
        if self.takes(ShellSyntax.COMMAND_SUBSTITUTION):
            self.read_commands(ShellMetacharacter.SUBSHELL_END)
        elif self.takes(ShellSyntax.PARAMETER_BRACE):
            self.take_until(ShellSyntax.PARAMETER_BRACE_END)
        elif self.takes(ShellExpansionCharacter.COMMAND_SUBSTITUTION):
            script = self.take_until(ShellExpansionCharacter.COMMAND_SUBSTITUTION)
            self.commands.extend(ShellScript(script).commands)

    # %% redirections

    def is_at_redirection(self) -> bool:
        """
        :return: Whether a redirection or a process substitution comes next.
        """
        return self.text.startswith(
            (
                ShellMetacharacter.INPUT_REDIRECTION,
                ShellMetacharacter.OUTPUT_REDIRECTION,
                ShellMetacharacter.BACKGROUND,
            ),
            self.position,
        )

    def read_redirection(
        self, current: CommandWords, documents: list[HereDocument]
    ) -> None:
        """
        Read a redirection's operator, whose target is no word of *current*, or a whole
        process substitution, which is one.

        :param documents: Where a here-document is added, its text still to come.
        """
        if self.text.startswith(ShellMetacharacter.SUBSHELL_START, self.position + 1):
            current.extend(self.written_by(self.read_process_substitution))
            return
        current.start_redirection()
        is_document = not self.text.startswith(ShellSyntax.HERE_STRING, self.position)
        if is_document and self.takes(ShellSyntax.HERE_DOCUMENT):
            documents.append(self.here_document())
            return
        while not self.is_finished and self.is_at_redirection():
            self.position += 1
        current.awaits_target = True

    def read_process_substitution(self) -> None:
        """
        Read a command standing for a file, collecting the commands it runs.
        """
        self.position += 1
        self.takes(ShellMetacharacter.SUBSHELL_START)
        self.read_commands(ShellMetacharacter.SUBSHELL_END)

    def here_document(self) -> HereDocument:
        """
        :return: The here-document whose operator was just read.
        """
        is_indented = self.takes(ShellSyntax.INDENTED_DOCUMENT)
        delimiter = CommandWords()
        while not delimiter.words and not self.is_finished:
            is_word_over = self.text.startswith(
                (ShellSyntax.LINE_END, *ShellMetacharacter), self.position
            )
            if is_word_over:
                break
            if delimiter.word is None and self.takes(" "):
                continue
            self.read_word_part(delimiter)
        delimiter.end_word()
        return HereDocument("".join(delimiter.words), is_indented)

    def skip_documents(self, documents: list[HereDocument]) -> None:
        """
        Read past the text of *documents*, which starts here.
        """
        for document in documents:
            while not self.is_finished:
                line = self.take_until(ShellSyntax.LINE_END)
                if document.is_indented:
                    line = line.lstrip("\t")
                if line == document.delimiter:
                    break
