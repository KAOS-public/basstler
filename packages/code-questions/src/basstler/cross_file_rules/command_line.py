"""
The ``basstler cross-file-rules`` commands, each reading one commit as a whole.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path, PurePosixPath

from cyclopts import App

from basstler.cross_file_rules.command_names import CrossFileRulesCommand
from basstler.cross_file_rules.keyword_fix import KeywordArgumentFixer
from basstler.cross_file_rules.mixin_fix import FieldMixinFixer
from basstler.cross_file_rules.positional_call import PositionalCallRule
from basstler.cross_file_rules.repeated_body import RepeatedBodyRule
from basstler.cross_file_rules.repeated_field import RepeatedFieldRule
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rules import CROSS_FILE_RULES
from basstler.cross_file_rules.unused_method import UnusedMethodRule
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(__name__)
"""
This module's logger, which is also what its commands print through.
"""

cross_file_rules_app = App(
    name=CrossFileRulesCommand.group,
    help="Find and fix what only reading the whole repository shows.",
)
"""
The ``cross-file-rules`` command group.
"""


class RuleChoice(StrEnum):
    """
    The rules a survey can be limited to.
    """

    REPEATED_FIELD = RepeatedFieldRule.name
    """
    A field several classes declare alike.
    """

    POSITIONAL_CALL = PositionalCallRule.name
    """
    A call whose arguments only their place tells apart.
    """

    REPEATED_BODY = RepeatedBodyRule.name
    """
    A function body written twice.
    """

    UNUSED_METHOD = UnusedMethodRule.name
    """
    A function only tests use.
    """


class FixChoice(StrEnum):
    """
    The rules whose hits can be rewritten.
    """

    REPEATED_FIELD = RepeatedFieldRule.name
    """
    Move the field into a mixin.
    """

    POSITIONAL_CALL = PositionalCallRule.name
    """
    Name the parameters in the call.
    """


FIXERS = {
    FixChoice.REPEATED_FIELD: FieldMixinFixer(),
    FixChoice.POSITIONAL_CALL: KeywordArgumentFixer(),
}
"""
What rewrites the hits of each rule.
"""


@cross_file_rules_app.command(name=CrossFileRulesCommand.SURVEY)
def print_survey(
    checkout: Path | None = None,
    *,
    commit: str = "HEAD",
    rule: tuple[RuleChoice, ...] = tuple(RuleChoice),
    leave_out: tuple[PurePosixPath, ...] = (),
) -> None:
    """
    List every place of a commit that breaks a rule.

    :param checkout: The repository, the current directory when left out.
    :param commit: The commit read, by any name git resolves.
    :param rule: A rule to apply, every one when left out.
    :param leave_out: A directory whose code is not the repository's own.
    """
    code = RepositoryCode.at_revision(checkout or Path.cwd(), commit, leave_out)
    for choice in rule:
        hits = CROSS_FILE_RULES[choice].hits(code)
        logger.info(f"{choice}: {len(hits)}")
        for hit in hits:
            logger.info(f"  {hit.subject}: {hit.explanation}")
            for place in hit.places:
                file = place.file.as_posix()
                logger.info(f"    {file}:{place.lines.first} {place.name}")


@cross_file_rules_app.command(name=CrossFileRulesCommand.FIX)
def write_fix(
    rule: FixChoice,
    checkout: Path | None = None,
    *,
    leave_out: tuple[PurePosixPath, ...] = (),
) -> None:
    """
    Rewrite what breaks a rule in the files of a checkout without uncommitted changes,
    and list what is left with the reason.

    :param rule: The rule.
    :param checkout: The checkout, the current directory when left out.
    :param leave_out: A directory whose code is not the repository's own.
    """
    directory = checkout or Path.cwd()
    plan = FIXERS[rule].plan(RepositoryCode.at_revision(directory, "HEAD", leave_out))
    files = plan.write(directory)
    logger.info(f"fixed {len(plan.fixed)} places in {len(files)} files")
    logger.info(f"left {len(plan.refusals)} places")
    for refusal in plan.refusals:
        place = refusal.place
        file = place.file.as_posix()
        logger.info(f"  {file}:{place.lines.first} {place.name}: {refusal.reason}")
