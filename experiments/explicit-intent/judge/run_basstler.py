"""Behaviour checks, written from each goal text, for the drawn basstler answers, run on the whole file each run wrote.

usage: <the snapshot's environment python> run_basstler.py <experiment> <draw-key.json>
"""

# %% loading
import ast
import importlib.util
import json
import logging
import pathlib
import subprocess
import sys
import tempfile
from dataclasses import dataclass

sys.dont_write_bytecode = True
root = pathlib.Path(sys.argv[1])
key = json.loads(pathlib.Path(sys.argv[2]).read_text())
work = pathlib.Path(tempfile.mkdtemp())


def load(number):
    run = json.loads((root / "runs" / f"{key[number]['run']}.json").read_text())
    path = work / f"answer_{number}.py"
    path.write_text(run["code"])
    spec = importlib.util.spec_from_file_location(f"answer_{number}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def outcome(call):
    try:
        return call()
    except Exception as error:
        return f"raised {type(error).__name__}: {str(error)[:80]}"


def folder():
    return pathlib.Path(tempfile.mkdtemp(dir=work))


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, encoding="utf-8", check=True).stdout.strip()


def repository():
    directory = folder()
    git(directory, "init", "-q", "-b", "main")
    git(directory, "config", "user.name", "judge")
    git(directory, "config", "user.email", "judge")
    git(directory, "commit", "-q", "--allow-empty", "-m", "one")
    return directory


# %% cases
def file_uri(module):
    def run(text):
        return (lambda node: None if node is None else ast.unparse(node))(module.path_after_file_scheme(formatted=ast.parse(text).body[0].value))

    wanted = {'f"file://{p}"': "p", 'f"file://{a.b()}"': "a.b()", 'f"file:///{p}"': None, 'f"file://{p}/x"': None,
              'f"file://{p!r}"': None, 'f"file://{p:}"': None, 'f"file://{p=}"': None, 'f"see file://{p}"': None}
    return [(t, lambda t=t: run(t), v) for t, v in wanted.items()]


def pending(module):
    from basstler.plan.model import PlanManifest
    text = ("plan_id: p\ntitle: t\ndefault_repository: o/default\nitems:\n- id: a\n  status: done\n  pull_request_number: 1\n- id: b\n  status: in_progress\n  pull_request_number: 2\n"
            "- id: c\n  status: not_started\n- id: d\n  status: not_started\n  pull_request_number: 4\n  repository: o/other\n")
    path = folder() / "plan.yaml"
    path.write_text(text)
    manifest = PlanManifest.from_file(path)
    first = manifest.items[1]
    return [("pending", lambda: {k: (v[0].full_name if hasattr(v[0], "full_name") else str(v[0]), v[1]) for k, v in module.pending_pull_requests(manifest).items()}
             if first.pull_request_number else "fixture has no pull request numbers", {"b": ("o/default", 2), "d": ("o/other", 4)})]


def dependents(module):
    from basstler.plan.dependencies import PlanDirectory
    directory = folder()
    for plan, items in (("x", "- id: one\n  depends_on: [billing/export]\n- id: two\n  depends_on: [billing/export-csv]\n"),
                        ("a", "- id: three\n  depends_on: [billing/export]\n")):
        (directory / plan).mkdir()
        (directory / plan / "plan.yaml").write_text(f"id: {plan}\nitems:\n{items}")
    (directory / "bad").mkdir()
    (directory / "bad" / "plan.yaml").write_text("- just a list\n")
    plans = PlanDirectory(directory)
    return [("matches", lambda: [(d, r.plan_id, r.item_identifier) for d, r in module.find_dependents_blocked_by_deferral(plans, {"export": ["billing/export"]})],
             [("export", "a", "three"), ("export", "x", "one")]),
            ("no directory", lambda: module.find_dependents_blocked_by_deferral(None, {"e": ["b/e"]}), [])]


def brief_shares(module):
    from basstler.plan.model import PlanManifest
    from basstler.plan.size_limits import Plan, Roadmap
    path = folder() / "plan.yaml"
    path.write_text("id: p\ntitle: t\nitems:\n- id: a\n  title: aaa\n- id: b\n  title: bbb\n")
    manifest = PlanManifest.from_file(path)
    plan = outcome(lambda: Plan(manifest=manifest, roadmap=Roadmap([], [])))
    return [("standing rules first", lambda: module.find_oversized_brief_shares(plan, 11, 10, 10**6), [(None, 11)]),
            ("limits are inclusive", lambda: module.find_oversized_brief_shares(plan, 10, 10, 10**6), []),
            ("every item without a stored manifest", lambda: [i for i, _ in module.find_oversized_brief_shares(plan, 0, 10, 0)], [plan.manifest.items[0].identifier, plan.manifest.items[1].identifier])]


def plan_repository(module):
    from basstler.shell_configuration import FetchedBranchReference
    checkout = repository()
    (checkout / "hub.md").write_text("")
    git(checkout, "add", "hub.md")
    git(checkout, "commit", "-qm", "hub")
    module.recorded_site = lambda: "consulted"
    run = lambda name: module.find_plan_repository(project_root=checkout, hub_path=pathlib.PurePath(name))

    def fetched(name):
        git(checkout, "update-ref", str(FetchedBranchReference.PERSONAL_NOTES), "HEAD")
        return run(name)

    return [("never fetched", lambda: run("hub.md"), None), ("missing page", lambda: fetched("none.md"), None), ("empty page counts", lambda: fetched("hub.md"), "consulted")]


def locate(module):
    from basstler.github.repository import Repository
    return [("address", lambda: module.locate_plan_manifest(Repository("o", "n"), pathlib.PurePosixPath(".claude/plans"), "p", "plan.yaml", "notes"),
             "repos/o/n/contents/.claude/plans/p/plan.yaml?ref=notes")]


def refresh_branch(module):
    from basstler.git.commands import GitCommandRunner
    local, remote = repository(), folder()
    git(remote, "init", "-q", "--bare")
    runner = GitCommandRunner(local)

    def run():
        first = git(local, "rev-parse", "HEAD")
        module.replace_refresh_branch(git=runner, remote=str(remote), commit=first, branch_reference="refs/heads/refresh/1")
        git(local, "commit", "-q", "--amend", "--allow-empty", "-m", "two")
        second = git(local, "rev-parse", "HEAD")
        done = module.replace_refresh_branch(git=runner, remote=str(remote), commit=second, branch_reference="refs/heads/refresh/1")
        return done.succeeded, git(remote, "rev-parse", "refs/heads/refresh/1") == second

    return [("overwrites", run, (True, True)),
            ("unreachable does not raise", lambda: module.replace_refresh_branch(git=runner, remote=str(folder() / "none"), commit="HEAD", branch_reference="refs/heads/x").succeeded, False)]


def reconcile(module):
    base_text = "id: p\ntitle: t\nitems:\n- id: a\n  title: one\n  status: not_started\n- id: b\n  title: two\n  status: not_started\n"

    def run(base, edited, current, read="items"):
        folders = []
        for text in (base, edited, current):
            directory = folder()
            if text is not None:
                (directory / "plan.yaml").write_text(text)
            folders.append(directory)
        destination = folder() / "out"
        module.reconcile_plan_edit(base=folders[0], edited=folders[1], current=folders[2], destination=destination)
        out = destination / "plan.yaml"
        return out.read_text() if out.exists() else None

    mine, theirs = base_text.replace("title: one", "title: mine"), base_text.replace("title: two", "title: theirs")
    added = base_text + "- id: c\n  title: three\n  status: not_started\n"
    return [("both edits kept", lambda: run(base_text, mine, theirs), mine.replace("title: two", "title: theirs")),
            ("item added and other edited", lambda: run(base_text, added, theirs), added.replace("title: two", "title: theirs")),
            ("new plan", lambda: run(None, base_text, None), base_text),
            ("same value is no dispute", lambda: run(base_text, mine, mine), mine),
            ("dispute", lambda: outcome(lambda: run(base_text, mine, base_text.replace("title: one", "title: other"))).split(":")[0], "raised ConcurrentEditError"),
            ("deleted meanwhile", lambda: outcome(lambda: run(base_text, mine, None)).split(":")[0], "raised PlanRemovedSinceReadError"),
            ("session drops an untouched plan", lambda: run(base_text, None, base_text), None),
            ("comment kept from current", lambda: run(base_text, mine, "# keep\n" + base_text), "# keep\n" + mine)]


def identity(module):
    from basstler.github.client import GitHubAttemptReader
    from basstler.github.exceptions import GitHubCredentialUnavailableError

    class UnavailableCredential(GitHubAttemptReader):
        def attempt_get(self, path):
            raise GitHubCredentialUnavailableError.__new__(GitHubCredentialUnavailableError)

    checkout = repository()
    git(checkout, "remote", "add", "notes", "https://github.com/o/n.git")
    git(checkout, "config", "url.https://mirror.invalid/.insteadOf", "https://github.com/")

    def run(remote):
        found, login = module.resolve_notes_identity(project_root=checkout, notes_remote=remote, client=UnavailableCredential())
        return (None if found is None else (found.owner, found.name)), login

    return [("remote name", lambda: run("notes"), (("o", "n"), None)), ("address", lambda: run("git@github.com:x/y.git"), (("x", "y"), None)), ("bare word", lambda: run("nothing"), (None, None))]


def overspend(module):
    from basstler.github.actions_budget import ActionsBudget, WorkflowLimits
    from basstler.github.client import GitHubReader
    from basstler.github.repository import Repository

    class Recorded(GitHubReader):
        calls = 0

        def get(self, path):
            Recorded.calls += 1
            return {"total_count": 3}

        def get_pages(self, path):
            Recorded.calls += 1
            return [{"workflow_runs": [{"id": 1, "path": ".github/workflows/ci.yml@main"}]}, {"workflow_runs": [{"id": 2, "path": ".github/workflows/ci.yml"}]}]

        def get_entries(self, path):
            return []

    repository_ = Repository("o", "n")
    budget = outcome(lambda: ActionsBudget(defaults=WorkflowLimits(runs_per_day=1, jobs_per_day=100)))
    return [("over", lambda: [line.split(":")[0] for line in module.describe_ci_overspend(Recorded(), repository_, budget)], ["ci.yml"]),
            ("no ceilings, no request", lambda: (setattr(Recorded, "calls", 0), module.describe_ci_overspend(Recorded(), repository_, ActionsBudget(defaults=WorkflowLimits(runs_per_day=None, jobs_per_day=None))), Recorded.calls)[1:], ((), 0))]


def feedback(module):
    from basstler.github.client import GitHubReader
    from basstler.github.repository import Repository
    asked = []

    class Recorded(GitHubReader):
        def get(self, path):
            asked.append(path)
            if path.endswith("/pulls/7"):
                return {"number": 7, "title": "T", "head": {"sha": "abc", "ref": "b", "repo": {"full_name": "o/n", "owner": {"login": "o"}}, "user": {"login": "o"}},
                        "html_url": "https://github.com/o/n/pull/7", "merged_at": None, "base": {"sha": "def", "ref": "main", "repo": {"full_name": "o/n"}}, "state": "open", "user": {"login": "o"}}
            if "check-runs" in path:
                return {"total_count": 0, "check_runs": []}
            if "/status" in path:
                return {"statuses": []}
            return []

        def get_pages(self, path):
            return [self.get(path)] if "status" in path or "check-runs" in path else self.get(path)

        def get_entries(self, path):
            asked.append(path)
            return []

    def run():
        snapshot = module.gather_review_feedback(Recorded(), Repository("o", "n"), 7)
        return snapshot.reference.number, snapshot.title, any("abc" in p for p in asked), any("graphql" in p for p in asked)

    return [("snapshot", run, (7, "T", True, False))]


def default_branch(module):
    @dataclass
    class Recorded:
        local: str
        upstream_tracking_reference: str = "up"
        local_reference: str = "refs/heads/main"
        moves: bool = True
        behind: bool = True

        @property
        def git(self):
            sync = self

            class Git:
                def commit_at(self, reference): return "new"
                def commit_or_none(self, reference): return sync.local
                def contains(self, older, newer): return sync.behind
                def run(self, *arguments): return "2"

            return Git()

        def move_local_base(self, local, upstream): return self.moves
        def publish_to_fork(self): return "fork"
        def catch_up_checked_out_branch(self, tip): return {"checked_out_branch_behind": 0}

    full = lambda outcome_, behind: {"outcome": outcome_, "commits_behind": behind, "fork_fast_forward": "fork", "checked_out_branch_behind": 0}
    return [("behind", lambda: module.refresh_default_from_upstream(Recorded("old")), full("fast_forwarded", 2)),
            ("created", lambda: module.refresh_default_from_upstream(Recorded(None)), full("current", 0)),
            ("diverged", lambda: module.refresh_default_from_upstream(Recorded("old", behind=False)), {"outcome": "diverged"}),
            ("refused", lambda: module.refresh_default_from_upstream(Recorded("old", moves=False)), {"outcome": "local_update_refused"})]


# %% run
CASES = {"basstler-50": file_uri, "basstler-w65": pending, "basstler-w9": dependents, "basstler-w24": brief_shares, "basstler-w4": plan_repository,
         "basstler-w55": locate, "basstler-w41": refresh_branch, "basstler-w31": reconcile, "basstler-w49": identity, "basstler-w3": overspend,
         "basstler-w23": feedback, "basstler-w11": default_branch}
logging.disable()
for number, drawn in sorted(key.items()):
    if drawn["goal"] not in CASES:
        continue
    try:
        cases = CASES[drawn["goal"]](load(number))
    except Exception as error:
        print(number, drawn["goal"], "harness or import error", type(error).__name__, str(error)[:200])
        continue
    failed = []
    for label, call, expected in cases:
        got = outcome(call)
        if "item added" in label and isinstance(got, str):
            got = got.replace("\n\n", "\n")  # a blank line before an appended item does not change the plan
        if got != expected:
            failed.append(f"{label}: expected {expected!r} got {got!r}"[:260])
    print(number, drawn["goal"], "passes" if not failed else "FAILS", len(cases), "cases", *failed, sep=" | ")
