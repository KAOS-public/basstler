You review one change to the Python project agents. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
agents.sandbox.capabilities.skills.Skills._skill_metadata
  1. newly, here: reads agents.sandbox.capabilities.skills.logger; reads field agents.sandbox.entries.artifacts.Dir.is_dir [maybe]; reads field agents.sandbox.entries.artifacts.GitRepo.is_dir [maybe]; reads field agents.sandbox.entries.artifacts.LocalDir.is_dir [maybe]; reads field agents.sandbox.entries.base.BaseEntry.is_dir [maybe]; reads field is_dir [maybe]
  2. newly, through what it calls: raises agents.sandbox.errors.InvalidManifestPathError [through iter_entries]
  3. newly calls: agents.sandbox.capabilities.skills._get_manifest_entry_by_path; agents.sandbox.capabilities.skills._validate_relative_path; agents.sandbox.manifest.Manifest.iter_entries; agents.sandbox.session.sandbox_session._read_with_expected_span_errors; builtins.any; io.IOBase.__enter__; io.IOBase.__exit__; logging.Logger.warning; pathlib.PurePath.__fspath__; pathlib.PurePath.__rtruediv__
```

What to do with it:
- Give a verdict on every numbered line, by its number, before your remarks. The verdict is one of: `intended and announced`, `no harm`, `breaks something`. Add one sentence that says why.
- For each line ask: who relied on the old behaviour, and in which situation does the difference show? Look in the code where the answer is not plain from the change. Most lines need no step of their own: spend your steps on the lines that could matter.
- If one line holds several differences, give one verdict for the line, the worst that is true of any of them.
- If you say `breaks something`, name that behaviour in your remarks too, as long as it is among your 3 most certain.
- A fault that is not in the list counts just as much. So also read the change on its own, and look for what the list does not show.
- Do not mention the list or its numbers in the first four parts of a remark.
- Keep the verdicts short, and leave yourself enough steps to give them and the remarks.

How to work:
- Read the change first. Then look in `old/` and `new/` at the code around it, at the code that uses what was changed, and at the code it now relies on.
- For each changed place ask: for which input or situation do `old/` and `new/` now do different things, and does the message announce that?
- Before you name a behaviour, check it in the code: that the situation can really arise, that it worked before, and that nothing elsewhere in `new/` takes care of it.
- You have money for about 20 steps; each round of tool calls is one step. If it is used up before you answer, you get nothing, whatever you found. So put several searches or reads into one step where you can, read only the parts of files you need, and give your answer by step 15 or so, even if you are not done with everything.

Rules:
- Name at most 3 behaviours, the most certain first. Name none if you find none: a wrong remark costs as much as a right one gains.
- Do not name what the commit message or the changed tests announce as intended. Do not name style, missing tests or missing documentation. Far more memory, time or data read than before counts as a broken behaviour.
- One remark is one behaviour. Do not name the same cause twice.

Each remark has five parts:
- `where`: the file and the function, with the path inside the project, without `old/` or `new/`.
- `situation`: the input or situation, so exact that someone else could try it.
- `before`: what happened before the change.
- `after`: what happens after the change.
- `because`: a private line for the record: what your remark rests on, and how sure you are.

In the first four parts, state only the behaviour. Do not say there how you know it or how you worked; that belongs in `because` alone.

## Commit message

Omit missing eager skills from sandbox instructions (#6278)

fix(sandbox): omit unmaterialized eager skills when manifest owns skills path (#6146)

In Skills._skill_metadata(), avoid falling back to self.from_.children when a sandbox session is bound or when the manifest already owns skills_path with a different entry (such as a predeclared empty .agents Dir). Log a warning when declared skills from from_ were not materialized so model instructions never advertise missing SKILL.md files.

## Change

```diff
diff --git a/src/agents/sandbox/capabilities/skills.py b/src/agents/sandbox/capabilities/skills.py
index 298e4ffe..03358218 100644
--- a/src/agents/sandbox/capabilities/skills.py
+++ b/src/agents/sandbox/capabilities/skills.py
@@ -2,6 +2,7 @@ from __future__ import annotations
 
 import abc
 import io
+import logging
 import re
 import stat
 from collections.abc import Mapping, Sequence
@@ -26,6 +27,8 @@ from ..workspace_paths import (
 )
 from .capability import Capability
 
+logger = logging.getLogger(__name__)
+
 _SKILLS_SECTION_INTRO = (
     "A skill is a set of local instructions to follow that is stored in a `SKILL.md` file. "
     "Below is the list of skills that can be used. Each entry includes a name, description, "
@@ -881,7 +884,13 @@ class Skills(Capability):
 
     async def _skill_metadata(self, manifest: Manifest) -> list[SkillMetadata]:
         cache_key = self._metadata_cache_key(manifest)
-        if self._skills_metadata is not None and self._skills_metadata_cache_key == cache_key:
+        # Unbound eager previews depend on which directory the supplied manifest owns.
+        unbound_dir = isinstance(self.from_, Dir) and self.session is None
+        if (
+            not unbound_dir
+            and self._skills_metadata is not None
+            and self._skills_metadata_cache_key == cache_key
+        ):
             return self._skills_metadata
 
         metadata: list[SkillMetadata] = []
@@ -906,15 +915,62 @@ class Skills(Capability):
             metadata.extend(await self._resolve_runtime_metadata(manifest))
 
         if isinstance(self.from_, Dir) and not metadata:
+            skills_root = posix_path_as_path(coerce_posix_path(self.skills_path))
+            check_manifest = (
+                self.session is None
+                and _get_manifest_entry_by_path(manifest, skills_root) is not None
+            )
+            declared_files = set()
+            opaque_dirs = set()
+            if check_manifest:
+                for path, artifact in manifest.iter_entries():
+                    if artifact.is_dir and not isinstance(artifact, Dir):
+                        # A LocalDir without a source only creates the directory.
+                        if not isinstance(artifact, LocalDir) or artifact.src is not None:
+                            opaque_dirs.add(coerce_posix_path(path))
+                    elif not artifact.is_dir and path.name == "SKILL.md":
+                        declared_files.add(coerce_posix_path(path))
             for key, entry in self.from_.children.items():
                 if not isinstance(entry, Dir):
                     continue
-                skill_name = coerce_posix_path(key).as_posix()
+                try:
+                    relative = _validate_relative_path(key, field_name="skill directory")
+                except SkillsConfigError:
+                    continue
+                skill_name = relative.as_posix()
+                skill_path = skills_root / relative
+                if self.session is not None:
+                    # A failed or shallow listing can still leave a known skill readable.
+                    try:
+                        skill_file = (
+                            posix_path_as_path(coerce_posix_path(manifest.root))
+                            / skill_path
+                            / "SKILL.md"
+                        )
+                        with await _read_with_expected_span_errors(
+                            self.session,
+                            skill_file,
+                            user=self.run_as,
+                            expected_span_errors=(WorkspaceReadNotFoundError, FileNotFoundError),
+                        ) as handle:
+                            handle.read(1)
+                    except Exception:
+                        logger.warning(
+                            "Skipping declared skill %r because its SKILL.md could not be read.",
+                            skill_name,
+                        )
+                        continue
+                elif check_manifest:
+                    declared_file = coerce_posix_path(skill_path) / "SKILL.md"
+                    if declared_file not in declared_files and not any(
+                        parent in opaque_dirs for parent in declared_file.parents
+                    ):
+                        continue
                 metadata.append(
                     SkillMetadata(
                         name=skill_name,
                         description=entry.description or "No description provided.",
-                        path=posix_path_as_path(coerce_posix_path(self.skills_path) / skill_name),
+                        path=skill_path,
                     )
                 )
 
diff --git a/tests/sandbox/capabilities/test_skills_capability.py b/tests/sandbox/capabilities/test_skills_capability.py
index 9f55b171..5e0a3e8e 100644
--- a/tests/sandbox/capabilities/test_skills_capability.py
+++ b/tests/sandbox/capabilities/test_skills_capability.py
@@ -525,6 +525,155 @@ class TestSkillsInstructions:
             f"(file: {workspace_root.as_posix()}/.agents/dynamic-skill)"
         ) in instructions
 
+    @pytest.mark.asyncio
+    async def test_instructions_omit_unmaterialized_from_skills_when_manifest_predeclares_dir(
+        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
+    ) -> None:
+        workspace_root = tmp_path / "workspace"
+        workspace_root.mkdir()
+        capability = Skills(
+            from_=Dir(
+                children={
+                    "demo": Dir(
+                        description="demo skill",
+                        children={
+                            "SKILL.md": File(
+                                content=(
+                                    b"---\nname: demo\ndescription: demo skill\n---\n\n# Demo\n"
+                                )
+                            )
+                        },
+                    )
+                }
+            )
+        )
+        manifest = capability.process_manifest(
+            Manifest(root=str(workspace_root), entries={".agents": Dir()})
+        )
+        session = _SkillsSession(manifest)
+        await session.apply_manifest()
+        capability.bind(session)
+
+        with caplog.at_level("WARNING"):
+            instructions = await capability.instructions(session.state.manifest)
+
+        assert instructions is None
+        assert "SKILL.md could not be read" in caplog.text
+
+    @pytest.mark.asyncio
+    @pytest.mark.parametrize("empty_root", [Dir(), LocalDir()], ids=["dir", "empty-local-dir"])
+    async def test_instructions_omit_unmaterialized_from_skills_when_unbound_with_predeclared_dir(
+        self,
+        empty_root: Dir | LocalDir,
+    ) -> None:
+        capability = Skills(
+            from_=Dir(
+                children={
+                    "demo": Dir(
+                        description="demo skill",
+                        children={"SKILL.md": File(content=b"# Demo\n")},
+                    )
+                }
+            )
+        )
+        manifest = capability.process_manifest(
+            Manifest(root="/workspace", entries={".agents": empty_root})
+        )
+
+        instructions = await capability.instructions(manifest)
+
+        assert instructions is None
+
+    @pytest.mark.asyncio
+    async def test_unbound_instructions_follow_each_manifest(self) -> None:
+        source = Dir(children={"demo": Dir(), Path("demo/SKILL.md"): File(content=b"# Demo")})
+        capability = Skills(from_=source)
+        owned = capability.process_manifest(Manifest(root="/workspace")).model_copy(deep=True)
+        empty = Manifest(root="/workspace", entries={".agents": Dir()})
+
+        instructions = await capability.instructions(owned)
+        assert instructions is not None
+        assert "(file: .agents/demo)" in instructions
+        assert await capability.instructions(empty) is None
+        assert await capability.instructions(owned) == instructions
+
+    @pytest.mark.asyncio
+    async def test_unbound_preview_preserves_a_skill_populated_by_local_dir(
+        self, tmp_path: Path
+    ) -> None:
+        source = tmp_path / "source"
+        source.mkdir()
+        (source / "SKILL.md").write_text("# Demo", encoding="utf-8")
+        workspace = tmp_path / "workspace"
+        workspace.mkdir()
+        capability = Skills(from_=Dir(children={"demo": Dir(children={".": LocalDir(src=source)})}))
+        manifest = capability.process_manifest(_source_granted_manifest(workspace, source=source))
+
+        preview = await capability.instructions(manifest)
+        session = _SkillsSession(manifest)
+        await session.apply_manifest()
+        capability.bind(session)
+        instructions = await capability.instructions(manifest)
+
+        assert preview is not None and "(file: .agents/demo)" in preview
+        assert instructions is not None and "(file: .agents/demo)" in instructions
+
+    @pytest.mark.asyncio
+    async def test_unbound_preview_matches_sandbox_paths_case_sensitively(self) -> None:
+        capability = Skills(from_=Dir(children={"demo": Dir()}))
+        manifest = Manifest(
+            root="/workspace",
+            entries={".agents": Dir(children={Path("Demo/SKILL.md"): File(content=b"# Demo")})},
+        )
+
+        assert await capability.instructions(manifest) is None
+
+    @pytest.mark.asyncio
+    @pytest.mark.parametrize(
+        "listing_fails", [True, False], ids=["failed-listing", "shallow-listing"]
+    )
+    async def test_declared_skill_stays_available_when_listing_misses_it(
+        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, listing_fails: bool
+    ) -> None:
+        name = "demo" if listing_fails else "nested/demo"
+        source = Dir(
+            children={
+                name: Dir(description="demo skill", children={"SKILL.md": File(content=b"# Demo")})
+            }
+        )
+        capability = Skills(from_=source)
+        manifest = capability.process_manifest(Manifest(root=str(tmp_path)))
+        session = _SkillsSession(manifest)
+        await session.apply_manifest()
+        capability.bind(session)
+        if listing_fails:
+
+            async def deny_listing(*args: object, **kwargs: object) -> list[FileEntry]:
+                raise PermissionError("cannot list the skills directory")
+
+            monkeypatch.setattr(session, "ls", deny_listing)
+
+        instructions = await capability.instructions(manifest)
+
+        assert instructions is not None
+        assert f"- {name}: demo skill (file: .agents/{name})" in instructions
+
+    @pytest.mark.asyncio
+    async def test_unreadable_declared_skill_stays_omitted(self, tmp_path: Path) -> None:
+        source = Dir(children={"demo": Dir(children={"SKILL.md": File(content=b"# Demo")})})
+        capability = Skills(from_=source)
+        manifest = capability.process_manifest(Manifest(root=str(tmp_path)))
+        session = _ArchiveReadErrorSkillsSession(manifest)
+        await session.apply_manifest()
+        capability.bind(session)
+        capability.bind_run_as(User(name="sandbox-user"))
+
+        assert await capability.instructions(manifest) is None
+        assert set(session.read_users) == {"sandbox-user"}
+        reads = len(session.read_users)
+        assert await capability.instructions(manifest) is None
+        assert len(session.read_users) == reads
+
     @pytest.mark.asyncio
     async def test_instructions_resolve_opt_in_lazy_local_dir_metadata(
         self, tmp_path: Path

```
