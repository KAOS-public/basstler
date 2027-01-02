<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/_static/logo/basstler-dark.svg">
  <img src="docs/_static/logo/basstler.svg" alt="basstler's logo" width="120">
</picture>

# basstler

Workflow tooling for Claude Code sessions: personal notes that follow you across sessions,
per-pull-request progress, multi-PR plans on a live plan site, stacked-pull-request
maintenance and an upstream review reader.

The name is the German word for someone who builds things themselves, and shares its
first letters with the surname of the person who wrote it, Bassiouny.

basstler is maintained in the [KAOS-public](https://github.com/KAOS-public)
organization on GitHub. Setting it up: [`docs/SETUP.md`](docs/SETUP.md).
Handing a line of work to someone else: [`docs/plan-handover.md`](docs/plan-handover.md).

## What is in this repository

| Path | What it is |
| --- | --- |
| `plugin/` | The Claude Code plugin: its manifest, the skills, and the bash hooks the skills and the session start run. |
| `.claude-plugin/marketplace.json` | The marketplace that lists the plugin, so this repository is what you add it from. |
| `packages/<part>/` | One distribution each (`basstler-core`, `basstler-git`, ... and the `basstler` meta-package): its `pyproject.toml`, its part of the `basstler` namespace package under `src/`, and its tests under `tests/`. Every hook and skill runs the package as `python -m basstler.<module>`. |
| `test_support/` | The helpers, fixtures and dataset the tests of several distributions share. |
| `pyproject.toml`, `uv.lock` | The uv workspace of the distributions, its development tools, and the versions it installs at. |
| `docs/` | The setup guide and the stacked-PR workflow. |

The plugin carries no Python, and the package carries no hooks: a session start installs the
package at the plugin's own version, so the two are always one release.

## Releasing

Every push to `main` that changes anything is a release once its Tests run passes, made by
`release.yml`. A commit whose tests fail is never tagged, so installs stay on the latest
release that passed, and the next passing commit releases everything merged since. An install
takes the package from its plugin's release tag, so a change merged without one would reach
no install at all. Every change counts, not only those to the package, since a list of
shipped paths would go stale.

- **A release is only a tag on the merge commit.** No file on `main` names the version -
  the build reads it from the tag (`hatch-vcs`), and `plugin/.claude-plugin/plugin.json`
  names none - so nothing is pushed to `main` after a merge.
- **The plugin is served from the `plugin-release` branch,** which the same atomic push
  moves to the tag's `plugin/` directory alone, alongside the `release` branch it moves to
  the tag (`.claude-plugin/marketplace.json` names it as the plugin's `ref`). Its
  `plugin.json` gains the release's `version`, so claude.ai and Claude Code show which
  release a synced plugin is. A synced plugin is therefore always a release, and its
  session start installs that same release: a merge whose tests fail, or are still
  running, reaches no install at all.
- **The workflow increments the latest release's patch,** or its minor or major part when a
  pull request merged since is labelled `release:minor` or `release:major`. It then
  publishes a GitHub release with generated notes.
- **`publish.yml` publishes every distribution to PyPI** once the release run finishes: it
  builds them all from the tagged commit with `uv build --all-packages` and publishes them
  through trusted publishing, so no token is stored, each distribution from a GitHub
  environment of its own, `pypi-<distribution>`, which the run creates. It needs a
  pending trusted publisher on PyPI for each distribution's name, naming this
  repository, `publish.yml` and that environment. A release whose publishing stopped
  is finished by re-running the failed run in the Actions tab (or starting `publish.yml` there with the tag, when no run
  exists); files PyPI already holds are skipped, so nothing is uploaded twice. Each wheel
  and source distribution carries `LICENSE` and `NOTICE`. Anyone can `pip install
  basstler` without `uv`.
- **A session start installs the tag its plugin's `plugin.json` names,** and a hook
  installs again once the plugin syncs to another release. Where the two still differ, as
  after an install that failed, the session start's `release:` line and check-setup's
  `basstler_version` row say so, the row with the status `mismatched`.

## The package's own environment

**Every session start gives `basstler` an environment of its own, without asking:** one per
project, under `~/.local/share/basstler/environments` (`$BASSTLER_HOME/environments` when
`BASSTLER_HOME` is set), from an interpreter the package supports, with the package installed
into it at that project's plugin release. Worktrees of a project share its environment, and a
session runs its project's environment in every repository it has attached; the session start
exports it as `$BASSTLER_ENVIRONMENT_DIRECTORY` and its interpreter as `$BASSTLER_PYTHON`. Its
`environments:` line names any environment it removed because its project directory is gone, and
any it could not remove. A project playbook without the `AbandonedEnvironmentRemoval` step
removes none, and its line then says `not checked`.

Releases before per-project environments shared one at `~/.local/share/basstler/venv`. Nothing
here uses it or removes it, since a project still on an older plugin runs it: delete it once
every project has updated its plugin.

What it installs from depends on where the plugin is:

- **A plugin installed on its own** installs `basstler==<version>` from PyPI, the version
  being the release its `plugin.json` names, and uses the environment only once
  `python -m basstler --help` runs in it. When PyPI is out of reach, does not have the release
  yet (the plugin branch moves with the tag, before the files are uploaded) or the package
  does not run, it shallow-clones this repository at `<tag>` into
  `$BASSTLER_HOME/releases/<tag>` and syncs every distribution from that clone's `uv.lock`,
  not editable. A plugin naming none - a copy of the
  source tree outside a clone - installs nothing: session start says so on its
  `dependencies:` line, every hook stops with the same reason, and setup reports it as
  `mismatched`. Reinstall the plugin from the marketplace.
- **A plugin run from a clone of this repository** syncs that clone's `uv.lock` editable, so
  `import basstler` is the clone's own source.

Both create the environment and install with `uv`, the one tool that installs the workspace
from its lock and fetches a supported interpreter where none is installed. Where no `uv` is
on the path, it is installed into `$BASSTLER_HOME/uv` with the `pip` of the newest supported
interpreter - `python3.1x` on the path, then `py -3.1x` on Windows - and otherwise with the
`pip` on the path.

Three things bound it:

- **Only for someone who has already set the tooling up.** The hook stops before this
  point when it cannot reach your personal-notes branch, so a project that has never run
  `/setup-personal-notes` installs nothing at all.
- **Only what is missing or out of date.** The usual start finds the environment installed
  from the source the plugin names, looks the requirements up and runs no installer. A
  plugin update names a new source, and the environment is installed into again - also
  when the plugin is synced during a session, which a hook notices from the plugin's
  content changing since the install.
- **Never fatal.** No `pip` to install `uv` with, or no network: the summary's
  `dependencies:` line says so, naming the command to run, and the rest of the run carries
  on.

An Actions runner reaches no session hook, so a workflow that runs a module installs the
package itself - `tests/test_package_contract.py` finds every such workflow and checks that
it does.

## Running it

Every entry point is run as a module, by the package's own interpreter:

```bash
"$BASSTLER_PYTHON" -m basstler.stack configuration
"$BASSTLER_PYTHON" -m basstler.maintenance run-report --json
"$BASSTLER_PYTHON" -m basstler.plan_site --help
```

The hooks and the skills that call them all use `"${BASSTLER_PYTHON}" -m "${SOME_MODULE}"`,
with the interpreter and each module named once in
`plugin/hooks/resolve-personal-notes-config.sh`. A session finds that file through
`BASSTLER_PLUGIN_ROOT`, which the plugin's session start exports.

`basstler code-rules check` reports the code of a change that breaks a code rule. In the
`[tool.basstler.code-rules]` table of its `pyproject.toml` a project sets how many lines
the body of a function (`function-length-limit`, 20 unless set) and a module
(`module-length-limit`, 500 unless set) may have, and leaves out whole rules
(`disabled-rules`).

CI tests the commands with the git of GitHub's Ubuntu and Windows images, and they were
tried by hand with git 2.30.2, the one of Debian 11, where `basstler stack check` answers
`UNKNOWN` for every branch, as with any git before 2.38.

## Developing it

```bash
uv sync --frozen --all-packages
.venv/bin/python -m basstler.affected_tests run
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pyrefly check
```

The second command runs the tests as CI runs them: each distribution's tests in a pytest
process and an environment of their own under `.venv/suites`, holding only that
distribution and what its `pyproject.toml` lists, then the tests of `test_support` in the
environment of `basstler`, which holds every distribution. Arguments after `--` reach
every pytest: CI adds `-p basstler_testing.suite_shard --shard-index <i> --shard-count <n>`
to run one of its shards, and `--resolution lowest-direct` installs the lowest versions
the requirements allow, as CI does on the oldest Python (it rewrites `uv.lock`).

A distribution whose tests read files outside its own directory, the directories of the
distributions it installs and `test_support` declares them in its `pyproject.toml`, under
`[tool.basstler.suite-reads]`: `paths` lists each file or directory (a directory covers
everything under it), and `git = true` says the tests read the repository through git.
`test_support` declares its own in the root `pyproject.toml`. The `Suite reads` workflow
records what each suite reads on every push to `main` and names any read no declaration
covers.

On a pull request, CI runs only the suites its changes can affect:
`--changed-since HEAD^1` lists the changed files, and a suite runs when one is in its own
areas or its declared reads, or when it reads through git. A change to `uv.lock`, a
`pyproject.toml`, `test_support`, `.github` or `scripts` runs every suite, and so does the
label `full-tests` (it applies from the next push). A changed file no suite has in its own
areas or its declared reads runs no suite (`--unread-file runs-no-suite`); a suite reading
such a file has to declare it. The run's summary names each suite run or skipped, and why.
One shard runs them all unless the long suite of `packages/basstler` is among them.
A draft runs only the versions in `uv.lock`, on the newest Python; the lowest versions run
once it is marked ready, or on the draft too when it changes `uv.lock` or a
`pyproject.toml` or has the label `full-tests`. A draft's result is named
`Draft tests passed`, never `Tests passed`.
Marking a draft ready leaves out each Python every shard of which passed in the last run
on the same head commit, the same base commit and the same suites; `Tests passed` reads
that run again and names it in its summary. In every other case both run.
Windows chooses the same way once the pull request is ready for review, and runs nothing
when only Markdown outside `packages` and `test_support` changed. A push to `main` always
runs every suite, on both.

The hook tests run `python3`, so each environment comes first on the path, and the plan
page's script is tested in the headless Chromium Playwright installs. `ruff check`
enforces the mechanical code rules, configured in `pyproject.toml`. `pyrefly check`
checks the types of the distributions `[tool.pyrefly]` there lists. Python is formatted
by `python scripts/format_docstrings.py <files>` (ruff format, then docformatter where
ruff keeps its result), also run as a pre-commit hook. The rule-check, shellcheck and
AGENTS.md hooks run `.venv/bin/python`, so they need the environment set up above. To
try a change in a real session, start Claude Code with `--plugin-dir plugin`: the plugin
then sits in this clone, and syncs the clone editable.

### Trying it on Windows

On a Windows computer basstler needs no Docker: it installs and runs there as on Linux,
the local plan site included. The image is only a clean Windows to try a change on.

`docker/windows/Dockerfile` builds a Windows computer with Python, Git for Windows, the
GitHub CLI and this checkout installed with what its tests need. Windows containers run
only on a Windows host, with Docker switched to Windows containers:

```powershell
docker build --file docker/windows/Dockerfile --tag basstler-windows .
docker run --rm basstler-windows
docker run --rm -it basstler-windows powershell
```

The second command installs the local plan site's service and checks the Task Scheduler
task and Start Menu shortcut it leaves. No user is logged on in a container, so the task
never runs there; on a Windows desktop, `docker/windows/check-local-site.ps1` also waits
for the site to answer.

### Developing against krrood

basstler-core requires krrood-core from PyPI. For a change spanning both repositories, clone
[cognitive_robot_abstract_machine](https://github.com/cram2/cognitive_robot_abstract_machine)
next to `basstler`, add this line under `[tool.uv.sources]` in the root `pyproject.toml`,
and sync without `--frozen`:

```toml
krrood-core = { path = "../cognitive_robot_abstract_machine/krrood/krrood-core", editable = true }
```

```bash
uv sync --all-packages
```

krrood-core is then installed editable from the checkout. Never commit that line or the
`uv.lock` the sync rewrites: CI has no krrood checkout, so its `uv lock --check` and every
`uv sync --frozen` fail on them. A change needing unreleased krrood lands only once a krrood
release carries it, with the requirement's lower bound raised to that release: CI also runs
every distribution's tests at the lowest version each requirement allows.

## Licence

basstler was written by Abdelrhman Bassiouny (<bido.bassuny@gmail.com>), independently of any
employer or institution, and is maintained in the
[KAOS-public](https://github.com/KAOS-public) organization, which Abdelrhman
Bassiouny co-founded. It is licensed under
the [Apache License 2.0](LICENSE). The few modules adapted from
[krrood](https://github.com/cram2/cognitive_robot_abstract_machine/tree/main/krrood) keep
krrood's licence, the LGPL-3.0; [NOTICE](NOTICE) names them. basstler-core also
depends on krrood-core, a package of its own under the BSD-3-Clause licence.

What stays in basstler, and how it relates to the paid BasstlerHub service built on it,
is in [STEWARDSHIP.md](STEWARDSHIP.md).

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).
