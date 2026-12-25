## Change 1

Commit message:

Give Plan and Item a common base, and list an experiment's questions

Plan and Item now share PlannedWork; a Dependency is the role either
plays for the item whose depends_on entry names it, replacing the
DependencyTarget base. Plan.repository_of and ItemDependency.repository
return a Repository. experiment: lists the questions an experiment is
to answer instead of true, and the plan page shows them on its label.

Made with AI assistance

File: `packages/plan/tests/plan/test_validation.py`

```diff
 @pytest.mark.parametrize("key", [ManifestKey.EXPERIMENT, ManifestKey.VERDICT])
 def test_validation_rejects_an_item_mark_that_is_no_boolean(key: ManifestKey):
     with pytest.raises(PlanValidationError) as error:
         PlanValidator(
             minimal_plan(items=[manifest_item("a", **{key.key: "yes"})])
         ).validate()
-    assert error.value.problems == [UnknownManifestValue(key, "yes", "a")]
+    assert error.value.problems == [
+        UnknownManifestValue(ManifestKey.VERDICT, "yes", "a")
+    ]
+
 
 
 def test_validation_rejects_a_plan_experiment_mark_that_is_no_boolean():
     with pytest.raises(PlanValidationError) as error:
         PlanValidator(minimal_plan(**{ManifestKey.EXPERIMENT.key: "yes"})).validate()
     assert error.value.problems == [
```

## Change 2

Commit message:

Answer the review of the Windows local site: a program call, shared fields, an account

The command a service runs and each call of systemctl or schtasks is a
ProgramCall, a program with its arguments, declared in basstler-core for the other
subprocess calls to follow. A service's starting steps are a tuple of them.

The command and the release that the service and the logon task's record both
held are declared once: HasCommand, HasRelease, and ServedCommand, which both
inherit.

The account a logon task runs as is a WindowsAccount of a domain and a user name.

The README says basstler needs no Docker on a Windows computer.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/user_service.py`

```diff
 
         :raises UserServiceInstallError: If there is no :attr:`controller` or it
             refuses.
         """
         missing = UserServiceInstallError(f"{self.controller} is not on PATH")
         if shutil.which(self.controller) is None:
-            raise missing
+            raise UserServiceInstallError(f"{self.controller} is not on PATH")
         self.write_definition()
         for words in self.starting_steps():
             answer = self.ask_controller(*words)
             if answer is None:
                 raise missing
             if answer.returncode != 0:
```

## Change 3

Commit message:

Take DataclassInstanceEnum from krrood-core 26.12 instead of a copy

krrood-core 26.12.0 ships krrood.patterns.dataclass_instance_enumeration, the
module basstler had copied, so core requires that release and drops the copy,
its exceptions and its tests.

Made with AI assistance

File: `packages/core/src/basstler/exceptions.py`

```diff
     def error_message(self) -> str:
         first, second = self.fields
         return f"{self.model}.{first} and {self.model}.{second} both read {self.key!r}"
 
     def suggest_correction(self) -> str:
         return "Give one of the fields the key it should read instead as its alias."
-
-
-# %% enumerations of dataclass instances
-
-
-@dataclass(kw_only=True)
-class MixedInDataclassMissingError(DataclassException, TypeError):
-    """
-    Raised when an enumeration of dataclass instances mixes in no dataclass.
-    """
-
-    enumeration: type
-    """
-    The enumeration that was defined.
-    """
-
-    def error_message(self) -> str:
-        return (
-            f"{self.enumeration.__name__} mixes in no dataclass whose instances its "
-            f"members could be."
-        )
-
-    def suggest_correction(self) -> str:
-        return (
-            f"Mix a dataclass in before the enumeration base, as in "
-            f"class {self.enumeration.__name__}(MyDataclass, DataclassInstanceEnum)."
-        )
-
-
-@dataclass(kw_only=True)
-class MemberValueNotAnInstanceError(DataclassException, TypeError):
-    """
-    Raised when a member of an enumeration of dataclass instances is written as
-    something other than an instance of the dataclass the enumeration mixes in.
-    """
-
-    enumeration: type
-    """
-    The enumeration that was defined.
-    """
-
-    member_value: Any
-    """
-    The value written for the member.
-    """
-
-    dataclass_type: type
-    """
-    The dataclass the enumeration mixes in.
-    """
-
-    def error_message(self) -> str:
-        return (
-            f"A member of {self.enumeration.__name__} is written as "
-            f"{self.member_value!r}, not as an instance of "
-            f"{self.dataclass_type.__name__}."
-        )
-
-    def suggest_correction(self) -> str:
-        return (
-... 3 more lines
 
```

## Change 4

Commit message:

Look for a traced suite's bytecode in an empty directory of its own

PYTHONDONTWRITEBYTECODE only stops writes: bytecode cached beside a source by an
earlier run was still read instead of the source. The unread-file choices now carry
the words the command takes.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
 
 class UnreadFile(Enum):
     """
     What a changed file no suite has in its own areas or declared reads runs.
     """
 
-    RUNS_EVERY_SUITE = "every-suite"
+    RUNS_EVERY_SUITE = "runs-every-suite"
     """
     Every suite, as a read missing from the record cannot be ruled out.
     """
 
     RUNS_NO_SUITE = "no-suite"
     """
```

## Change 5

Commit message:

Leave a service being moved to the session that is moving it

The release is recorded before the restart again and taken back only where the restart is refused, so a session starting meanwhile makes no second move. A move another session finished first leaves no empty row.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/user_service.py`

```diff
             raise UserServiceInstallError(f"{self.controller} is not on PATH")
         replace(self, release=None).write_definition()
         for step in self.starting_steps():
             answer = step.run()
             if answer.returncode != 0:
                 raise UserServiceInstallError((answer.stderr or answer.stdout).strip())
-        self.write_definition()
 
 
 # %% the unit
 
 
 class SystemctlWord(StrEnum):
```

## Change 6

Commit message:

Redact only values as long as a token, the longest first, without their line break

Made with AI assistance

File: `packages/core/src/basstler/credential_redaction.py`

```diff
 
     def redacted(self, text: str) -> str:
         """
         :param text: Any text.
         :return: The text with :attr:`replacement` in place of each credential.
         """
-        for credential in self.known_credentials:
+        for credential in sorted(self.known_credentials, key=len, reverse=True):
             text = text.replace(credential, self.replacement)
         return CREDENTIAL_PATTERN.compiled().sub(self.replacement, text)
 
```

## Change 7

Commit message:

Say on the plan page when a repository can be checked again

A page told its reader to run a command again. A wait or a renewal time with
too many digits stopped the read; it now counts as unknown. New tests cover a
429 on the first read of a repository, and a limit that is not used up.

Made with AI assistance

File: `packages/github/tests/github/test_pull_request_source.py`

```diff
     """
     source = GitHubPullRequestSource(client=RecordedGitHubClient())
     failure = source.read_failure_of(repository=UPSTREAM_REPOSITORY)
     assert failure.error_message() in capsys.readouterr().err
 
 
-def test_a_repository_met_by_the_rate_limit_is_not_checked_rather_than_unreadable():
+@pytest.mark.parametrize("status", [HTTPStatus.FORBIDDEN, HTTPStatus.TOO_MANY_REQUESTS])
+def test_a_repository_met_by_the_rate_limit_is_not_checked_rather_than_unreadable(
+    status: HTTPStatus,
+):
     """
     The limit says nothing about whether the repository can be read.
     """
     details = RequestLine.get(target=f"/{ELSEWHERE_PULL_REQUEST.repository.api_path}")
     server = RecordingApiServer(
         responses={str(details): CannedResponse.rate_limited(headers={})}
```

## Change 8

Commit message:

Count only successful opens, numbers given as arguments, the workspace's settings and the directories holding a suite's areas as no undeclared reads

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
         if directory is None and not posixpath.isabs(path):
             self.unplaced_paths.setdefault(process, []).append(path)
             return
         absolute = self.keep(
             path if directory is None else posixpath.join(directory, path)
         )
-        if call.call_name in ContentCall:
+        if call.call_name in ContentCall and not call.failed:
             self.opened_texts.add(absolute)
         if call.call_name == DirectoryChange.BY_PATH and call.succeeded:
             self.move(process, absolute)
 
     def completed_call(self, line: str) -> TracedCall | None:
         """
```

## Change 9

Commit message:

Say what the access check looked at, and test its wordless last line

The notes a plan save reads may name a site while the configured remote, where
the build start looks, does not. The status moves to the command's own table.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/build_start.py`

```diff
     site = recorded_site()
     if site is None:
         logger.info(
             "the notes a plan save reads name no repository the plan site is built in, "
             "so it starts no build"
         )
-        return StackExitCode.PLAN_SITE_UNRESOLVED
+        return BuildStartExitCode.PLAN_SITE_UNRESOLVED
     missing = SiteAccess(site=site).missing_access(
         client=GitHubRestClient(), in_cloud_session=ClaudeCodeVariable.REMOTE.is_true()
     )
     if missing is not None:
         logger.info(missing)
     return StackExitCode.SUCCESS
```

## Change 10

Commit message:

Send an import moved past code binding its name to the reviewer

An import that moved past an assignment or a definition of the same
name was still called mechanical, as only imports were compared with
each other. The names the file's other code binds now count too, in
the order they are written.

Made with AI assistance

File: `packages/review-triage/src/basstler/review_triage/python_source.py`

```diff
 @dataclass(frozen=True, kw_only=True)
 class ImportBindings:
     """
     Every name a file's import statements bind.
     """
 
-    bindings: tuple[ImportBinding, ...]
+    bindings: tuple[NameBinding, ...]
     """
     The bindings, in the order their import statements occur in the file.
     """
 
     def sources_of(self, *, bound_name: str) -> frozenset[str]:
         """
```

## Change 11

Commit message:

Answer the second review of the stack engine

The stack and restack reports are written out from their own fields by
JSONSerializableDataclass instead of hand-written to_json methods; a role
is written as its own fields and its taker's. A stacked pull request's
taker is read through the role, the restack keys its bookkeeping by branch,
DetachedCheckout.of is DetachedCheckout.detaching, and the pull request
listing's state value is state_parameter_value.

Made with AI assistance

File: `packages/stack/src/basstler/pull_request_stack/restack.py`

```diff
                 return
             index, conflicting = next(
                 (index, pull_request)
                 for index, pull_request in enumerate(chain.pull_requests)
                 if self.remote.git.contains(
                     conflict.commit.object_hash,
-                    self.published[pull_request.role_taker.head.name].object_hash,
+                    self.published[pull_request.head.branch].object_hash,
                 )
             )
             head = conflicting.role_taker.head
             self.outcomes[head.name] = BranchRestack(
                 conflicting,
                 BranchRestackOutcome.CONFLICTS,
```

## Change 12

Commit message:

Follow a pointer only to a network address or a remote of the clone

A pointer names a repository by its network address or by a remote of the clone. A
path belongs in a person's own git config or variable, where it is taken as before.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_saves_to_the_named_notes.py`

```diff
     name_by_a_pointer_not_followed,
 ]
 """
 Every way to name the notes repository.
 """
 
-Naming = Callable[[ProjectWithNotesElsewhere], None]
+Naming = Callable[[ProjectWithNotesElsewhere], str]
 """
 One of :data:`NAMINGS`.
 """
 
 
 # %% a notes repository that cannot be reached
```

## Change 13

Commit message:

Read the title of the item directly

File: `packages/plan/src/basstler/plan/page.py`

```diff
     def heading(self, *, item: PlanItem) -> str:
-        return f"## {getattr(item, 'title')}"
+        return f"## {item.title}"
```

## Change 14

Commit message:

Hold the whole session start to one deadline

The deadline now covers the local steps as well as the checks: a local
step still running at it ends the run, and it and the steps not yet
started are reported not checked, so a hanging step can no longer hold
the hook.

Made with AI assistance

File: `packages/core/src/basstler/playbook/session_start.py`

```diff
     def row(self, checks_deadline_seconds: float) -> SummaryRow:
         """
         :param checks_deadline_seconds: How long the checks were waited for.
         :return: The step's row: its report, or why its subject was not checked.
         """
         if not self.answer.done():
-            return SummaryRow.from_lateness(
-                self.step.summary_label, checks_deadline_seconds
-            )
+            return SummaryRow.from_lateness(self.step.summary_label, deadline_seconds)
         error = self.answer.exception()
         if error is not None:
             return SummaryRow.from_failure(self.step.summary_label, error)
         return SummaryRow(self.step.summary_label, self.answer.result().line)
 
 
```

## Change 15

Commit message:

Give the network timeout only to runners a hook builds, and keep it in the notes worktrees

Release.git, the notes access read, the plan site's serve commands, the reviews
Action's run and a build a save starts build runners with no limit. The
worktrees the notes are written in take the checkout's runner, so the push of
merged items and review comments keeps its limit.

Part of #224.

Made with AI assistance

File: `packages/github/src/basstler/github/release_version.py`

```diff
         """:return: The version a repository with no release yet releases."""
         return ReleaseVersion(0, 1, 0)
 
     @property
     def git(self) -> GitCommandRunner:
         """:return: A runner for git in the checkout."""
-        return GitCommandRunner.with_network_timeout(self.checkout)
+        return GitCommandRunner(working_directory=self.checkout)
 
     @staticmethod
     def released(tags: str) -> list[ReleaseVersion]:
         """
         :param tags: Tag names, one per line.
         :return: The versions those that are release tags release.
```

## Change 16

Commit message:

Name the post marker after GitHub posts

PostMarker becomes GitHubPostMarker, as the review asked.

Made with AI assistance

File: `packages/github/src/basstler/github/post.py`

```diff
 
     @classproperty
     def marker(cls) -> str:
         """
         The hidden line every post of this kind opens with.
         """
-        return f"{PostMarker.OPENING}{cls.kind}{PostMarker.CLOSING}"
+        return f"{GitHubPostMarker.OPENING}{cls.kind}{GitHubPostMarker.CLOSING}"
 
     @classproperty
     def sections(cls) -> dict[str, PostSection]:
         """
         Each section, by the name of the field holding its text, in rendering order.
 
```

## Change 17

Commit message:

Take DataclassInstanceEnum from krrood-core 26.12 instead of a copy

krrood-core 26.12.0 ships krrood.patterns.dataclass_instance_enumeration, the
module basstler had copied, so core requires that release and drops the copy,
its exceptions and its tests.

Made with AI assistance

File: `packages/core/src/basstler/exceptions.py`

```diff
     def error_message(self) -> str:
         first, second = self.fields
         return f"{self.model}.{first} and {self.model}.{second} both read {self.key!r}"
 
     def suggest_correction(self) -> str:
         return "Give one of the fields the key it should read instead as its alias."
-
-
-# %% enumerations of dataclass instances
-
-
-@dataclass(kw_only=True)
-class MixedInDataclassMissingError(DataclassException, TypeError):
-    """
-    Raised when an enumeration of dataclass instances mixes in no dataclass.
-    """
-
-    enumeration: type
-    """
-    The enumeration that was defined.
-    """
-
-    def error_message(self) -> str:
-        return (
-            f"{self.enumeration.__name__} mixes in no dataclass whose instances its "
-            f"members could be."
-        )
-
-    def suggest_correction(self) -> str:
-        return (
-            f"Mix a dataclass in before the enumeration base, as in "
-            f"class {self.enumeration.__name__}(MyDataclass, DataclassInstanceEnum)."
-        )
-
-
-@dataclass(kw_only=True)
-class MemberValueNotAnInstanceError(DataclassException, TypeError):
-    """
-    Raised when a member of an enumeration of dataclass instances is written as
-    something other than an instance of the dataclass the enumeration mixes in.
-    """
-
-    enumeration: type
-    """
-    The enumeration that was defined.
-    """
-
-    member_value: Any
-    """
-    The value written for the member.
-    """
-
-    dataclass_type: type
-    """
-    The dataclass the enumeration mixes in.
-    """
-
-    def error_message(self) -> str:
-        return (
-            f"A member of {self.enumeration.__name__} is written as "
-            f"{self.member_value!r}, not as an instance of "
-            f"{self.dataclass_type.__name__}."
-        )
-
-    def suggest_correction(self) -> str:
-        return (
-... 3 more lines
 
```

## Change 18

Commit message:

Count pytest's search for its configuration as a tool probe

Made with AI assistance

File: `packages/core/src/basstler/suite_reads.py`

```diff
             return False
         return (
             any(
                 part in ProbedName or ProbeMark.REVISION_RANGE in part for part in parts
             )
             or (len(parts) == 1 and path.name in self.argument_words)
-            or path / ProbedName.VIRTUAL_ENVIRONMENT in looked_up
+            or any(path / name in looked_up for name in ProbedName)
         )
 
     @property
     def read_paths(self) -> list[PurePosixPath]:
         """
         Each of :attr:`paths` but the :attr:`tool_probes`, relative to the root, in
```

## Change 19

Commit message:

Test a repository timing out beside others that answer

Made with AI assistance

File: `packages/plan/tests/plan/test_merged_items.py`

```diff
     first_path = notes_root_holding(plan, tmp_path)
     other_repository = Repository.parse("an-owner/another-repository")
     other_manifest = PlanManifest(
         {
             **plan.manifest.content,
             ManifestKey.IDENTIFIER.key: "another-plan",
-            ManifestKey.DEFAULT_REPOSITORY.key: other_repository.full_name,
+            ManifestKey.DEFAULT_REPOSITORY.key: "an-owner/another-repository",
         }
     )
     other_path = first_path.parent.parent / "another-plan" / PlanDocument.MANIFEST
     other_path.parent.mkdir()
     other_manifest.write(other_path)
     other_reference = PullRequestReference(
```

## Change 20

Commit message:

Fill in the git identity where another session completed the package

It stayed "not checked" until the next start when nothing was left to install
by the time the steps looked.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_session_start.py`

```diff
     :param checked_file: What the package needs to tell whose session it is.
     :param stub_bin: Holds the ``uv`` that installs *checked_file*.
     :return: The finished session-start.sh process.
     """
     repository.replace_package_module(
         module=git_identity,
-        stand_in=DatasetLocation.GIT_IDENTITY_AFTER_AN_INSTALL_STUB,
+        stand_in=module_stub,
     )
     repository.record_complete_package()
     repository.clear_local_git_identity()
     stub_bin.install(executable_name=PackageManager.UV)
     return run_with_playbook(
         repository,
```

## Change 21

Commit message:

Take the build state before choosing a page's build, and hide an older failure

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/local_server.py`

```diff
     def send_page(self, status: HTTPStatus, page: str) -> None:
         """
         :param status: The answer's status.
         :param page: The built page, which the build's status is added to.
         """
         site = self.server.site
-        state = site.state
         build_status = TemplatePage.render_named_template(
             SiteTemplate.LOCAL_BUILD_STATUS.name,
             built_at=(
                 site.built_at.astimezone().strftime("%Y-%m-%d %H:%M:%S")
                 if site.built_at is not None
                 else None
```

## Change 22

Commit message:

Report a suite as lost when a shard's pytest did not run all its tests

A run that stopped at a collection error, an internal error or a kill recorded
only part of what its tests read. Each record now says whether its pytest ran
every test, and the join treats a record that did not as missing.

Made with AI assistance

File: `packages/core/src/basstler/affected_tests.py`

```diff
     def joined_record(self, suite_directory: PurePosixPath) -> SuiteRecord | None:
         """
         :param suite_directory: A suite's directory, relative to the workspace's root.
         :return: What every shard of the suite read together; none when a shard wrote
             no record of it, so its reads are lost.
         """
-        records = [record for record in self.records if record.suite == suite_directory]
+        records = [
+            record
+            for record in self.records
+            if record.suite == suite_directory and record.ran_every_test
+        ]
         if len(records) != self.shard_count:
             return None
         return reduce(SuiteRecord.merged_with, records)
 
 
 # %% the command
```

## Change 23

Commit message:

Keep the item requests and card actions frozen

This reverts 4e6daf81. Unfreezing six value classes so the plan's Item could inherit the difficulty treated the symptom: Item is mutable because it holds the live state the site fills in. The difficulty stays declared on Item and in HasDifficulty until a separate pull request splits that state out of Item and freezes it.

Made with AI assistance

File: `packages/hub/src/basstler/plan_site/cards.py`

```diff
     RECONSIDER = "Reconsider"
     """
     The item is set aside.
     """
 
 
-@dataclass
+@dataclass(frozen=True)
 class ResolveAction(PlanItemAction):
     """Routes a blocked, in-progress, or deferred item to
     ``plan-item-resolve`` - :attr:`PlanItemAction.label` is worded to match
     which of those three it actually is."""
 
     @classproperty
```

## Change 24

Commit message:

Fetch the notes with a git older than 2.31 too

A remote counts as the serving one only while its own ref equals the notes' ref,
so a fetch cut off between the two needs no atomic update to be told apart.

Made with AI assistance

File: `packages/notes/tests/personal_notes/test_branch.py`

```diff
 
     assert notes_branch(notes_repository).serving_remote() == str(
         notes_repository.notes_remote_path
     )
 
 
-def test_a_fetch_that_cannot_keep_the_serving_remote_leaves_the_notes_as_they_were(
-    notes_repository,
+@pytest.mark.parametrize("cut_off_remote_is_configured", [True, False])
+@pytest.mark.parametrize("notes_moved", [True, False])
+def test_a_fetch_cut_off_between_its_two_references_names_no_wrong_remote_as_known(
+    notes_repository, cut_off_remote_is_configured: bool, notes_moved: bool
 ):
     """
     The notes and the remote they came from are kept together or not at all.
     """
     branch = notes_branch(notes_repository)
     branch.fetch()
```

## Change 25

Commit message:

Drop balancing the shards by recorded durations

It gave no measured speed-up: the runners' speed differs more than the split
did. Its two records would need refreshing by hand.

Made with AI assistance

File: `packages/basstler/tests/test_tests_workflow.py`

```diff
     """
     The release waits for a run of everything, so no filter narrows a push.
     """
     push = TESTS.trigger(TriggerEvent.PUSH)
 
     assert (push.branches, push.paths) == (frozenset({"main"}), frozenset())
-
-
-# %% shares balanced by the seconds each test took
-
-
-@pytest.mark.parametrize(
-    "fragment", balancing_fragments(RepositoryLocation.LINUX_TEST_DURATIONS)
-)
-def test_a_shard_balances_by_this_runners_durations_and_records_its_own(fragment):
-    """
-    Each test goes to the shard that so far takes the least time, by what it took on
-    runners of this operating system.
-    """
-    assert fragment in shard_script()
-
-
-def test_a_shard_keeps_the_durations_it_recorded_whether_its_tests_passed_or_not():
-    upload = durations_upload(LINUX_TESTS.jobs[JobKey.SHARD])
-
-    assert (upload.condition, upload.inputs["path"]) == (ALWAYS, DURATIONS_RECORD)
 
```

## Change 26

Commit message:

Test that quick tests are split by count and left out of the joined record

Made with AI assistance

File: `test_support/basstler_testing/test_recorded_durations.py`

```diff
 
     assert earlier.merged_with(later) == RecordedDurations(
         {"suite.py::test_kept": 1.0, "suite.py::test_rerun": 3.0}
     )
 
 
-def test_the_command_joins_the_records_of_the_shards_into_one(tmp_path: Path):
+@pytest.mark.parametrize("seconds", [{}, {"suite.py::test_case": 0.0}], ids=str)
+def test_a_test_with_no_record_or_a_quicker_one_weighs_as_a_quick_test(seconds):
+    assert (
+        RecordedDurations(seconds).seconds_of("suite.py::test_case")
+        == QUICK_TEST_SECONDS
+    )
+
+
+def test_the_slow_tests_of_a_record_leave_the_quick_ones_out():
+    record = RecordedDurations(
+        {
+            "suite.py::test_slow": QUICK_TEST_SECONDS,
+            "suite.py::test_quick": QUICK_TEST_SECONDS / 2,
+        }
+    )
+
+    assert record.slow_tests() == RecordedDurations(
+        {"suite.py::test_slow": QUICK_TEST_SECONDS}
+    )
+
+
+def test_the_command_joins_the_slow_tests_of_the_shards_into_one_record(tmp_path: Path):
     shards = [
         RecordedDurations({"suite.py::test_first": 1.0}),
         RecordedDurations({"suite.py::test_second": 2.0}),
     ]
     inputs = [tmp_path / f"shard-{index}.json" for index in range(len(shards))]
     for shard, path in zip(shards, inputs, strict=True):
```

## Change 27

Commit message:

Name the constructor for what it reads

File: `packages/git/src/basstler/git/branch_state.py`

```diff
     @classmethod
-    def of(cls, *, branch: Branch) -> BranchState:
+    def from_branch(cls, *, branch: Branch) -> BranchState:
         """
         :param branch: The branch to read.
         """
         return cls(head=branch.head, base=branch.base)
```

## Change 28

Commit message:

Follow a pointer only to a network address or a remote of the clone

A pointer names a repository by its network address or by a remote of the clone. A
path belongs in a person's own git config or variable, where it is taken as before.

Made with AI assistance

File: `packages/basstler/tests/hooks/test_saves_to_the_named_notes.py`

```diff
 
     result = project.run(script_name=PluginLocation.SESSION_START_SCRIPT.name)
 
     assert summary_value(result.stdout, SummaryLine.PERSONAL_NOTES) == summary_message(
         SummaryMessage.NOTES_NOT_REACHED
     )
-    assert str(project.repository.notes_remote_path) in result.stdout
+    assert notes_address in result.stdout
     assert (
         summary_message(
             SummaryMessage.NOTES_REPOSITORY_SECOND_POINTER,
             str(project.repository.notes_remote_path),
         )
         not in result.stdout
```

## Change 29

Commit message:

Test that a report folds its paths and a traced run skips tracing

A suite reading thousands of paths would bury every report after it, so
each report folds its table. The test that starts strace cannot run
when its own run is traced, as the recording workflow traces it.

Made with AI assistance

File: `packages/core/tests/test_suite_reads.py`

```diff
     )
 
     report = reads.report(
         PurePosixPath("packages/hub/tests"), (PurePosixPath("packages/hub"),)
     )
 
-    assert report.splitlines()[2:7] == [
-        "4 repository paths, 3 of them outside the suite's own areas:",
-        "",
-        "| Directory or file | Paths read |",
-        "|---|---|",
-        "| `AGENTS.md` | 1 |",
-    ]
-    assert report.splitlines()[7] == "| `plugin/skills/a` | 2 |"
+    assert (
+        report.splitlines()[2],
+        [line for line in report.splitlines() if line.startswith("| `")],
+    ) == (
+        "4 repository paths, 3 of them outside the suite's own areas.",
+        ["| `AGENTS.md` | 1 |", "| `plugin/skills/a` | 2 |"],
+    )
+
+
+def test_the_reads_outside_are_folded_so_the_summary_stays_short(repository: Path):
+    """
+    A suite reading thousands of paths would bury the reports after it.
+    """
+    root = PurePosixPath(repository.as_posix())
+    reads = SuiteReads(root, root)
+    reads.paths |= under(root, "AGENTS.md")
+
+    report = reads.report(PurePosixPath("packages/hub/tests"), ())
+
+    assert (
+        report.splitlines()[4].startswith("<details>"),
+        report.split()[-1],
+    ) == (True, "</details>")
 
 
 # %% a traced run
 
 
 @pytest.mark.skipif(shutil.which("strace") is None, reason="strace is not installed")
```

## Change 30

Commit message:

Tell the local site's viewer when the sessions' plugin is behind the site

Each session start records the release and source of the plugin it runs
(marketplace, account copy, cloud, checkout or another directory) in
basstler's home, as SessionPluginRecord. When the site runs a newer release
than that plugin, its page names both and the step that updates that kind of
plugin, and the Update button asks before moving the site past it. basstler's
home directory is now resolved once, by BasstlerHome in the notes package.

Made with AI assistance

File: `packages/hub/tests/plan_site/test_release_update.py`

```diff
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ):
     """
     Where no ``uv`` is on ``PATH`` or in basstler's home, nothing can install a release.
     """
     monkeypatch.setenv("PATH", str(tmp_path / "empty"))
-    environment = {SiteBasstlerVariable.HOME: str(tmp_path / "home")}
+    environment = {SetupBasstlerVariable.HOME: str(tmp_path / "home")}
 
     installer = ReleaseInstaller.for_running_service(
         running_service(tmp_path), MOVE_ARGUMENTS, environment
     )
 
     assert installer is None
```