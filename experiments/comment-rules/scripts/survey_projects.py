"""
Counts what every measured rule finds in every project.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterator
from pathlib import Path

from basstler.code_rules.survey import RepositorySurvey, SurveyResult
from basstler.git.commands import GitCommandRunner

from measurement import (
    ExperimentFile,
    Finding,
    Project,
    ProjectCount,
    ProjectList,
    Record,
    measured_checkers,
)

# %% reading a project


def checked_out(*, project: Project, clones: Path) -> Path:
    """
    :param project: A project.
    :param clones: Where projects are cloned to.
    :return: The project's files at its commit, fetched unless they are there.
    """
    directory = clones / project.name
    if not directory.exists():
        directory.mkdir(parents=True)
        git = GitCommandRunner(working_directory=directory)
        git.run("init", "--quiet")
        git.run("fetch", "--quiet", "--depth", "1", project.address, project.commit)
        git.run("checkout", "--quiet", project.commit)
    return directory


def findings_of(*, project: Project, result: SurveyResult) -> Iterator[Finding]:
    """
    :param project: A project.
    :param result: What the checkers find in it.
    :return: Its findings, without the code that breaks rules on purpose.
    """
    for finding in result.findings:
        if project.left_out is None or not finding.path.startswith(project.left_out):
            yield Finding(
                project_name=project.name,
                rule=finding.rule_name,
                path=finding.path,
                first_line=finding.first_line,
                last_line=finding.last_line,
                description=finding.description,
            )


# %% the command


def main() -> None:
    """
    Write the counts and the findings of every project.
    """
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("clones", type=Path, help="where the projects are cloned to")
    clones = parser.parse_args().clones.resolve()
    checkers = tuple(checker for checker, _ in measured_checkers().values())
    counts: list[ProjectCount] = []
    findings: list[Finding] = []
    for project in ProjectList.from_file().projects:
        directory = checked_out(project=project, clones=clones)
        result = RepositorySurvey(directory=directory, checkers=checkers).run()
        counts.append(
            ProjectCount(
                project_name=project.name,
                files=len(result.files),
                lines=result.line_count,
                unparsed_files=len(result.unparsed_paths),
            )
        )
        findings.extend(findings_of(project=project, result=result))
        Record.write_all(records=counts, path=ExperimentFile.COUNTS)
        Record.write_all(records=findings, path=ExperimentFile.FINDINGS)


if __name__ == "__main__":
    main()
