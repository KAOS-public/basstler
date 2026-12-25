# What running the code showed about the 15 sentences

Three fresh readers, language models too, made each situation happen with the real code, on temporary local
repositories. Stored before the reviewer marked anything. Their scripts are not stored.

True: 5. Partly true: 7. Not true: 3.

## #477

- `OrchestrationModeStore.write_mode`
  - Sentence: It reads and validates the whole existing file before writing, so when the file names an unknown mode for any repository, `set-mode` fails too and cannot repair the setting, not even to production.
  - True. set-mode stopped with an error, so such a file has to be repaired by hand. The check also found something bigger here: if two sessions change different repositories at nearly the same moment, one can silently undo the other, and even turn autonomous mode back on. This is rare.
- `OrchestrationModeSetting.copy_with_repository_mode`
  - Sentence: When the file lists the repository in another letter case (`Owner/Repo` against `owner/repo`), the new mode is added as a second key instead of replacing the old one, so lowering to production can leave an autonomous entry in force.
  - Not true. The entry was replaced although its letter case differed. Repository names are compared without looking at letter case.
- `ModeSetter.from_session`
  - Sentence: It asks GitHub for the identity and the notes repository's details whatever the mode, so setting production, which anyone may do, can fail or stall when GitHub or the credential is unavailable.
  - Partly true. Without a GitHub token, setting production fails. When GitHub does not respond it works, but takes 14 to 20 seconds. The answer from GitHub is not needed for production.
- `OrchestrationModeStore.mode_in_force`
  - Sentence: If `fetch_if_present` also returns `None` when the fetch fails, for example offline or on an authentication error, the warning falsely says that no remote has the notes branch and a configured mode silently becomes production.
  - Partly true. When the notes cannot be reached, production applies, as designed. But the warning wrongly says that the branch does not exist.
- `OrchestrationModeSetting.mode_of`
  - Sentence: The lookup is by exact `Repository` key, so a repository listed as `Owner/Repo` but named `owner/repo` by the origin or the option is treated as unlisted and silently runs in production.
  - Not true. A repository was found whatever its letter case.

## #480

- `set_table`
  - Sentence: When the given file does not exist, is not valid YAML or holds a refused table, nothing here catches the error, so the user may get a raw traceback instead of a clean message and exit code.
  - True. In all three cases a long Python error appears. A similar command, repository-rules import, says in one line that the file does not exist.
- `ModelScaleSetting.to_json`
  - Sentence: Only top-level None values are dropped, and only here, so if the notes file is written by a path that does not call `to_json`, a named scale is stored with `choices: null` and refused on the next read.
  - Not true. Every command that saves this file leaves the empty entry out, and the file reads back correctly.
- `ModelChoice.describe_table`
  - Sentence: The lines follow the mapping's own order, so a person's table written with its difficulties out of order is shown in that order rather than from easiest to hardest.
  - True. The table is shown in the order the person wrote it. Nothing in the pull request says which order is meant.
- `ModelScaleSetting.refuse_choices_without_value`
  - Sentence: Building a setting in code with an explicit `choices=None`, or reloading a plain dump of a named scale, is refused although None is the field's own default.
  - Partly true. Creating the setting in code works. Only a file with an empty choices entry is refused, and that is on purpose.
- `RepositorySite.__post_init__`
  - Sentence: A malformed personal table in the notes branch raises while the site is being set up, so the whole site build fails instead of only the model picker falling back.
  - True. But mostly not new: before this change, most mistakes in that file stopped the site too. The set-table command checks a table first, so only a file edited by hand can do this.

## #543

- `FolderListTextFinder.text_nodes_of`
  - Sentence: Text built with a comprehension or generator, as in `os.pathsep.join(str(p) for p in paths)`, or with implicitly concatenated f-strings is not descended into, so its paths given to PATH are still flagged and rewritten to `as_posix()`.
  - Partly true. It happens only when the code visibly makes a path, as in str(Path(p)); str(p) alone is never reported. The description names the generator, but not the f-strings.
- `ItemAssignment.matcher`
  - Sentence: Only a plain single-target `Assign` matches, so `environ['PATH'] += os.pathsep + str(folder)` (an `AugAssign`) or a chained assignment is missed and its path is still rewritten to POSIX text.
  - Partly true. Same limit: only for a visible path, such as Path(folder). The description names both cases.
- `FolderListVariableName.matcher`
  - Sentence: An attribute is matched by member name on any class, so an unrelated `Other.IMPORT_PATH` key exempts its path text from the rule, while a variable class that names its member `PATH` or `PYTHONPATH` is not recognised.
  - True. It is on purpose and described. No code of this kind exists in the repository.
- `SetenvCall.matcher`
  - Sentence: The arguments are matched by position without looking at keywords, so `setenv(value=str(path), name='PATH')` takes the value as the variable and the path is still flagged.
  - Partly true. Only for a visible path, and only with the value written before the name. No code in the repository does this.
- `FolderListTextFinder.text_nodes`
  - Sentence: Only the value expression written directly in the setting is searched, so for `text = str(folder); env['PATH'] = text` the `str(folder)` is still flagged and rewritten to POSIX text.
  - Partly true. Only for a visible path. The description names it. It happened once in the repository, and this pull request repairs that place.
