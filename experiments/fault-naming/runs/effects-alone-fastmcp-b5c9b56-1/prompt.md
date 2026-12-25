You review one change to the Python project fastmcp. The folder you are in holds the whole project twice: in `old/` as it was before the change, in `new/` as it is after it. The commit message and the change itself are below. The change has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

You also get a list of effects: what the functions this change writes in newly do, or no longer do, compared with before.

How to read it:
- A line without a number names a function. The numbered lines under it are its differences. A function with no numbered line under it has no difference that was found.
- `newly` means only after the change, `no longer` means only before it. `here` means in the function's own code. `[maybe]` means that it is not certain.
- The list was worked out from the code without running it. It can be incomplete, and a line can be wrong. It shows only functions the change writes in, not the code that uses them. It does not say whether a difference is good or bad.

The list:

```
fastmcp.server.providers.skills.directory_provider.SkillsDirectoryProvider._discover_skills
  1. newly calls: logging.Logger.warning; mcp.shared.path_security.safe_join
  2. no longer calls: pathlib.Path.is_dir; pathlib.PurePath.__truediv__
  3. no longer: raises builtins.UnicodeDecodeError or a subclass
fastmcp.server.providers.skills.skill_provider.SkillResource.read
  4. newly calls: mcp.shared.path_security.safe_join
  5. no longer calls: pathlib.Path.read_text; pathlib.PurePath.__truediv__
  6. no longer: raises builtins.LookupError or a subclass; raises builtins.OSError or a subclass; raises builtins.UnicodeDecodeError or a subclass; reads files
fastmcp.server.providers.skills.skill_provider.SkillProvider._load_skill
  7. newly calls: mcp.shared.path_security.safe_join
  8. no longer calls: pathlib.Path.read_text; pathlib.PurePath.__truediv__
  9. no longer: raises builtins.UnicodeDecodeError or a subclass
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

fix!: Resolve skill files within their configured directories (#5459)

## Change

```diff
diff --git a/docs/servers/providers/skills.mdx b/docs/servers/providers/skills.mdx
index 58792fb6..7c2e2d47 100644
--- a/docs/servers/providers/skills.mdx
+++ b/docs/servers/providers/skills.mdx
@@ -111,7 +111,7 @@ skill://pdf-processing/examples/sample.pdf
 ```
 
 <Note>
-Supporting-file access is confined to the skill directory. Requested paths are validated before any filesystem access: attempts to traverse out with `..`, inject an absolute path, or smuggle a null byte are rejected with a clear error, and symlinks that resolve outside the skill directory are refused.
+Skill files, including the main file, must resolve within the skill directory. Links to files within that directory are supported. Directory providers discover skill folders that resolve within each configured root; select a folder directly with `SkillProvider` to use a skill stored elsewhere.
 </Note>
 
 ## Provider Architecture
diff --git a/fastmcp_slim/fastmcp/server/providers/skills/directory_provider.py b/fastmcp_slim/fastmcp/server/providers/skills/directory_provider.py
index c390b42f..4c80e1dd 100644
--- a/fastmcp_slim/fastmcp/server/providers/skills/directory_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/skills/directory_provider.py
@@ -6,6 +6,8 @@ from collections.abc import Sequence
 from pathlib import Path
 from typing import Literal
 
+from mcp.shared.path_security import PathEscapeError, safe_join
+
 from fastmcp.resources.base import Resource
 from fastmcp.resources.template import ResourceTemplate
 from fastmcp.server.providers.aggregate import AggregateProvider
@@ -86,6 +88,14 @@ class SkillsDirectoryProvider(AggregateProvider):
                 continue
 
             for skill_dir in root.iterdir():
+                try:
+                    skill_dir = safe_join(root, skill_dir.name)
+                except (PathEscapeError, OSError, RuntimeError):
+                    logger.warning(
+                        f"Skipping skill directory that cannot be used: {skill_dir.name}"
+                    )
+                    continue
+
                 if not skill_dir.is_dir():
                     continue
 
@@ -110,7 +120,7 @@ class SkillsDirectoryProvider(AggregateProvider):
                     )
                     self.providers.append(provider)
                     seen_skill_names.add(skill_name)
-                except (FileNotFoundError, PermissionError, OSError):
+                except (FileNotFoundError, PermissionError, OSError, PathEscapeError):
                     logger.exception(f"Failed to load skill: {skill_dir.name}")
 
         self._discovered = True
diff --git a/fastmcp_slim/fastmcp/server/providers/skills/skill_provider.py b/fastmcp_slim/fastmcp/server/providers/skills/skill_provider.py
index 41a8c766..f27f6daf 100644
--- a/fastmcp_slim/fastmcp/server/providers/skills/skill_provider.py
+++ b/fastmcp_slim/fastmcp/server/providers/skills/skill_provider.py
@@ -54,7 +54,7 @@ class SkillResource(Resource):
         if self.is_manifest:
             return self._generate_manifest()
         else:
-            main_file_path = self.skill_info.path / self.skill_info.main_file
+            main_file_path = safe_join(self.skill_info.path, self.skill_info.main_file)
             return main_file_path.read_text(encoding="utf-8")
 
     def _generate_manifest(self) -> str:
@@ -225,11 +225,11 @@ class SkillProvider(Provider):
 
     def _load_skill(self) -> None:
         """Load and parse the skill directory."""
-        main_file = self._skill_path / self._main_file_name
-
         if not self._skill_path.exists():
             raise FileNotFoundError(f"Skill directory not found: {self._skill_path}")
 
+        main_file = safe_join(self._skill_path, self._main_file_name)
+
         if not main_file.exists():
             raise FileNotFoundError(
                 f"Main skill file not found: {main_file}. "
diff --git a/tests/server/providers/test_skill_main_files.py b/tests/server/providers/test_skill_main_files.py
new file mode 100644
index 00000000..30a05e08
--- /dev/null
+++ b/tests/server/providers/test_skill_main_files.py
@@ -0,0 +1,154 @@
+"""Main files and directory entries in skill providers."""
+
+from pathlib import Path
+
+import pytest
+from mcp.shared.path_security import PathEscapeError, safe_join
+from mcp_types import TextResourceContents
+
+from fastmcp import Client, FastMCP
+from fastmcp.server.providers.skills import SkillProvider, SkillsDirectoryProvider
+
+
+def make_skill(path: Path, content: str = "# Instructions") -> Path:
+    path.mkdir()
+    (path / "SKILL.md").write_text(content, encoding="utf-8")
+    return path
+
+
+def test_main_file_must_resolve_inside_skill_directory(tmp_path: Path) -> None:
+    skill = make_skill(tmp_path / "skill")
+    outside = tmp_path / "instructions.md"
+    outside.write_text("# Other instructions", encoding="utf-8")
+    (skill / "SKILL.md").unlink()
+    (skill / "SKILL.md").symlink_to(outside)
+
+    with pytest.raises(PathEscapeError):
+        SkillProvider(skill)
+
+
+async def test_main_file_is_checked_again_when_read(tmp_path: Path) -> None:
+    skill = make_skill(tmp_path / "skill")
+    provider = SkillProvider(skill)
+    resource = await provider.get_resource("skill://skill/SKILL.md")
+    assert resource is not None
+    outside = tmp_path / "instructions.md"
+    outside.write_text("# Other instructions", encoding="utf-8")
+    (skill / "SKILL.md").unlink()
+    (skill / "SKILL.md").symlink_to(outside)
+
+    with pytest.raises(PathEscapeError):
+        await resource.read()
+
+
+@pytest.mark.parametrize("entry_link", [False, True])
+async def test_directory_keeps_other_skills_when_an_entry_is_outside(
+    tmp_path: Path, entry_link: bool
+) -> None:
+    root = tmp_path / "skills"
+    root.mkdir()
+    make_skill(root / "ordinary")
+    outside = make_skill(tmp_path / "other")
+    if entry_link:
+        (root / "linked").symlink_to(outside, target_is_directory=True)
+    else:
+        linked = make_skill(root / "linked")
+        (linked / "SKILL.md").unlink()
+        (linked / "SKILL.md").symlink_to(outside / "SKILL.md")
+
+    provider = SkillsDirectoryProvider(root)
+    resources = await provider.list_resources()
+
+    assert {resource.name for resource in resources} == {
+        "ordinary/SKILL.md",
+        "ordinary/_manifest",
+    }
+
+
+@pytest.mark.parametrize("main_file_name", ["SKILL.md", "docs/MAIN.md"])
+async def test_main_file_links_within_skill_directory_remain_readable(
+    tmp_path: Path, main_file_name: str
+) -> None:
+    skill = tmp_path / "skill"
+    skill.mkdir()
+    content = "# Instructions\n\nRésumé"
+    target = skill / "instructions.md"
+    target.write_text(content, encoding="utf-8")
+    main_file = skill / main_file_name
+    main_file.parent.mkdir(exist_ok=True)
+    main_file.symlink_to(target)
+    server = FastMCP()
+    server.add_provider(SkillProvider(skill, main_file_name=main_file_name))
+
+    async with Client(server) as client:
+        result = await client.read_resource(f"skill://skill/{main_file_name}")
+
+    assert isinstance(result[0], TextResourceContents)
+    assert result[0].text == content
+
+
+async def test_explicit_skill_root_can_be_a_directory_link(tmp_path: Path) -> None:
+    actual = make_skill(tmp_path / "actual")
+    link = tmp_path / "selected"
+    link.symlink_to(actual, target_is_directory=True)
+    resources = await SkillProvider(link).list_resources()
+
+    assert {resource.name for resource in resources} == {
+        "actual/SKILL.md",
+        "actual/_manifest",
+    }
+
+
+async def test_directory_links_within_root_remain_discoverable(tmp_path: Path) -> None:
+    root = tmp_path / "skills"
+    root.mkdir()
+    actual = make_skill(root / "actual")
+    (root / "linked").symlink_to(actual, target_is_directory=True)
+    resources = await SkillsDirectoryProvider(root).list_resources()
+
+    assert {resource.name for resource in resources} == {
+        "actual/SKILL.md",
+        "actual/_manifest",
+    }
+
+
+async def test_directory_keeps_the_selected_target_when_a_link_changes(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    root = tmp_path / "skills"
+    root.mkdir()
+    selected = make_skill(root / "selected", "# Selected instructions")
+    other = make_skill(tmp_path / "other", "# Other instructions")
+    link = root / "linked"
+    link.symlink_to(selected, target_is_directory=True)
+
+    def select_path(base: Path, name: str) -> Path:
+        resolved = safe_join(base, name)
+        if name == "linked":
+            link.unlink()
+            link.symlink_to(other, target_is_directory=True)
+        return resolved
+
+    monkeypatch.setattr(
+        "fastmcp.server.providers.skills.directory_provider.safe_join", select_path
+    )
+    resources = await SkillsDirectoryProvider(root).list_resources()
+    assert {resource.name for resource in resources} == {
+        "selected/SKILL.md",
+        "selected/_manifest",
+    }
+
+
+async def test_directory_keeps_valid_skills_when_a_link_cannot_resolve(
+    tmp_path: Path,
+) -> None:
+    root = tmp_path / "skills"
+    root.mkdir()
+    make_skill(root / "ordinary")
+    unresolved = root / "unresolved"
+    unresolved.symlink_to(unresolved, target_is_directory=True)
+    resources = await SkillsDirectoryProvider(root).list_resources()
+    assert {resource.name for resource in resources} == {
+        "ordinary/SKILL.md",
+        "ordinary/_manifest",
+    }

```
