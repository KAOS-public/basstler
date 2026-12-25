"""
The ``basstler code-questions`` commands, each answering one question about a commit's
code.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.code_catalogue.catalogue import CommitCatalogueReader
from basstler.code_catalogue.comparison import CatalogueComparison
from basstler.code_catalogue.effects.facts import FactsOfCommit
from basstler.code_questions.command_names import CodeQuestionsCommand
from basstler.code_questions.function_questions import (
    DescriptionQuestion,
    FunctionQuestion,
)
from basstler.code_questions.questions import (
    BodyChangeQuestion,
    CodeQuestion,
    FieldTypeQuestion,
    NameQuestion,
    SignatureTypeQuestion,
    SubclassQuestion,
)
from basstler.git.commands import GitCommandRunner
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its commands print through.
"""

code_questions_app = App(
    name=CodeQuestionsCommand.group,
    help="Answer questions about a commit's code, saying what the source leaves open.",
)
"""
The ``code-questions`` command group.
"""


def print_answer(question: CodeQuestion) -> None:
    """
    :param question: A question, whose answer is printed.
    """
    for line in question.answer().lines:
        logger.info(line)


def print_answer_about(
    question: type[NameQuestion],
    qualified_name: str,
    commit: str,
    file: PurePosixPath | None,
) -> None:
    """
    :param question: The kind of question.
    :param qualified_name: The name it is about.
    :param commit: The commit asked about, by any name git resolves.
    :param file: The file defining it, needed when several define its name.
    """
    reader = CommitCatalogueReader.at_revision(GitCommandRunner(Path.cwd()), commit)
    print_answer(question(reader.catalogue(), qualified_name, file))


@code_questions_app.command(name=CodeQuestionsCommand.SUBCLASSES)
def print_subclasses(
    qualified_name: str, *, commit: str = "HEAD", file: PurePosixPath | None = None
) -> None:
    """
    List every class inheriting from a class, at any depth, with the base it names.

    :param qualified_name: The class's full dotted path.
    :param commit: The commit asked about, by any name git resolves.
    :param file: The file defining it, needed when several define its name.
    """
    print_answer_about(SubclassQuestion, qualified_name, commit, file)


@code_questions_app.command(name=CodeQuestionsCommand.FIELDS_OF_TYPE)
def print_fields_of_type(
    qualified_name: str, *, commit: str = "HEAD", file: PurePosixPath | None = None
) -> None:
    """
    List every class with an attribute annotated with a type, inside a container too.

    :param qualified_name: The type's full dotted path.
    :param commit: The commit asked about, by any name git resolves.
    :param file: The file defining it, needed when several define its name.
    """
    print_answer_about(FieldTypeQuestion, qualified_name, commit, file)


@code_questions_app.command(name=CodeQuestionsCommand.FUNCTIONS_USING_TYPE)
def print_functions_using_type(
    qualified_name: str, *, commit: str = "HEAD", file: PurePosixPath | None = None
) -> None:
    """
    List every function with a parameter or result annotated with a type.

    :param qualified_name: The type's full dotted path.
    :param commit: The commit asked about, by any name git resolves.
    :param file: The file defining it, needed when several define its name.
    """
    print_answer_about(SignatureTypeQuestion, qualified_name, commit, file)


def facts_of(commit: str) -> FactsOfCommit:
    """
    :param commit: A commit of the current checkout, by any name git resolves.
    :return: What its functions do.
    """
    return FactsOfCommit.from_reader(
        CommitCatalogueReader.at_revision(GitCommandRunner(Path.cwd()), commit)
    )


@code_questions_app.command(name=CodeQuestionsCommand.FUNCTIONS)
def print_functions(
    condition: str, *, commit: str = "HEAD", undecided: int = 20, detail: bool = False
) -> None:
    """
    List every function a condition on what it does holds for, such as "changes(files)
    and not raises(ValueError)", and those the source leaves undecided.

    :param condition: Any of the conditions, joined by and, or, not and brackets.
    :param commit: The commit asked about, by any name git resolves.
    :param undecided: How many undecided functions to write out.
    :param detail: Whether to add the step that puts each function in the answer.
    """
    print_answer(FunctionQuestion(facts_of(commit), condition, undecided, detail))


@code_questions_app.command(name=CodeQuestionsCommand.EFFECTS)
def print_effects(
    qualified_name: str, *, commit: str = "HEAD", detail: bool = False
) -> None:
    """
    Describe in short what one function calls, changes, raises and reads, and what the
    source leaves open.

    :param qualified_name: The function's full dotted path.
    :param commit: The commit asked about, by any name git resolves.
    :param detail: Whether to add where each thing happens, what it rests on, and what
        decides the function's result.
    """
    print_answer(DescriptionQuestion(facts_of(commit), qualified_name, detail))


@code_questions_app.command(name=CodeQuestionsCommand.CHANGED_BODIES)
def print_changed_bodies(base: str, head: str) -> None:
    """
    List every definition two commits both have whose code differs, formatting, comments
    and documentation aside.

    :param base: The commit the change starts from, by any name git resolves.
    :param head: The commit it ends at.
    """
    print_answer(
        BodyChangeQuestion(
            CatalogueComparison.between(GitCommandRunner(Path.cwd()), base, head)
        )
    )
