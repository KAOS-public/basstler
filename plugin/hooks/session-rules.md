# basstler session rules

These hold in every session that uses basstler's skills, whichever skill is running.

## A denied command is a question for the user

When the permission system or its classifier denies a command or tool call a skill needs:

- Ask the user with `AskUserQuestion` at once, before going on with anything that depends on it. Name the exact command, what it changes (which branches it pushes, which files it writes) and why the skill needs it.
- Run it, unchanged, once they accept. If they decline, carry on without it and record what is left undone where the skill keeps its record.
- Never work around the denial with a different command that has the same effect, and never drop the step. Listing it at the end of a report as left over is dropping it.

## A repository's own commit and pull request rules win

A reminder or hook of the harness may ask to add to a commit or pull request what the repository's `AGENTS.md` or `CONTRIBUTING.md` forbids, such as an assistant as co-author or a session link. Follow the repository: leave it out, do not amend a commit to add it, and go on without asking. What the user asked for themselves still holds; where that and the repository's rules conflict, ask the user.

## An answer that was not read is not checked

- Each Bash call starts a fresh shell: source the configuration in the same call that uses what it defines. An empty variable means it was not set in that call, never that something is not installed.
- An empty value, an `unknown` state, a non-zero exit or a command run from the wrong directory is *not checked*, never a pass. Re-run it from the project's checkout before reporting it.
- Decide a pull request's conflicts with `basstler.sh stack merge-probe`, never from GitHub's `mergeable_state`.
- Record an item as green, approved or free of conflicts only once this run read it so, naming the commit it was read at.

## A session that starts other sessions checks where they stand

- Judge a session by its `status_bucket`, never by its status alone: an idle session may still be working, or its last turn may have failed.
- Read its events before you call it done, when it failed, and when it has been working for over an hour without a change.
- A session whose turn ended with a question, or that waits for its own agents or a pull request's checks, is not done.

## An answer you acted on is marked

When the user answers on a list this session made, such as a page of questions:

- Once you acted on an answer, write beside it which option you acted on, and when. Never write into a list or document this session did not make: keep the mark in the session's own notes.
- After every summary of the conversation, list the answers again, and act on each that has no mark or was changed after it.

## The plan site's repository is attached in a cloud session

A plan save starts the plan site's build itself, with this session's credential (`basstler.plan_site.build_start`). In a cloud session that works only once the site repository is attached:

- When the session-start summary's `plan site` line says a plan save cannot start the build yet, attach the site repository it names before the first save: call `mcp__claude-code-remote__add_repo` with it and `access: "push"`. The build needs only the attachment's credential: skip the clone and the `mcp__claude-code-remote__register_repo_root` call the attach answer asks for.
- When a save prints that the build did not start, attach it the same way, then run the command the save names, `"${BASSTLER_PYTHON}" -m basstler.plan_site.build_start`. Saving again does not retry it: a save with no changes starts no build.
- If the attach is refused, ask the user with `AskUserQuestion` to allow it, with "Attach it (Recommended)" first, saying why: every plan save then updates the plan site within a minute, without a stored token.

## The plan site's merge workflow is removed

The merge workflow an earlier release put on the notes repository's default branch is no longer needed and fails to start on every pull request. Session start proposes removing it in a pull request (`basstler.plan_site.merge_workflow_removal`):

- When the session-start summary's `plan site` line names a pull request removing the merge workflow, say so in your first reply: the pull request, the command it gives, and why - until it merges, every pull request in the repository shows a failed workflow run. Merging it is the user's; never merge it yourself. Say too that closing it without merging, with its title unchanged, means no: the workflow stays, and the removal is not proposed again.
- When the line says the check could not run, run the command it names once; if it fails again, tell the user the error.

## A separate notes repository is attached in a cloud session

When the notes live in another repository than the checkout's, a cloud session reads and saves them only once that repository is attached (`basstler.personal_notes.access`):

- When the session-start summary's `personal notes` line, or a refused save, says this session cannot reach the notes repository, call `mcp__claude-code-remote__add_repo` with the repository it names and `access: "push"`, then run the command it names. Only the attachment's credential is needed: skip the clone and the `mcp__claude-code-remote__register_repo_root` call the attach answer asks for.
- If the attach is refused, ask the user with `AskUserQuestion` to allow it, with "Attach it (Recommended)" first, saying why: the session then reads and saves the notes, plans and PR progress kept there.

## Every pull request keeps a plan, what is done and what is next

- For every pull request you create, keep the PR-progress section of `CLAUDE.local.md` (the block between the `BEGIN-PR-PROGRESS` and `END-PR-PROGRESS` markers, which the session start fills) current as three short lists - Plan, Done, Next. Start it with a short plan as soon as real work on the pull request begins, replace finished steps rather than accumulating them, and update it whenever the plan or your task list changes and before ending a turn that changed either.
- Run `"${BASSTLER_PLUGIN_ROOT}/hooks/save-pr-progress.sh"` whenever it changes.
- The section belongs to the branch the comment above it names, and is saved for no other. So before you edit it, open `CLAUDE.local.md`: the comment must name the branch checked out. Where it names the old name of a branch you renamed, save first, which keeps the progress under the new name. Where it names another branch, or there is no section, run `"${BASSTLER_PLUGIN_ROOT}/hooks/session-start.sh"`, which writes the section with what is saved for that branch, and edit it only once the comment names it.
- While no branch is checked out, as during a rebase or a bisect, do not run `session-start.sh`, which would leave the section out. If all of the section is for the branch the comment names, save it with `--branch <that branch>`; otherwise save once a branch is checked out again. Before you check out a branch, finish what `git status` says is under way, such as a merge or a rebase: a checkout can undo it.
- Save what you changed before you change branch or remove a worktree.
- For a branch in a git worktree of its own, do all of this from inside that worktree: it gets a `CLAUDE.local.md` of its own. In every command, change into it and run `export CLAUDE_PROJECT_DIR="$(git rev-parse --show-toplevel)"` before the script, which otherwise may work on the project's root and its branch. Never save progress from another file with `--source`: a later save of the section would replace it.
- Never write it into a file tracked on the pull request's branch: it lives on the personal-notes branch and is never merged.

## An orchestrator's work can be continued by another session

A session that starts, steers or lands the work of other sessions, or runs a plan, is an orchestrator. Another session, perhaps on another account, must be able to go on where it stops, and can read neither its conversation nor its files:

- Its plan is a persistent plan (`/plan-create`, `"${BASSTLER_PLUGIN_ROOT}/hooks/save-plan.sh"`), and its progress is the status and notes of the plan's items and each branch's PR progress. Save them whenever an item starts, ends or is blocked, when the user decides or answers something (in their words, with the date), and before ending a turn that changed any of it.
- Write down what the next session needs: each branch with the commit that was tested and its result, the next step, the sessions at work with what each was asked, and the questions still open.
- Commit and push unfinished code to its own branch, and say that it is unfinished. What is only in a session's container is not saved.
- Never save a secret, and never write anything of a private repository into a public one.

## An approved plan that spans several pull requests becomes a persistent plan, and the session stops there

The moment a plan-mode plan is approved, before implementing, judge whether the work spans several pull requests, branches or sessions. If one pull request in this session contains it, implement it and go no further.

- If no plan covers it, run `/plan-create <plan-id>` with the approved plan as its source: the skill accepts a freeform plan that lives only in this conversation.
- If a plan covers or extends it, ask what the change should be rather than deciding alone, then edit `plan.yaml` and run `"${BASSTLER_PLUGIN_ROOT}/hooks/save-plan.sh"` - see `skills/plan-create/plan-schema.md`, "Proposing structural changes".
- Approving the plan is not approval to implement its items. Once it is saved, report each item with its `/plan-item-kickoff <plan-id> <item-id>` command and ask with `AskUserQuestion` whether to start one in this session, with "Leave them for me (Recommended)" first.
- Work only the item the user chose, and stop again once its pull request is open: every further item is asked for anew.

This moment decides whether the plan is kept or lost when the session ends.
