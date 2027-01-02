# Sourced (not executed) by every hook and skill entry point, so all of them
# resolve the plugin, the project and the personal-notes remote, branch and
# path with the exact same precedence: git config > environment variable > (for the
# remote) the pointer on origin's notes branch session start followed > the
# zero-config default. See ./README.md.

# path_for_every_program <path>: prints the path. Git Bash translates /c/... for a Windows
# program unless it holds one of these characters; such a path is printed as Windows
# spells it, which bash reads too.
path_for_every_program() {
  case "${OSTYPE}:$1" in
    msys*:*[\'\`\[\]]* | cygwin*:*[\'\`\[\]]*) cygpath --mixed -- "$1" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

# HOOKS_DIR / PLUGIN_ROOT: where this plugin's own files are - derived from this
# file's own location on disk (${BASH_SOURCE[0]}, which - inside a sourced file -
# is that file's own path, not the sourcing script's), so every script and
# document path below is absolute, whichever project the plugin serves.
#
# Every hook, skill and module sources this file, several at each session start, and Git
# Bash starts a process slowly, so what runs on sourcing uses the shell's own expansions
# rather than dirname, basename and cut, and asks git once where one answer serves twice.
# A Windows path separates its parts with either slash; a bare file name has none.
HOOKS_DIR="${BASH_SOURCE[0]%"${BASH_SOURCE[0]##*[/\\]}"}"
HOOKS_DIR="$(cd "${HOOKS_DIR:-.}" && path_for_every_program "${PWD}")"
PLUGIN_ROOT="${HOOKS_DIR%/*}"
PLUGIN_ROOT="${PLUGIN_ROOT:-/}"
# Exported so a module of the package run from here finds the plugin's scripts
# too (see basstler.plugin_root.PluginRoot).
export BASSTLER_PLUGIN_ROOT="${PLUGIN_ROOT}"

# Git Bash rewrites an argument holding ":" and "/" as a Windows path before git
# sees it, breaking "refs/...:<path>" object names and "+refs/...:refs/..." refspecs.
# basstler.environment.GitBashVariable.ARGUMENT_CONVERSION_EXCLUSIONS; ignored elsewhere.
export MSYS2_ARG_CONV_EXCL="refs/;+refs/"

# PROJECT_ROOT: the project the session works in - CLAUDE_PROJECT_DIR, which
# Claude Code sets for every hook, else the top of the git repository the caller
# runs in, for a script run by hand. Never derived from this file's location: the
# plugin lives outside the project it serves.
PROJECT_ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
PROJECT_ROOT="$(cd "${PROJECT_ROOT}" && path_for_every_program "${PWD}")"

# Every git command below works in the repository of the directory it runs in, whatever
# git's environment names, as it does for a hook or an alias. The index named stays for a
# check of what is committed, unless it is of another worktree than PROJECT_ROOT.
if [ -n "${GIT_DIR:-}${GIT_COMMON_DIR:-}${GIT_WORK_TREE:-}${GIT_INDEX_FILE:-}" ]; then
  NAMED_GIT_DIRECTORY="$(git rev-parse --absolute-git-dir 2>/dev/null)" || true
  FOUND_GIT_DIRECTORY="$(
    unset GIT_DIR GIT_COMMON_DIR GIT_WORK_TREE
    git -C "${PROJECT_ROOT}" rev-parse --absolute-git-dir 2>/dev/null
  )" || true
  if [ -n "${FOUND_GIT_DIRECTORY}" ]; then
    unset GIT_DIR GIT_COMMON_DIR GIT_WORK_TREE
    [ "${FOUND_GIT_DIRECTORY}" = "${NAMED_GIT_DIRECTORY}" ] || unset GIT_INDEX_FILE
  fi
fi
# BASSTLER_HOME: where the package's environments and anything installed for
# them live - one per user rather than one per clone.
BASSTLER_HOME="$(path_for_every_program \
  "${BASSTLER_HOME:-${XDG_DATA_HOME:-${HOME}/.local/share}/basstler}")"
# BASSTLER_ENVIRONMENTS_DIRECTORY: holds one package environment per project,
# so projects on different plugin releases never install over each other.
BASSTLER_ENVIRONMENTS_DIRECTORY="${BASSTLER_HOME}/environments"

# basstler_environment_name: prints the name of the environment of the project
# directory $1 - its last component, then a checksum of the whole path, so two
# projects of one name keep apart.
basstler_environment_name() {
  local checksum name="${1##*/}"
  checksum="$(printf '%s' "$1" | cksum)"
  printf '%s-%s\n' "${name:-/}" "${checksum%% *}"
}

# Every answer below is about a git repository, so anywhere else fails closed rather
# than reporting plausible rows about nothing. The status is
# basstler.exit_codes.ShellConfigurationExitCode.NOT_IN_REPOSITORY. A hook, which sets
# OUTSIDE_REPOSITORY_IS_NO_OP (see basstler.sh), has nothing to do there and exits 0 silently.
# A script that sets ONLY_ENVIRONMENT_OUTSIDE_REPOSITORY gets the package environment of a
# session started there, and IS_IN_REPOSITORY=false, instead.
#
# Git's answer is whether PROJECT_ROOT is inside a work tree, then the repository's
# common git directory, shared by its worktrees.
REPOSITORY_ANSWER="$(git -C "${PROJECT_ROOT}" rev-parse --is-inside-work-tree \
  --path-format=absolute --git-common-dir 2>/dev/null)" || true
IS_IN_REPOSITORY=true
if [ "${REPOSITORY_ANSWER%%$'\n'*}" != true ]; then
  if [ "${ONLY_ENVIRONMENT_OUTSIDE_REPOSITORY:-false}" = true ]; then
    IS_IN_REPOSITORY=false
    BASSTLER_ENVIRONMENT_DIRECTORY="${BASSTLER_ENVIRONMENT_DIRECTORY:-${BASSTLER_ENVIRONMENTS_DIRECTORY}/$(basstler_environment_name "${PROJECT_ROOT}")}"
    return 0
  fi
  if [ "${OUTSIDE_REPOSITORY_IS_NO_OP:-false}" = true ]; then
    exit 0
  fi
  echo "basstler: ${PROJECT_ROOT} is not inside a git work tree, so nothing was checked - run this from the project's checkout" >&2
  exit 78
fi
REPOSITORY_COMMON_DIRECTORY="${REPOSITORY_ANSWER#*$'\n'}"
# Git before 2.31, as on Debian 11, does not know --path-format: it repeats the option,
# then names the directory as seen from PROJECT_ROOT. The shell follows that, as git asked
# inside .git would look for its path in safe.directory; one that is not there stays as named.
case "${REPOSITORY_COMMON_DIRECTORY}" in
  --path-format=*)
    REPOSITORY_COMMON_DIRECTORY="${REPOSITORY_COMMON_DIRECTORY#*$'\n'}"
    REPOSITORY_COMMON_DIRECTORY="$(
      unset CDPATH
      cd -- "${PROJECT_ROOT}"
      if [ -d "${REPOSITORY_COMMON_DIRECTORY}" ]; then
        cd -- "${REPOSITORY_COMMON_DIRECTORY}" && pwd -P
      else
        printf '%s/%s' "$(pwd -P)" "${REPOSITORY_COMMON_DIRECTORY}"
      fi
    )" ;;
esac
CLAUDE_LOCAL_MD="${PROJECT_ROOT}/CLAUDE.local.md"
# Whether Claude Code runs this in a cloud session (basstler.locations.ClaudeCodeVariable.REMOTE),
# which setup-review-triage's skill reads; unset elsewhere, so it is "false" there.
CLAUDE_CODE_REMOTE="${CLAUDE_CODE_REMOTE:-false}"

# Every caller also does `git` operations (config, fetch, worktree, branch)
# that assume they're running inside the project. Move there explicitly instead
# of trusting the invoking cwd to already be inside it (or inside it at all) -
# git itself would otherwise auto-discover a *different* repo if run from
# inside some other one, or fail outright if run from outside any repo.
cd "${PROJECT_ROOT}"

NOTES_BRANCH="$(git config --get claude.personalNotesBranch || true)"
NOTES_BRANCH="${NOTES_BRANCH:-${CLAUDE_PERSONAL_NOTES_BRANCH:-claude/personal-notes}}"

NOTES_PATH="$(git config --get claude.personalNotesPath || true)"
NOTES_PATH="${NOTES_PATH:-${CLAUDE_PERSONAL_NOTES_PATH:-.claude/personal/notes.md}}"

# NOTES_REMOTE may be either a configured remote's name (e.g. "origin") or a
# raw git URL (e.g. "https://github.com/<you>/<repo>") - `git fetch`/`git
# push` accept both interchangeably, and a URL needs no `git remote add`
# first. Use a URL whenever your own fork isn't the clone's "origin" (for
# example, some session environments name the upstream repo "origin" and your
# fork something else) - the URL form works without depending on that
# session-specific remote name/alias existing at all.

# REPOSITORY_STATE_DIRECTORY: the directory under the repository's common git directory
# that holds the per-clone scratch state
# (basstler.locations.RepositoryStateLocation.DIRECTORY). Git never tracks that
# directory, so nothing written there reaches a host project's working tree.
REPOSITORY_STATE_DIRECTORY="${REPOSITORY_COMMON_DIRECTORY}/basstler"

# NOTES_REPOSITORY_POINTER_PATH / NOTES_REPOSITORY_POINTER_KEY: the pointer origin's
# notes branch holds when the notes live in a separate repository, naming it in git's
# config format. Mirrors basstler.locations.ProjectLocation.NOTES_REPOSITORY_POINTER.
NOTES_REPOSITORY_POINTER_PATH=".claude/personal/notes-repository"
NOTES_REPOSITORY_POINTER_KEY="notes.repository"
# NOTES_REPOSITORY_POINTER_REFERENCE: where origin's notes branch is fetched to read it.
NOTES_REPOSITORY_POINTER_REFERENCE="refs/basstler/notes-repository-pointer"
# NOTES_REPOSITORY_RECORD: the repository the pointer named when session start last
# followed it (basstler.locations.RepositoryStateLocation.NOTES_REPOSITORY_RECORD).
NOTES_REPOSITORY_RECORD="${REPOSITORY_STATE_DIRECTORY}/notes-repository"

# address_on_host <url>: prints the host and the whole path there, in lower case and
# without the user, port and suffix a URL's forms differ in; nothing for a path. Mirrors
# basstler.repository_address.RepositoryAddress.on_host.
address_on_host() {
  printf '%s\n' "$1" | sed -nE \
      -e 's#^[^/:]+://([^/]*@)?([^/:@]{2,})(:[^/]*)?/+(.*[^/])/*$#\2/\4#p' -e t \
      -e 's#^([^/:]*@)?([^/:@]{2,}):/?([^/]|[^/].*[^/])/*$#\2/\3#p' \
    | sed 's#\.git$##' | tr '[:upper:]' '[:lower:]'
}

# can_be_pointed_to <text>: whether a pointer holding <text> is followed: only to a remote
# of this clone or to a repository another computer serves. Mirrors
# basstler.repository_address.RepositoryAddress.can_be_pointed_to.
can_be_pointed_to() {
  case "$1" in
    "" | -* | *[[:cntrl:]]*) return 1 ;;
  esac
  [ -z "$(git config --get "remote.$1.url" 2>/dev/null)" ] || return 0
  case "$1" in
    https://* | http://* | ssh://* | git://*) ;;
    *://* | *::*) return 1 ;;
  esac
  [ -n "$(address_on_host "$1")" ]
}

# pointed_repository <commit> <remote>: prints the repository the pointer in a commit of
# <remote>'s notes branch names, nothing where it names none. <remote>'s own address, by
# which the notes stay where they are, may be a path.
pointed_repository() {
  local pointed
  pointed="$(git config --blob "$1:${NOTES_REPOSITORY_POINTER_PATH}" \
    --get "${NOTES_REPOSITORY_POINTER_KEY}" 2>/dev/null)" || return 0
  [ "${pointed}" = "$(remote_url "$2")" ] || can_be_pointed_to "${pointed}" || return 0
  printf '%s\n' "${pointed}"
}

# resolve_notes_remote: sets NOTES_REMOTE, the remote name or URL every read and write
# of the notes branch goes to - git config > environment variable > the repository
# NOTES_REPOSITORY_RECORD names > origin - and NOTES_REMOTE_SOURCE to which of them.
NOTES_REMOTE_DEFAULT_SOURCE="built-in default"
NOTES_REMOTE_POINTER_SOURCE="the pointer on origin's ${NOTES_BRANCH}"
resolve_notes_remote() {
  local recorded
  NOTES_REMOTE="$(git config --get claude.personalNotesRemote || true)"
  NOTES_REMOTE_SOURCE="git config claude.personalNotesRemote"
  if [ -z "${NOTES_REMOTE}" ]; then
    NOTES_REMOTE="${CLAUDE_PERSONAL_NOTES_REMOTE:-}"
    NOTES_REMOTE_SOURCE="environment variable CLAUDE_PERSONAL_NOTES_REMOTE"
  fi
  if [ -z "${NOTES_REMOTE}" ] && [ -s "${NOTES_REPOSITORY_RECORD}" ]; then
    recorded="$(cat "${NOTES_REPOSITORY_RECORD}")"
    if can_be_pointed_to "${recorded}"; then
      NOTES_REMOTE="${recorded}"
      NOTES_REMOTE_SOURCE="${NOTES_REMOTE_POINTER_SOURCE}"
    fi
  fi
  if [ -z "${NOTES_REMOTE}" ]; then
    NOTES_REMOTE="origin"
    NOTES_REMOTE_SOURCE="${NOTES_REMOTE_DEFAULT_SOURCE}"
  fi
}
resolve_notes_remote

# NETWORK_LIMIT_SECONDS: how long a web server may send nothing while it is asked for the
# notes, empty for no limit. Git counts only once the connection stands: a server silent
# before that, while an https connection is set up, is waited for 300 s.
NETWORK_LIMIT_SECONDS=""
# SILENT_NOTES_REMOTES: the remotes given up on, which are not asked again: a line each,
# holding how many seconds it was waited for and its address.
SILENT_NOTES_REMOTES=""

# remember_silent_remote <remote> <seconds>: adds one that was waited for that long.
remember_silent_remote() {
  SILENT_NOTES_REMOTES+="$2 $(remote_url "$1")"$'\n'
}

# seconds_without_answer <remote>: prints how long <remote>, given up on, was waited for;
# nothing for any other.
seconds_without_answer() {
  local address silent seconds
  address="$(remote_url "$1")"
  while read -r seconds silent; do
    [ -z "${seconds}" ] || [ "${silent}" != "${address}" ] || printf '%s\n' "${seconds}"
  done <<< "${SILENT_NOTES_REMOTES}"
}

# ask_remote <remote> <git arguments...>: runs a git command that reaches <remote>. Under a
# limit git itself gives up, so nothing it started stays. What it had received by then can
# stay as .git/objects/pack/tmp_pack_*, until git cleans up.
ask_remote() {
  local remote="$1" started="${SECONDS}" errors reason seconds
  shift
  if [ -z "${NETWORK_LIMIT_SECONDS}" ]; then
    git "$@" 2>/dev/null
    return
  fi
  [ -z "$(seconds_without_answer "${remote}")" ] || return 1
  # A file, as a pipe would wait for every process that git's ssh leaves behind. Without
  # one, git still gives up, and which remote was silent stays unknown.
  errors="$(mktemp 2>/dev/null)" || errors=""
  # Set as variables, as only those go before a personal limit for one address.
  if LC_ALL=C GIT_HTTP_LOW_SPEED_LIMIT=1 GIT_HTTP_LOW_SPEED_TIME="${NETWORK_LIMIT_SECONDS}" \
      git "$@" 2> "${errors:-/dev/null}"; then
    rm -f "${errors}" || true
    return 0
  fi
  reason="$(cat "${errors:-/dev/null}")"
  rm -f "${errors}" || true
  case "${reason}" in
    *"Operation too slow"*) seconds="${NETWORK_LIMIT_SECONDS}" ;;
    *"connection timeout"* | *"due to timeout"* | *"Timeout was reached"* | *"timed out"*)
      seconds="$((SECONDS - started))" ;;
    *) return 1 ;;
  esac
  remember_silent_remote "${remote}" "${seconds}"
  return 1
}

# fetch_quietly <remote> <refspec>: fetches, leaving FETCH_HEAD to whoever else fetches.
fetch_quietly() {
  ask_remote "$1" fetch --quiet --no-write-fetch-head -- "$@"
}

# follow_notes_repository_pointer: reads the pointer on origin's notes branch, records
# the repository it names in NOTES_REPOSITORY_RECORD, and resolves NOTES_REMOTE again.
# Sets NOTES_REPOSITORY_POINTER_STATE - overridden (a setting names the remote, so the
# pointer is not read), not-read (origin's notes branch could not be fetched, the record
# kept), none, followed, names-origin, or unreadable (it names no repository, or one named
# like origin's elsewhere; the last two are not followed) - and
# NOTES_REPOSITORY_POINTED to the repository the pointer names, with
# SHOWN_NOTES_REPOSITORY_POINTED what messages name it as.
follow_notes_repository_pointer() {
  NOTES_REPOSITORY_POINTED=""
  SHOWN_NOTES_REPOSITORY_POINTED=""
  if [ -n "$(git config --get claude.personalNotesRemote || true)" ] \
      || [ -n "${CLAUDE_PERSONAL_NOTES_REMOTE:-}" ]; then
    NOTES_REPOSITORY_POINTER_STATE="overridden"
    return 0
  fi
  if ! fetch_quietly origin \
      "+refs/heads/${NOTES_BRANCH}:${NOTES_REPOSITORY_POINTER_REFERENCE}"; then
    NOTES_REPOSITORY_POINTER_STATE="not-read"
    return 0
  fi
  local pointer="${NOTES_REPOSITORY_POINTER_REFERENCE}:${NOTES_REPOSITORY_POINTER_PATH}"
  if ! git cat-file -e "${pointer}" 2>/dev/null; then
    NOTES_REPOSITORY_POINTER_STATE="none"
  else
    NOTES_REPOSITORY_POINTED="$(pointed_repository "${NOTES_REPOSITORY_POINTER_REFERENCE}" origin)"
    SHOWN_NOTES_REPOSITORY_POINTED="$(remote_without_credentials "${NOTES_REPOSITORY_POINTED}")"
    if [ -z "${NOTES_REPOSITORY_POINTED}" ]; then
      NOTES_REPOSITORY_POINTER_STATE="unreadable"
    elif are_one_address "${NOTES_REPOSITORY_POINTED}" origin; then
      NOTES_REPOSITORY_POINTER_STATE="names-origin"
    elif are_the_same_repository "${NOTES_REPOSITORY_POINTED}" origin; then
      NOTES_REPOSITORY_POINTER_STATE="unreadable"
    else
      NOTES_REPOSITORY_POINTER_STATE="followed"
      name_notes_repository_by_pointer "${NOTES_REPOSITORY_POINTED}"
      return 0
    fi
  fi
  rm -f "${NOTES_REPOSITORY_RECORD}"
  resolve_notes_remote
}

# name_notes_repository_by_pointer <repository>: makes the repository origin's pointer
# names NOTES_REMOTE, and records it for later runs, where the clone can. Moved into place
# whole, so no other session finds the record missing.
name_notes_repository_by_pointer() {
  local written="${NOTES_REPOSITORY_RECORD}.$$"
  { mkdir -p "$(dirname "${NOTES_REPOSITORY_RECORD}")" && printf '%s\n' "$1" > "${written}" \
    && mv -f "${written}" "${NOTES_REPOSITORY_RECORD}"; } || true
  NOTES_REMOTE="$1"
  NOTES_REMOTE_SOURCE="${NOTES_REMOTE_POINTER_SOURCE}"
}

# PERSONAL_SETTINGS_PATH / LOCAL_SETTINGS_RELATIVE_PATH / LOCAL_SETTINGS_JSON /
# PERSONAL_SETTINGS_SYNC_STAMP: the personal Claude Code settings round trip -
# `.claude/personal/settings.local.json` on the personal-notes branch, synced into
# this clone's `.claude/settings.local.json` (the file Claude Code itself reads as
# local settings, and which is gitignored). Fixed convention, never overridden: the
# destination is dictated by Claude Code, and the source is per-contributor already
# by virtue of living on that contributor's own notes branch - same reasoning as
# PLANS_DIR and the pr-progress directory below.
PERSONAL_SETTINGS_PATH=".claude/personal/settings.local.json"
LOCAL_SETTINGS_RELATIVE_PATH=".claude/settings.local.json"
LOCAL_SETTINGS_JSON="${PROJECT_ROOT}/${LOCAL_SETTINGS_RELATIVE_PATH}"
# The stamp records the hash of the settings content last synced into - or saved
# out of - LOCAL_SETTINGS_JSON, which is what makes "has this been edited since?"
# answerable at all: without it, a session start cannot tell a file it wrote itself
# last time from one Claude Code (or a human) has since added rules to.
PERSONAL_SETTINGS_SYNC_STAMP="${REPOSITORY_STATE_DIRECTORY}/personal-settings-sync-hash"

# personal_settings_are_locally_modified: returns 0 if this clone's local settings
# exist and differ from what was last synced or saved (so overwriting them would
# lose an edit - typically permission rules Claude Code itself appended after an
# "always allow"), 1 otherwise. Settings that exist but were never synced count as
# modified: nothing recorded them, so nothing may claim them.
personal_settings_are_locally_modified() {
  [ -f "${LOCAL_SETTINGS_JSON}" ] || return 1
  [ -f "${PERSONAL_SETTINGS_SYNC_STAMP}" ] || return 0
  [ "$(git hash-object "${LOCAL_SETTINGS_JSON}")" \
    != "$(cat "${PERSONAL_SETTINGS_SYNC_STAMP}")" ]
}

# record_personal_settings_sync: stamps the local settings' current content as the
# synced baseline, so the next session start may update them in place.
record_personal_settings_sync() {
  mkdir -p "$(dirname "${PERSONAL_SETTINGS_SYNC_STAMP}")"
  git hash-object "${LOCAL_SETTINGS_JSON}" > "${PERSONAL_SETTINGS_SYNC_STAMP}"
}

# current_branch_upstream_remote: prints the remote name the current branch
# tracks (e.g. "abdel-direct" for a branch whose upstream is
# "abdel-direct/some-branch"), or nothing if it has no upstream (detached
# HEAD, or a branch that was never pushed with -u/--set-upstream). Shared by
# fetch_personal_notes_branch below and by create-personal-notes-branch.sh's
# existence check, so both apply the exact same fallback remote. Having no
# upstream is an answer, not an error, so this always returns 0 - otherwise a
# caller under `set -e -o pipefail` (create-personal-notes-branch.sh) exits
# silently with git's 128 instead of going on to create the branch.
current_branch_upstream_remote() {
  local upstream
  upstream="$(git rev-parse --abbrev-ref --symbolic-full-name @{upstream} 2>/dev/null)" || return 0
  printf '%s\n' "${upstream%%/*}"
}

# PERSONAL_NOTES_REFERENCE: where the fetched branch is kept, and the one place
# every reader of the notes branch reads from. Never FETCH_HEAD, which every
# other fetch - by this script, a module, or a concurrent session start -
# overwrites, and never "<remote>/<branch>", which a URL-form remote does not
# create. Equal to basstler.shell_configuration.FetchedBranchReference.
PERSONAL_NOTES_REFERENCE="refs/basstler/personal-notes"

# CONFIGURED_NOTES_SOURCE, UPSTREAM_NOTES_SOURCES: the ref keeping what NOTES_REMOTE last
# served of the branch, and the directory of one such ref per upstream remote, by its name.
# The one at PERSONAL_NOTES_REFERENCE's commit tells which remote the notes came from.
# Equal to basstler.shell_configuration.NotesSourceReference.
CONFIGURED_NOTES_SOURCE="refs/basstler/personal-notes-source/configured"
UPSTREAM_NOTES_SOURCES="refs/basstler/personal-notes-source/upstream"

# fetch_personal_notes_branch_from: fetches NOTES_BRANCH from the remote $1 into
# PERSONAL_NOTES_REFERENCE, then keeps the commit in that remote's own ref $2. The notes
# are read even where that ref cannot be written; it then differs from
# PERSONAL_NOTES_REFERENCE and does not count.
# Git refuses to move a reference another session of the clone moved meanwhile, so the
# branch is then fetched again.
fetch_personal_notes_branch_from() {
  local before after
  before="$(git rev-parse --verify --quiet "${PERSONAL_NOTES_REFERENCE}" || true)"
  until fetch_quietly "$1" \
      "+refs/heads/${NOTES_BRANCH}:${PERSONAL_NOTES_REFERENCE}"; do
    after="$(git rev-parse --verify --quiet "${PERSONAL_NOTES_REFERENCE}" || true)"
    [ "${after}" != "${before}" ] || return 1
    before="${after}"
  done
  git update-ref "$2" "${PERSONAL_NOTES_REFERENCE}" 2>/dev/null || true
}

# fetch_personal_notes_branch: fetches NOTES_BRANCH from NOTES_REMOTE. If that
# fails (remote unreachable, or the branch just isn't there), falls back once
# to the current branch's own upstream remote (current_branch_upstream_remote
# above) - if it has one, and it differs from NOTES_REMOTE - before giving up.
# This covers the common case of a clone whose checked-out branch already
# tracks a contributor's own fork under some other remote name/URL, without
# requiring NOTES_REMOTE to be configured explicitly for it.
#
# On success: sets ACTIVE_NOTES_REMOTE to whichever remote actually served
# the branch (NOTES_REMOTE or the upstream fallback) and SHOWN_NOTES_REMOTE to
# what messages name it as (see remote_without_credentials), keeps the fetched commit
# at PERSONAL_NOTES_REFERENCE and in that remote's own ref, and returns 0.
# On failure: sets ATTEMPTED_NOTES_REMOTES to a human-readable, comma
# separated list of every remote that was tried (for callers that want to
# report it), and returns 1.
#
# For reading only: a save fetches with fetch_notes_to_save, and pushes back to
# ACTIVE_NOTES_REMOTE, the remote the notes came from.
fetch_personal_notes_branch() {
  ACTIVE_NOTES_REMOTE=""
  ATTEMPTED_NOTES_REMOTES="$(remote_without_credentials "${NOTES_REMOTE}")"
  if fetch_personal_notes_branch_from "${NOTES_REMOTE}" "${CONFIGURED_NOTES_SOURCE}"; then
    ACTIVE_NOTES_REMOTE="${NOTES_REMOTE}"
    SHOWN_NOTES_REMOTE="${ATTEMPTED_NOTES_REMOTES}"
    return 0
  fi

  local upstream_remote
  upstream_remote="$(current_branch_upstream_remote)"
  if [ -n "${upstream_remote}" ] && [ "${upstream_remote}" != "${NOTES_REMOTE}" ]; then
    ATTEMPTED_NOTES_REMOTES="${ATTEMPTED_NOTES_REMOTES}, $(remote_without_credentials "${upstream_remote}")"
    if fetch_personal_notes_branch_from "${upstream_remote}" \
        "${UPSTREAM_NOTES_SOURCES}/${upstream_remote}"; then
      ACTIVE_NOTES_REMOTE="${upstream_remote}"
      SHOWN_NOTES_REMOTE="$(remote_without_credentials "${upstream_remote}")"
      return 0
    fi
  fi

  return 1
}

# saves_go_only_to_the_named_repository: whether a setting or a pointer names the notes
# repository, so nothing is saved anywhere else. A name no remote has names none.
saves_go_only_to_the_named_repository() {
  [ "${NOTES_REMOTE_SOURCE}" != "${NOTES_REMOTE_DEFAULT_SOURCE}" ] \
    && [ -n "$(remote_url "${NOTES_REMOTE}")" ]
}

# named_repository_serves_the_notes: whether the notes last fetched may be saved, since
# they came from the repository that is named for them, or none is.
named_repository_serves_the_notes() {
  ! saves_go_only_to_the_named_repository || [ "${ACTIVE_NOTES_REMOTE}" = "${NOTES_REMOTE}" ]
}

# notes_repository_access: prints how a cloud session gets the notes repository attached,
# then runs $1; nothing where it reaches it, elsewhere, or without the package.
notes_repository_access() {
  "${BASSTLER_PYTHON}" -m "${NOTES_ACCESS_MODULE}" --retry "$1" 2>/dev/null || true
}

# notes_repository_is_reachable: whether git can read NOTES_REMOTE.
notes_repository_is_reachable() {
  ask_remote "${NOTES_REMOTE}" ls-remote -- "${NOTES_REMOTE}" > /dev/null
}

# notes_not_served_line: prints why the named NOTES_REMOTE did not serve the notes
# branch, and what to do before running $1.
notes_not_served_line() {
  local shown access
  access="$(notes_repository_access "$1")"
  shown="$(remote_without_credentials "${NOTES_REMOTE}")"
  if [ -n "${access}" ]; then
    printf '%s\n' "${access}"
  elif serves_notes "${NOTES_REMOTE}"; then
    notes_not_stored_line "${NOTES_REMOTE}" "$1"
  elif notes_repository_is_reachable; then
    echo "The notes repository '${shown}' has no branch '${NOTES_BRANCH}' yet, and notes are saved nowhere else. Run create-personal-notes-branch.sh, then $1."
  else
    echo "The notes repository '${shown}' cannot be reached, and notes are saved nowhere else. Attach it to this session, or give this computer access to it, until 'git ls-remote ${shown}' works; then run $1."
  fi
}

# fetch_notes_commit <remote> [<source ref>]: fetches NOTES_BRANCH from <remote> for a
# save, and sets NOTES_COMMIT to what it served, whatever other sessions of the clone
# fetch meanwhile. Keeps it as fetch_personal_notes_branch does, for what only reads it.
fetch_notes_commit() {
  local fetched="refs/basstler/notes-to-save/$$"
  git fetch --quiet --no-write-fetch-head -- "$1" \
    "+refs/heads/${NOTES_BRANCH}:${fetched}" 2>/dev/null || return 1
  NOTES_COMMIT="$(git rev-parse --verify --quiet "${fetched}")" || return 1
  git update-ref -d "${fetched}" || true
  git update-ref "${PERSONAL_NOTES_REFERENCE}" "${NOTES_COMMIT}" 2>/dev/null || true
  [ -z "${2:-}" ] || git update-ref "$2" "${NOTES_COMMIT}" 2>/dev/null || true
  ACTIVE_NOTES_REMOTE="$1"
  SHOWN_NOTES_REMOTE="$(remote_without_credentials "$1")"
}

# answers_without_notes <remote>: whether <remote> can be read and has no NOTES_BRANCH.
answers_without_notes() {
  local found
  found="$(ask_remote "$1" ls-remote -- "$1" "refs/heads/${NOTES_BRANCH}")" && [ -z "${found}" ]
}

# serves_notes <remote>: whether <remote> can be read and has NOTES_BRANCH.
serves_notes() {
  [ -n "$(ask_remote "$1" ls-remote -- "$1" "refs/heads/${NOTES_BRANCH}")" ]
}

# notes_not_stored_line <remote>: prints that <remote> has the notes branch and this clone
# did not store it, and what to do before running $2.
notes_not_stored_line() {
  echo "'$(remote_without_credentials "$1")' has the branch '${NOTES_BRANCH}', but this clone could not store it in '${REPOSITORY_COMMON_DIRECTORY}'. Make that directory writable, with space left, then run $2."
}

# notes_unread_line <remote> <command>: prints why <remote>, which served no notes branch,
# could not be read and what to do before running <command>. Returns 1, printing nothing,
# where it answers that it has no such branch, or the clone has no such remote.
notes_unread_line() {
  local shown
  [ -n "$(remote_url "$1")" ] || return 1
  ! answers_without_notes "$1" || return 1
  if serves_notes "$1"; then
    notes_not_stored_line "$1" "$2"
    return 0
  fi
  shown="$(remote_without_credentials "$1")"
  echo "'${shown}' cannot be reached, so it is not known whether it has the branch '${NOTES_BRANCH}'. Attach it to this session, or give this computer access to it, until 'git ls-remote ${shown}' works; then run $2."
}

# unsaved_copies_directory: prints where session starts keep copies of the edits they replace.
unsaved_copies_directory() {
  echo "$(git -C "${PROJECT_ROOT}" rev-parse --absolute-git-dir)/basstler/unsaved-local-instructions"
}

# say_nothing_was_saved: the first line of every refusal of a save, or SAVE_RESULT where that
# is not known. Says where the edits are if a session start has written CLAUDE.local.md since
# SESSION_START, when the save read it.
say_nothing_was_saved() {
  if [ "${SESSION_START:-$(last_session_start)}" = "$(last_session_start)" ]; then
    echo "${SAVE_RESULT:-Nothing was saved}, and what you wrote stays where it is." >&2
  else
    echo "${SAVE_RESULT:-Nothing was saved}, and a session start replaced CLAUDE.local.md meanwhile. Before you save again, make your edits again in what it holds now: the newest copies in '$(unsaved_copies_directory)', if there are any, hold them." >&2
  fi
}

# fetch_notes_from_the_named_repository: fetch_notes_commit from NOTES_REMOTE, the only
# repository the notes are saved to. Otherwise says why nothing was saved, and returns 1.
fetch_notes_from_the_named_repository() {
  fetch_notes_commit "${NOTES_REMOTE}" "${CONFIGURED_NOTES_SOURCE}" && return 0
  say_nothing_was_saved
  notes_not_served_line "the save again" >&2
  return 1
}

# follow_pointer_to_save: where NOTES_COMMIT holds a pointer, fetches the notes from the
# repository it names instead, so nothing is saved beside a pointer. Returns 1, having said
# why, where that cannot be done.
follow_pointer_to_save() {
  local pointed
  git cat-file -e "${NOTES_COMMIT}:${NOTES_REPOSITORY_POINTER_PATH}" 2>/dev/null || return 0
  pointed="$(pointed_repository "${NOTES_COMMIT}" "${ACTIVE_NOTES_REMOTE}")"
  if [ -n "${pointed}" ] && are_one_address "${pointed}" "${ACTIVE_NOTES_REMOTE}"; then
    return 0
  fi
  if [ -z "${pointed}" ] || are_the_same_repository "${pointed}" "${ACTIVE_NOTES_REMOTE}"; then
    say_nothing_was_saved
    echo "The pointer '${NOTES_REPOSITORY_POINTER_PATH}' on '${SHOWN_NOTES_REMOTE}' names no other repository: '${NOTES_REPOSITORY_POINTER_KEY}' is missing in it, is not a repository's address, or names one of this name at another address. Correct the pointer or remove it, then save again." >&2
    return 1
  fi
  if [ "${NOTES_REMOTE_SOURCE}" != "${NOTES_REMOTE_DEFAULT_SOURCE}" ] \
      && [ "${NOTES_REMOTE_SOURCE}" != "${NOTES_REMOTE_POINTER_SOURCE}" ]; then
    say_nothing_was_saved
    echo "The notes on '${SHOWN_NOTES_REMOTE}' moved to '$(remote_without_credentials "${pointed}")', and the ${NOTES_REMOTE_SOURCE} names '$(remote_without_credentials "${NOTES_REMOTE}")', a remote this clone lacks. Remove that setting, then save again." >&2
    return 1
  fi
  if [ "${ACTIVE_NOTES_REMOTE}" = origin ]; then
    name_notes_repository_by_pointer "${pointed}"
  else
    NOTES_REMOTE="${pointed}"
    NOTES_REMOTE_SOURCE="the pointer on '${SHOWN_NOTES_REMOTE}'"
  fi
  fetch_notes_from_the_named_repository
}

# fetch_notes_to_save: fetches the notes branch a save edits and sets NOTES_COMMIT to its
# commit, and ACTIVE_NOTES_REMOTE and SHOWN_NOTES_REMOTE to where the save goes: the
# repository a setting or a pointer names and no other, else where the notes are read from.
# Returns 1, having said why, also where a pointer could stand that cannot be read.
fetch_notes_to_save() {
  local upstream unread origin_has_notes=0
  if saves_go_only_to_the_named_repository; then
    fetch_notes_from_the_named_repository
    return
  fi
  if [ -n "$(remote_url origin)" ]; then
    if fetch_notes_commit origin; then
      origin_has_notes=1
      follow_pointer_to_save || return 1
    elif serves_notes origin; then
      say_nothing_was_saved
      notes_not_stored_line origin "the save again" >&2
      return 1
    elif ! answers_without_notes origin; then
      say_nothing_was_saved
      echo "'origin' does not answer, so it is not known whether it names another repository for the notes. Save again once 'git ls-remote origin' works." >&2
      return 1
    fi
  fi
  upstream="$(current_branch_upstream_remote)"
  if [ "${origin_has_notes}" = 1 ] && { [ "${upstream}" = origin ] \
      || [ "${NOTES_REMOTE_SOURCE}" = "${NOTES_REMOTE_DEFAULT_SOURCE}" ] \
      || saves_go_only_to_the_named_repository; }; then
    return 0
  fi
  if [ -n "${upstream}" ] && [ "${upstream}" != origin ]; then
    if fetch_notes_commit "${upstream}" "${UPSTREAM_NOTES_SOURCES}/${upstream}"; then
      follow_pointer_to_save
      return
    fi
    if unread="$(notes_unread_line "${upstream}" "the save again")"; then
      say_nothing_was_saved
      echo "${unread}" >&2
      return 1
    fi
  fi
  ATTEMPTED_NOTES_REMOTES="$(remote_without_credentials "${NOTES_REMOTE}")"
  [ -z "${upstream}" ] || [ "${upstream}" = "${NOTES_REMOTE}" ] \
    || ATTEMPTED_NOTES_REMOTES="${ATTEMPTED_NOTES_REMOTES}, ${upstream}"
  echo "Branch '${NOTES_BRANCH}' doesn't exist yet (tried: ${ATTEMPTED_NOTES_REMOTES})." >&2
  echo "Run ./create-personal-notes-branch.sh first, then re-run this script." >&2
  return 1
}

# notes_lines: prints standard input with every line, also the last, ended by a line feed
# alone, so texts that differ only in that compare as the same and a marker written after
# one stands on a line of its own. Read as bytes, as all here is that reads such a text:
# macOS's awk and grep stop at one that is no UTF-8.
notes_lines() {
  LC_ALL=C awk '{ sub(/\r$/, ""); print }'
}

# saved_notes_text <commit>:<path>: prints the lines of that file of the notes branch.
saved_notes_text() {
  git cat-file blob "$1" | notes_lines
}

# commit_personal_notes <worktree> <message>: commits what is staged in a notes
# branch worktree. Stage with `git add --force`, since a person may ignore .claude.
# The project's commit hooks do not run: the notes branch carries none of the files
# they check. Where the clone has no identity of its own, the one the notes record is the
# commit's, as basstler.personal_notes.git_identity decides, or git's where that prints none.
commit_personal_notes() {
  local name="" email=""
  repository_local_git_identity > /dev/null \
    || IFS=$'\t' read -r name email <<< "$("${BASSTLER_PYTHON}" -m "${GIT_IDENTITY_MODULE}" \
      notes-commit-author "$1" "${ACTIVE_NOTES_REMOTE:-${NOTES_REMOTE}}" 2>/dev/null)" || true
  git -C "$1" -c core.hooksPath=/dev/null \
    ${email:+-c "user.name=${name}" -c "user.email=${email}"} commit --quiet -m "$2"
}

# add_notes_worktree <argument...>: adds a worktree to edit the notes branch in, with those
# arguments of git worktree add. The project's hooks do not run, as in commit_personal_notes.
# The worktree has an index of its own, and a repository git finds from its directory.
add_notes_worktree() {
  unset GIT_INDEX_FILE
  if [ -n "${GIT_DIR:-}" ]; then
    echo "Nothing was saved: GIT_DIR is set, and git finds no repository from ${PROJECT_ROOT}" >&2
    echo "without it. Save from a checkout that has a .git of its own." >&2
    return 1
  fi
  git -c core.hooksPath=/dev/null worktree add --quiet "$@"
}

# restart_notes_worktree <directory>: makes <directory> a worktree of NOTES_COMMIT, whatever
# it held, and says so where a save is made again.
restart_notes_worktree() {
  [ "${SAVE_ATTEMPT}" = 1 ] \
    || echo "'${NOTES_BRANCH}' moved during the save; making it again onto that (attempt ${SAVE_ATTEMPT} of ${SAVE_ATTEMPTS})." >&2
  git worktree remove --force "$1" 2>/dev/null || rm -rf "$1"
  add_notes_worktree --detach "$1" "${NOTES_COMMIT}"
}

# push_notes_branch <worktree> <remote> <refspec>: pushes, showing what git says without
# any credential in it, and returns git's own status. The project's pre-push hook runs, but
# for the push of a save that hook starts, which BASSTLER_PUSHING_NOTES marks.
push_notes_branch() {
  local hooks_setting="${BASSTLER_PUSHING_NOTES:+core.hooksPath=/dev/null}"
  {
    BASSTLER_PUSHING_NOTES=true git -C "$1" ${hooks_setting:+-c "${hooks_setting}"} \
      push -- "$2" "$3" 2>&1 >&3 3>&- | text_without_credentials >&2
    return "${PIPESTATUS[0]}"
  } 3>&1
}

# notes_branch_holds_save <worktree>: whether NOTES_COMMIT leaves every file as the save
# committed in <worktree> does, as where a hook its push ran saved the same.
notes_branch_holds_save() {
  {
    git -C "$1" diff-tree -r HEAD~1 "${NOTES_COMMIT}"
    echo "saved:"
    git -C "$1" diff-tree -r HEAD~1 HEAD
  } | LC_ALL=C awk '
    $0 == "saved:" { is_saved = 1; next }
    !is_saved { held[$0]; next }
    { saved++; if ($0 in held) found++ }
    END { exit !(saved && saved == found) }'
}

# SAVE_ATTEMPTS: how many pushes a save makes before it gives up; SAVE_ATTEMPT: which one
# it is at. BASSTLER_PUSH_WAIT_SECONDS: how long it waits before repeating a push that was
# refused although the notes branch did not move, as while another push to it is under way.
SAVE_ATTEMPTS=5
SAVE_ATTEMPT=1
BASSTLER_PUSH_WAIT_SECONDS="${BASSTLER_PUSH_WAIT_SECONDS:-1}"

# push_save <worktree>: pushes the save committed in <worktree>. Returns 1 where another
# save was pushed first that differs, with NOTES_COMMIT set to it. Ends the script, having
# said why, where the save is over.
push_save() {
  local pushed_onto="${NOTES_COMMIT}" shown="${SHOWN_NOTES_REMOTE}" address
  address="$(remote_url "${ACTIVE_NOTES_REMOTE}")"
  until push_notes_branch "$1" "${ACTIVE_NOTES_REMOTE}" "HEAD:${NOTES_BRANCH}"; do
    SAVE_RESULT="It is not known whether the save arrived"
    fetch_notes_to_save || exit 1
    if [ "$(remote_url "${ACTIVE_NOTES_REMOTE}")" != "${address}" ]; then
      say_nothing_was_saved
      echo "The address the notes are read from changed during the save, which started with '${shown}', and a save goes on only with the notes repository it started with. Check where your notes are kept, then save again." >&2
      exit 1
    fi
    if git merge-base --is-ancestor "$(git -C "$1" rev-parse HEAD)" "${NOTES_COMMIT}"; then
      echo "The push went through all the same: its commit arrived on '${NOTES_BRANCH}'." >&2
      return 0
    fi
    notes_branch_holds_save "$1" && return 0
    SAVE_RESULT="Nothing was saved"
    if [ "${SAVE_ATTEMPT}" -ge "${SAVE_ATTEMPTS}" ]; then
      echo "Gave up after ${SAVE_ATTEMPTS} rejected pushes to '${NOTES_BRANCH}' on '${SHOWN_NOTES_REMOTE}'. The last refusal is above." >&2
      say_nothing_was_saved
      exit 1
    fi
    SAVE_ATTEMPT=$((SAVE_ATTEMPT + 1))
    [ "${NOTES_COMMIT}" = "${pushed_onto}" ] || return 1
    echo "'${NOTES_BRANCH}' did not move, so the refusal may pass; pushing again (attempt ${SAVE_ATTEMPT} of ${SAVE_ATTEMPTS})." >&2
    sleep "${BASSTLER_PUSH_WAIT_SECONDS}"
  done
}

# push_edited_text <worktree>: push_save for a text the session may be editing, so the save
# is not made again where another session pushed first: the script ends, having said so.
push_edited_text() {
  push_save "$1" && return 0
  say_nothing_was_saved
  echo "Another session saved to '${NOTES_BRANCH}' during the save. Save again to merge the two." >&2
  exit 1
}

# local_instructions_section <NAME>: prints what CLAUDE.local.md holds between the
# BEGIN-<NAME> and END-<NAME> markers.
local_instructions_section() {
  notes_lines < "${CLAUDE_LOCAL_MD}" \
    | LC_ALL=C awk -v begin="<!-- BEGIN-$1 -->" -v end="<!-- END-$1 -->" \
      '$0 == begin { inside = 1; next } $0 == end { inside = 0 } inside'
}

# local_instructions_have_section <NAME>: whether CLAUDE.local.md holds that section.
local_instructions_have_section() {
  [ -f "${CLAUDE_LOCAL_MD}" ] \
    && [ -n "$(notes_lines < "${CLAUDE_LOCAL_MD}" \
      | LC_ALL=C grep -axF -e "<!-- BEGIN-$1 -->")" ]
}

# replace_local_instructions_section <NAME> <file>: puts the text of <file> between those
# markers.
replace_local_instructions_section() {
  local replaced
  replaced="$(mktemp)"
  notes_lines < "${CLAUDE_LOCAL_MD}" \
    | LC_ALL=C awk -v begin="<!-- BEGIN-$1 -->" -v end="<!-- END-$1 -->" -v file="$2" '
    $0 == end { inside = 0 }
    !inside
    $0 == begin { inside = 1; while ((getline line < file) > 0) print line }
  ' > "${replaced}"
  cat "${replaced}" > "${CLAUDE_LOCAL_MD}"
  rm -f "${replaced}"
}

# read_notes_reference <path>: prints the ref whose blob is the text of the notes branch's
# <path> this worktree last read from or saved to SHOWN_NOTES_REMOTE. Hashed, since not
# every path is a ref name.
read_notes_reference() {
  printf 'refs/worktree/basstler/read-notes/%s\n' \
    "$(printf '%s' "${SHOWN_NOTES_REMOTE}:${NOTES_BRANCH}:$1" | git hash-object --stdin)"
}

# read_notes_text <path>: prints that text, and nothing where none is recorded.
read_notes_text() {
  git cat-file blob "$(read_notes_reference "$1")" 2>/dev/null || true
}

# record_read_notes <path>: records the text on standard input as that text.
record_read_notes() {
  git update-ref "$(read_notes_reference "$1")" "$(git hash-object -w --stdin)"
}

# SESSION_START_REFERENCE: the ref each session start points at a blob of its own once it has
# written CLAUDE.local.md.
SESSION_START_REFERENCE="refs/worktree/basstler/session-start"

# last_session_start: prints that blob, or "none".
last_session_start() {
  git rev-parse --verify --quiet "${SESSION_START_REFERENCE}" || echo none
}

# record_saved_notes <path> [<session start>]: record_read_notes for a text just saved. Not
# where it is from CLAUDE.local.md, as <session start> wrote it, and another wrote that file
# since: the next save would take what that one put there for an edit of the saved text.
record_saved_notes() {
  [ "${2:-$(last_session_start)}" != "$(last_session_start)" ] || record_read_notes "$1"
}

# merge_saved_notes <path> <file> <command...>: merges into <file> what another session
# saved at <path> since this worktree read it, runs <command...> <file> to put the result
# where the session edits it, and records what it merged as read. Returns 1, having said
# why, where nothing may be saved: both changed the same lines, which then hold both versions.
# Call it as a plain statement, so set -e stops the save at any step that fails.
merge_saved_notes() {
  local path="$1" file="$2" read_text saved_text reason status=0
  local this_session="this session" another_session="saved by another session"
  shift 2
  if LC_ALL=C grep -aqxF -e "<<<<<<< ${this_session}" -e ">>>>>>> ${another_session}" "${file}"; then
    echo "Nothing was saved: the text still holds both versions of lines two sessions changed." >&2
    echo "Join them, remove the lines starting with <<<<<<<, ======= and >>>>>>>, and save again." >&2
    return 1
  fi
  git cat-file -e "${NOTES_COMMIT}:${path}" 2>/dev/null || return 0
  read_text="$(mktemp)"
  saved_text="$(mktemp)"
  read_notes_text "${path}" > "${read_text}"
  saved_notes_text "${NOTES_COMMIT}:${path}" > "${saved_text}"
  if cmp -s "${read_text}" "${saved_text}" || cmp -s "${file}" "${saved_text}"; then
    rm -f "${read_text}" "${saved_text}"
    return 0
  fi
  # The style that shows no third version, whatever the user set for their own merges.
  git -c merge.conflictStyle=merge merge-file --quiet \
    -L "${this_session}" -L "read before" -L "${another_session}" \
    "${file}" "${read_text}" "${saved_text}" || status=$?
  # git merge-file returns the number of conflicts, at most 127, and more for an error.
  if [ "${status}" -gt 127 ]; then
    rm -f "${read_text}" "${saved_text}"
    echo "Nothing was saved: git could not merge '${path}' with what another session saved." >&2
    return 1
  fi
  reason="another session changed the same lines of '${path}' on '${NOTES_BRANCH}'."
  git show-ref --verify --quiet "$(read_notes_reference "${path}")" \
    || reason="'${NOTES_BRANCH}' holds another '${path}', which this worktree has no record of reading."
  "$@" "${file}"
  record_read_notes "${path}" < "${saved_text}"
  rm -f "${read_text}" "${saved_text}"
  if [ "${status}" -gt 0 ]; then
    echo "Nothing was saved: ${reason}" >&2
    echo "Both versions are now in the text you saved from, between <<<<<<< and >>>>>>>. Join them," >&2
    echo "remove those lines and save again." >&2
    return 1
  fi
  echo "Another session changed '${path}' too: its changes are kept, and are now in the text you saved from."
}

# default_branch_name: prints the repo's actual default branch name, with no
# network access - resolved from origin's local HEAD ref
# (refs/remotes/origin/HEAD, set by a normal `git clone` or `git remote
# set-head`) when available, otherwise whichever of main/master actually
# exists as a local or origin-tracking branch, otherwise "main". Used by
# pr_progress_path below so a repo whose default branch is neither main nor
# master (e.g. "develop") is still recognized, instead of being silently
# treated as an ordinary per-branch PR-progress branch.
default_branch_name() {
  local remote_head candidate
  remote_head="$(git symbolic-ref -q refs/remotes/origin/HEAD 2>/dev/null)"
  if [ -n "${remote_head}" ]; then
    printf '%s\n' "${remote_head#refs/remotes/origin/}"
    return 0
  fi
  for candidate in main master; do
    if git show-ref --verify --quiet "refs/heads/${candidate}" \
        || git show-ref --verify --quiet "refs/remotes/origin/${candidate}"; then
      printf '%s\n' "${candidate}"
      return 0
    fi
  done
  printf 'main\n'
}

# pr_progress_path: prints the deterministic per-branch PR-progress file path
# (.claude/personal/pr-progress/<branch>.md) for the branch $1, or for whichever
# branch is currently checked out when $1 is not given, and returns 0. Returns 1 (prints nothing) if there's no
# sensible "current PR" to track progress for: detached HEAD, the repo's
# default branch (see default_branch_name above), or the personal-notes
# branch itself. The directory is a fixed convention, independent of
# NOTES_PATH - PR progress is inherently plural/keyed, unlike the single
# personal-notes file, so it isn't tied to wherever NOTES_PATH happens to be
# overridden to.
#
# Shared by session-start.sh and save-pr-progress.sh so both agree on exactly
# the same key for exactly the same branch - there is no other place this
# path is computed, so it can never drift between reading and writing it.
PR_PROGRESS_DIRECTORY=".claude/personal/pr-progress"
pr_progress_path() {
  local branch="${1:-}"
  [ -n "${branch}" ] || branch="$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
  case "${branch}" in
    HEAD|"$(default_branch_name)"|"${NOTES_BRANCH}"|"") return 1 ;;
  esac
  printf '%s/%s.md\n' "${PR_PROGRESS_DIRECTORY}" "${branch}"
}

# PERSONAL_GIT_IDENTITY_PATH: where the human contributor's git identity is
# recorded on the notes branch, so a fresh clone can be given one instead of
# inheriting whatever the environment's global git config happens to be. Fixed
# convention, never overridden - same reasoning as the plan paths below.
#
# Stored in git's own config format and read back with `git config --file`
# rather than parsed here: the format already has a parser, and writing it
# with the same tool that reads it means the two can never disagree.
PERSONAL_GIT_IDENTITY_PATH=".claude/personal/git-identity"

# CONTRIBUTOR_GIT_IDENTITIES_DIRECTORY: where everyone but the notes repository's
# owner records their identity, one file per GitHub login, so colleagues sharing a
# notes branch each author as themselves. Mirrors PersonalNotesProjectLocation in
# basstler.personal_notes.locations; git_identity_path picks the file that applies.
CONTRIBUTOR_GIT_IDENTITIES_DIRECTORY=".claude/personal/git-identities"

# format_git_identity: prints a name and email in the one form every message
# about an identity uses, so the same pair can't be rendered two ways in two
# different reports.
format_git_identity() {
  printf '%s <%s>\n' "$1" "$2"
}

# repository_local_git_identity: prints "<name><TAB><email>" for the identity
# configured in this clone's own config, and returns 0. Returns 1 (prints
# nothing) unless both halves are set - half an identity cannot author a commit,
# so it is not an identity.
repository_local_git_identity() {
  local name email
  name="$(git config --local --get user.name || true)"
  email="$(git config --local --get user.email || true)"
  [ -n "${name}" ] && [ -n "${email}" ] || return 1
  printf '%s\t%s\n' "${name}" "${email}"
}

# recorded_git_identity_exists / recorded_git_identity: whether the notes branch
# carries a git identity at all, and what it records. Caller must have already
# fetched NOTES_BRANCH successfully (see fetch_personal_notes_branch) - these
# read PERSONAL_NOTES_REFERENCE rather than fetching again themselves.
#
# Two functions rather than one for the same reason as plan_branch_index_exists
# above: "nothing is recorded yet" and "what is recorded cannot be used" are
# different answers needing different advice, and a single failing lookup
# collapses them into one.
#
# Both read the file at $1, default git_identity_path's answer.
recorded_git_identity_exists() {
  local identity_path="${1:-$(git_identity_path)}"
  git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${identity_path}" 2>/dev/null
}

recorded_git_identity() {
  local identity_path="${1:-$(git_identity_path)}"
  recorded_git_identity_exists "${identity_path}" || return 1
  local identity_file name email
  identity_file="$(mktemp)"
  git show "${PERSONAL_NOTES_REFERENCE}:${identity_path}" > "${identity_file}"
  name="$(git config --file "${identity_file}" --get user.name || true)"
  email="$(git config --file "${identity_file}" --get user.email || true)"
  rm -f "${identity_file}"
  [ -n "${name}" ] && [ -n "${email}" ] || return 1
  printf '%s\t%s\n' "${name}" "${email}"
}

# git_identity_path_from_package: prints where the notes branch records the
# identity of the account this session works as - PERSONAL_GIT_IDENTITY_PATH for the
# notes repository's owner, also when GitHub does not say who the session is, a file
# below CONTRIBUTOR_GIT_IDENTITIES_DIRECTORY for anyone else (see
# basstler.personal_notes.git_identity). Fails, printing nothing, when the package
# cannot run.
git_identity_path_from_package() {
  local identity_path
  identity_path="$("${BASSTLER_PYTHON}" -m "${GIT_IDENTITY_MODULE}" 2>/dev/null)" \
    || return 1
  [ -n "${identity_path}" ] || return 1
  printf '%s\n' "${identity_path}"
}

# git_identity_path: git_identity_path_from_package, the owner's path when the
# package cannot run.
git_identity_path() {
  git_identity_path_from_package || printf '%s\n' "${PERSONAL_GIT_IDENTITY_PATH}"
}

# tracking_issue_number: prints the plan's tracking_issue, bare or in quotes, from the
# manifest on stdin; nothing where it is no number above zero.
tracking_issue_number() {
  local number="[\"']?0*[1-9][0-9]*[\"']?"
  grep -oE "^tracking_issue:[[:space:]]*${number}([[:space:]]+#.*)?[[:space:]]*$" \
    | head -1 | grep -oE '[0-9]+' | head -1
}

# PLANS_DIR / PLAN_MANIFEST_FILENAME / PLAN_ROADMAP_FILENAME: the one,
# shared definition of where a plan's files live, so no caller re-derives
# these path fragments itself (session-start.sh and save-plan.sh both used
# to build ".claude/personal/plans/<id>/plan.yaml" inline - two independent
# copies of the same literal that could silently drift apart). Fixed
# convention, never overridden - plan storage is plural/generated data, not
# a per-clone preference like NOTES_PATH.
PLANS_DIR=".claude/personal/plans"
PLAN_MANIFEST_FILENAME="plan.yaml"
PLAN_ROADMAP_FILENAME="roadmap.md"

# plan_directory_path / plan_manifest_path / plan_roadmap_path: the
# deterministic per-plan paths for the given plan id. Shared by
# session-start.sh and save-plan.sh so both agree on exactly the same
# layout - see pr_progress_path above for the same reasoning applied to
# PR-progress files.
plan_directory_path() {
  printf '%s/%s\n' "${PLANS_DIR}" "$1"
}
plan_manifest_path() {
  printf '%s/%s/%s\n' "${PLANS_DIR}" "$1" "${PLAN_MANIFEST_FILENAME}"
}
plan_roadmap_path() {
  printf '%s/%s/%s\n' "${PLANS_DIR}" "$1" "${PLAN_ROADMAP_FILENAME}"
}

# PLAN_BRANCH_INDEX_PATH: the generated reverse index mapping every plan
# item's branch to the plan id that tracks it (see
# skills/plan-create/plan-schema.md for the
# full plan.yaml schema this feeds).
PLAN_BRANCH_INDEX_PATH="${PLANS_DIR}/_generated/branch-index.tsv"

# PLAN_HUB_PATH: the hub file - the plan site's address, the registry
# repository holding the complete list of repositories, and that list. Every
# registered repository's notes carry a copy (see basstler.plan_site.hub).
PLAN_HUB_PATH="${PLANS_DIR}/_hub.yaml"
# basstler.plan_site.recommender_command: the `basstler recommender` commands, of
# which save-plan.sh runs check-plan-focus.
RECOMMENDER_COMMAND_MODULE="basstler.plan_site.recommender_command"
# PRIORITY_POLICY_PATH: the priority policy a registry's notes keep beside the hub
# file (see docs/recommender.md). Mirrors RecommenderProjectLocation.PRIORITY_POLICY
# in basstler.recommender.locations.
PRIORITY_POLICY_PATH="${PLANS_DIR}/_priorities.yaml"

# *_MODULE: every Python entry point in this system - defined once, here, so
# every SKILL.md and every workflow source this file and
# use these variables instead of each carrying its own separately-typed literal.
#
# A *_MODULE is an import path rather than a file path, and is run as
# `"${BASSTLER_PYTHON}" -m "${SOME_MODULE}"`, BASSTLER_PYTHON being the
# package's own interpreter (see resolve_basstler_python below).
#
# BASSTLER_CHECKOUT: the basstler source checkout this plugin sits in, when it
# sits in one - a development clone, or a plugin run straight from a clone of
# its repository. Empty for a plugin installed on its own, whose package comes
# from its repository at the plugin's own release instead (see
# basstler_package_source below).
BASSTLER_CHECKOUT=""
if [ -f "${PLUGIN_ROOT}/../uv.lock" ] && [ -d "${PLUGIN_ROOT}/../packages" ]; then
  BASSTLER_CHECKOUT="$(cd "${PLUGIN_ROOT}/.." && path_for_every_program "${PWD}")"
  # Every distribution's source, exported so every module a caller runs is that
  # checkout's own, whichever interpreter runs it, and whatever an install
  # elsewhere would resolve to.
  case "${BASSTLER_CHECKOUT}" in ?:/*) SEARCH_PATH_SEPARATOR=";" ;; *) SEARCH_PATH_SEPARATOR=":" ;; esac
  for BASSTLER_DISTRIBUTION_SOURCE in "${BASSTLER_CHECKOUT}"/packages/*/src; do
    PYTHONPATH="${BASSTLER_DISTRIBUTION_SOURCE}${PYTHONPATH:+${SEARCH_PATH_SEPARATOR}${PYTHONPATH}}"
  done
  export PYTHONPATH
fi
# basstler: the package's command tree, which prints the installed version.
BASSTLER_COMMAND_MODULE="basstler"
# basstler.plan_site: renders the plan site - the hub, every registered repository's
# index, and every plan's page - from the repositories the hub file lists.
BUILD_SITE_MODULE="basstler.plan_site"
# basstler.plan_site.hub: registers a repository in the hub file, and prints the
# address of a page on the plan site.
PLAN_HUB_MODULE="basstler.plan_site.hub"
# basstler.plan_site.build_start: starts the plan site's build with this session's own
# GitHub credential, after a push to the notes branch.
PLAN_SITE_BUILD_START_MODULE="basstler.plan_site.build_start"
# basstler.personal_notes.access: in a cloud session, prints how to attach a notes
# repository other than the checkout's own when the session cannot reach it.
NOTES_ACCESS_MODULE="basstler.personal_notes.access"
# basstler.personal_notes.session_notes: follows origin's pointer and fetches the notes a
# session starts with, printing a row for each thing session-start.sh says about them.
SESSION_NOTES_MODULE="basstler.personal_notes.session_notes"
# basstler.personal_notes.git_identity: prints where the notes branch records the
# git identity of the account this session works as.
GIT_IDENTITY_MODULE="basstler.personal_notes.git_identity"
# basstler.plan.item_brief: prints one plan item's brief - the plan header, the item
# and its live state, its dependencies' live readiness and the plan's standing rules.
ITEM_BRIEF_MODULE="basstler.plan.item_brief"
# basstler.plan.item_bootstrap: opens an item's branch and draft pull request and
# records its manifest entry - invoked from plan-item-kickoff/SKILL.md and
# add-plan-item/SKILL.md.
PLAN_ITEM_BOOTSTRAP_MODULE="basstler.plan.item_bootstrap"
# basstler.plan.item_mode: resolves whether a plan-item skill asks, plans, or
# implements on its own - invoked from plan-item-mode/SKILL.md and from
# plan-item-kickoff/plan-item-resolve via execution-modes.md.
PLAN_ITEM_MODE_MODULE="basstler.plan.item_mode"
# basstler.plan.manifest_tools: reads a plan id out of a manifest and regenerates
# the branch index - the manifest plumbing save-plan.sh calls.
PLAN_MANIFEST_TOOLS_MODULE="basstler.plan.manifest_tools"
# Its subcommand listing the items that carry no recommended model.
PLAN_UNMODELLED_ITEMS_COMMAND="unmodelled-items"
# basstler.plan.size_limits: prunes landed items and refuses a plan or progress
# notes over their limits - the gate save-plan.sh and save-pr-progress.sh run.
PLAN_SIZE_LIMITS_MODULE="basstler.plan.size_limits"
# basstler.plan.save_staging: merges a session's edit of a plan into a checkout of the
# notes branch, records its merged items, checks it and rewrites the branch index.
PLAN_SAVE_STAGING_MODULE="basstler.plan.save_staging"
# basstler.plan.merged_items: records a plan's items done whose pull requests GitHub
# reports merged, so a save drops them.
PLAN_MERGED_ITEMS_MODULE="basstler.plan.merged_items"
# Its subcommand recording every plan on the notes branch and pushing the result.
PLAN_MERGED_ITEMS_EVERY_PLAN_COMMAND="every-plan"
# basstler.document_references: names every module and skill a document cites
# that this release no longer ships, and what replaced it.
DOCUMENT_REFERENCES_MODULE="basstler.document_references"
# basstler.personal_notes.progress_notes: deletes the progress notes of branches whose pull requests
# have all merged or closed.
PROGRESS_NOTES_MODULE="basstler.personal_notes.progress_notes"
# basstler.plan.updates_since_support: renders the plan-state delta
# plan-updates-since.sh reports.
PLAN_UPDATES_SINCE_SUPPORT_MODULE="basstler.plan.updates_since_support"
# stack: read-only stacked-PR status tool (status/check/next/restack-plan)
# - see its own module docstring and STACK_DIRECTORY/README.md.
STACK_MODULE="basstler.stack"
# maintenance: the deterministic maintenance executor a stacked-PR pass
# runs - board export, fast-forward, restack, promote, run-report.
MAINTENANCE_MODULE="basstler.maintenance"
# basstler.plan.check_scope_overlap: reports which of an item's paths a given branch
# already touches - the mechanical half of add-plan-item's scope decision.
CHECK_SCOPE_OVERLAP_MODULE="basstler.plan.check_scope_overlap"
# basstler.upstream_reviews: reports the review threads a fork branch's upstream
# pull request has collected, read directly where GraphQL is reachable, as on a runner.
UPSTREAM_REVIEWS_MODULE="basstler.upstream_reviews"
# basstler.upstream_reviews.mirror: asks the fork's Action to mirror a fork pull
# request's upstream review onto it, and reads that comment - run by /upstream-reviews.
UPSTREAM_REVIEWS_MIRROR_MODULE="basstler.upstream_reviews.mirror"
# basstler.playbook.session_start: runs the playbook's session-start steps and prints
# their rows of session-start.sh's summary.
SESSION_START_MODULE="basstler.playbook.session_start"
# dependencies: prints the package's requirements an environment does not
# have - what missing_dependencies below calls.
BASSTLER_DEPENDENCIES_MODULE="basstler.setup.dependencies"
# plan-item-modes.toml on the personal-notes branch: the per-user override
# basstler.plan.item_mode layers on top of the package's shipped defaults.
PERSONAL_PLAN_ITEM_MODES_PATH=".claude/personal/plan-item-modes.toml"
# basstler.setup.personal_notes: the whole personal-notes setup as one command
# that needs no session; /setup-personal-notes asks the questions and runs it.
SETUP_PERSONAL_NOTES_MODULE="basstler.setup.personal_notes"

# Every path from here on is absolute, under PLUGIN_ROOT: Claude Code discovers
# a skill and its reference documents by path.
#
# MAINTENANCE_BLOCKER_OWNER: the name stack maintenance writes its own
# blockers under, so it replaces and clears its own entries and never one a
# person wrote. Named here once, since the writer and the clearer have to
# agree on it exactly - see basstler.plan.item_bootstrap's block/unblock operations.
MAINTENANCE_BLOCKER_OWNER="stacked-pr-maintenance"
# write-personal-notes-file.sh: generic commit-and-push-one-file-to-the
# personal-notes-branch helper.
WRITE_PERSONAL_NOTES_FILE_SCRIPT="${HOOKS_DIR}/write-personal-notes-file.sh"

# SETUP_PERSONAL_NOTES_DIRECTORY / *_DOCUMENT / STARTER_NOTES_FILE: the
# one-time-setup half of this system - the skill a person runs first
# (/setup-personal-notes), the starter notes it offers, and the shared "is this
# clone set up yet?" procedure every other skill defers to instead of restating
# it. Same defined-once reasoning as every path above.
SETUP_PERSONAL_NOTES_DIRECTORY="${PLUGIN_ROOT}/skills/setup-personal-notes"
# SESSION_RULES_FILE: the rules every session using basstler's skills follows,
# which session-start.sh loads into CLAUDE.local.md.
SESSION_RULES_FILE="${HOOKS_DIR}/session-rules.md"
# CREATE_PERSONAL_NOTES_BRANCH_SCRIPT: the script that creates the notes
# branch, named once here because a script that finds the branch missing tells
# the user to run it.
CREATE_PERSONAL_NOTES_BRANCH_SCRIPT="${HOOKS_DIR}/create-personal-notes-branch.sh"
# PLAN_SIZE_CHECK_MODULE: whether a plan is already full, for `/add-plan-item`
# and `/plan-create` to check before writing into or as it - never refuses,
# unlike save-plan.sh's limits, since the routing decision has to happen
# before a save is even attempted. Same defined-once reasoning as every path
# above.
PLAN_SIZE_CHECK_MODULE="basstler.plan.size_check"
# prerequisite-check.md: the shared "run check-setup.sh, run
# /setup-personal-notes if it fails" procedure that plan-create,
# plan-item-kickoff and plan-item-resolve each reference in
# one line rather than each spelling it out.
SETUP_PREREQUISITE_DOCUMENT="${SETUP_PERSONAL_NOTES_DIRECTORY}/prerequisite-check.md"
# starter-notes.md: the default content /setup-personal-notes offers to seed a
# brand-new notes file with, so a first session starts from working
# conventions instead of an empty file.
STARTER_NOTES_FILE="${SETUP_PERSONAL_NOTES_DIRECTORY}/starter-notes.md"

# SAVE_PLAN_SCRIPT: same reasoning as the block above, extended to
# save-plan.sh - unlike the other hook scripts in this directory (which are
# always run directly by a human, once, per hooks/README.md's own setup
# instructions), save-plan.sh is invoked from plan-create/SKILL.md's own
# bootstrap step, i.e. a real caller this codebase controls - the same
# duplication risk, just for a hook script instead of a skill's own one.
SAVE_PLAN_SCRIPT="${HOOKS_DIR}/save-plan.sh"

# GITHUB_LIST_PULL_REQUESTS_TOOL / GITHUB_PULL_REQUEST_READ_TOOL: the two
# MCP tools every pr_data.json-gathering procedure in this system calls
# (see pr-data-fetching.md), named once here so every doc references the
# same constant instead of retyping the literal identifier. Documentation
# aliases only, not live substitutions: Claude Code's tool-calling
# mechanism has no notion of a shell-expanded tool name, so an actual call
# always still has to type the literal name below - but a session that has
# sourced this file can read `${GITHUB_LIST_PULL_REQUESTS_TOOL}` in a doc
# and know exactly which tool that refers to, the same way it already does
# for every script path above.
GITHUB_LIST_PULL_REQUESTS_TOOL="mcp__github__list_pull_requests"
GITHUB_PULL_REQUEST_READ_TOOL="mcp__github__pull_request_read"

# plan_id_for_branch: prints the plan id that tracks the given branch, per
# PLAN_BRANCH_INDEX_PATH on PERSONAL_NOTES_REFERENCE, and returns 0. Returns 1 (prints
# nothing) if the index doesn't exist yet, or the branch isn't in it. Caller
# must have already fetched NOTES_BRANCH successfully (see
# fetch_personal_notes_branch) - this reads PERSONAL_NOTES_REFERENCE rather than
# fetching again itself, so session-start.sh and save-plan.sh each fetch
# exactly once per run.
#
# The index is tab-separated values (TSV): one "<branch><TAB><plan-id>" line
# per branch, generated fresh in full by ./save-plan.sh on every run (never
# hand-edited or incrementally patched). TSV rather than a hand-rolled
# YAML-lookalike matched by fixed-string grep: it's an unambiguous, widely
# understood interchange format - a tab can never appear inside a branch
# name or plan id, so a field-based match can't misfire the way a
# substring/prefix match on a YAML-shaped string could - while still
# needing nothing beyond `awk`, which every session-start environment
# already has (see the module docstring: session-start.sh must not gain a
# hard dependency on python3/PyYAML just to check whether the current
# branch belongs to a plan).
#
# The empty text joined to each side makes awk compare them as text: it compares two
# names that both read as numbers by value, so 7.3 would be 7.30.
plan_id_for_branch() {
  local branch="$1"
  git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLAN_BRANCH_INDEX_PATH}" 2>/dev/null || return 1
  git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_BRANCH_INDEX_PATH}" 2>/dev/null \
    | awk -F'\t' -v branch="${branch}" '$1 "" == branch "" { print $2; exit }'
}

# recorded_site_url: the plan site's address from the fetched hub file. Fails
# when the notes branch has no hub file; prints nothing when it names no site.
recorded_site_url() {
  git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLAN_HUB_PATH}" 2>/dev/null || return 1
  git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_HUB_PATH}" \
    | awk '$1 == "site_url:" && $2 != "null" { print $2; exit }'
}

# plan_site_page_url: the address of the notes repository's page on the plan site,
# of one of its plans ([<plan-id>]), or of one item's card ([<plan-id>
# <item-id>]), from the fetched hub file. Fails when the notes branch has no
# hub file, it names no site, the notes remote names no repository, or the package
# cannot run; the lookup's own error
# goes to stderr, so a caller that checked recorded_site_url first can tell a
# failed lookup from a missing site.
plan_site_page_url() {
  local plan_id="${1:-}"
  local item_id="${2:-}"
  local hub_file
  local notes_repository
  local status=0
  git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLAN_HUB_PATH}" 2>/dev/null || return 1
  notes_repository="$(repository_name "${ACTIVE_NOTES_REMOTE:-${NOTES_REMOTE}}")"
  if [ "${notes_repository}" = "${UNNAMED_REPOSITORY}" ]; then
    echo "The notes remote names no owner/repo, so its plans have no page." >&2
    return 1
  fi
  hub_file="$(mktemp)"
  git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_HUB_PATH}" > "${hub_file}"
  "${BASSTLER_PYTHON}" -m "${PLAN_HUB_MODULE}" page-url --hub "${hub_file}" \
    --repository "${notes_repository}" \
    ${plan_id:+--plan "${plan_id}"} ${item_id:+--item "${item_id}"} \
    || status=$?
  rm -f "${hub_file}"
  return "${status}"
}

# personal_notes_remote: the remote name or URL the notes branch lives on.
personal_notes_remote() {
  printf '%s
' "${NOTES_REMOTE}"
}

# text_without_credentials: standard input with no URL's user name and password, but for
# the user every SSH address of GitHub's names, alone before the host. Mirrors
# basstler.credential_redaction.
text_without_credentials() {
  sed -E 's#://git@([^@/[:space:]]*)([/[:space:]]|$)#:git@//\1\2#g; s#://[^/[:space:]]+@#://***@#g; s#:git@//#://git@#g'
}

# remote_without_credentials: remote $1 (a name or a URL) as it may be shown.
remote_without_credentials() {
  printf '%s\n' "$1" | text_without_credentials
}

# UNNAMED_REPOSITORY: what repository_name prints for a remote naming no repository.
UNNAMED_REPOSITORY="this repository"

# remote_url: the URL of remote $1 (a name or a URL) as configured, empty for none.
remote_url() {
  case "$1" in
    */*|*:*) printf '%s\n' "$1" ;;
    *) git config --get "remote.$1.url" 2>/dev/null || true ;;
  esac
}

# repository_name: the repository remote $1 (a name or a URL, default origin)
# configures, as owner/repo whatever URL form it takes, or UNNAMED_REPOSITORY for none.
repository_name() {
  local path
  # What follows the host of a URL, or of an SSH address without a scheme.
  path="$(remote_url "${1:-origin}" | sed -E \
    's#\\#/#g; s#/+$##; s#\.git$##; s#^[^/:]+://[^/]*##; s#^[^/]*:##; s#^/+##')"
  case "${path}" in
    */*) printf '%s\n' "${path}" | sed -E 's#^.*/([^/]+/[^/]+)$#\1#' ;;
    *) printf '%s\n' "${UNNAMED_REPOSITORY}" ;;
  esac
}

# are_the_same_repository: whether remotes $1 and $2 (names or URLs) name one repository,
# by its URL where that names none.
are_the_same_repository() {
  local first second
  first="$(repository_name "$1" | tr '[:upper:]' '[:lower:]')"
  second="$(repository_name "$2" | tr '[:upper:]' '[:lower:]')"
  if [ "${first}" = "${UNNAMED_REPOSITORY}" ]; then
    first="$(remote_url "$1")"
    second="$(remote_url "$2")"
  fi
  [ "${first}" = "${second}" ]
}

# are_one_address: whether remotes $1 and $2 (names or URLs) are addresses of one
# repository: the same text, or one host and path in whatever form.
are_one_address() {
  local first second on_host
  first="$(remote_url "$1")"
  second="$(remote_url "$2")"
  [ "${first}" != "${second}" ] || return 0
  on_host="$(address_on_host "${first}")"
  [ -n "${on_host}" ] && [ "${on_host}" = "$(address_on_host "${second}")" ]
}

# branch_can_hold_plan_item: whether a plan item could ever track the given
# branch. False for a detached HEAD, the repo's default branch, and the
# personal-notes branch: none of the three is per-change work, so telling a
# session "no item tracks this branch" there is noise rather than a prompt to
# record one - work done from them is typically a personal-notes edit that
# never becomes a pull request at all.
#
# Deliberately its own copy of the three cases pr_progress_path excludes,
# rather than a shared helper: the two answer different questions and are
# expected to diverge. A branch whose pull request targets the notes branch
# still wants PR progress tracked, but still never wants a plan item.
branch_can_hold_plan_item() {
  local branch="$1"
  case "${branch}" in
    HEAD|"$(default_branch_name)"|"${NOTES_BRANCH}"|"") return 1 ;;
  esac
  return 0
}

# plan_branch_index_exists / tracked_plan_count: whether any plan is tracked on
# the notes branch at all, and how many distinct ones there are. Same fetched-branch
# precondition as plan_id_for_branch above.
#
# These exist so a caller can tell apart the two situations plan_id_for_branch
# collapses into a single "no": nobody tracks plans here, versus plans exist and
# this branch is in none of them. Only the second is worth a word to a session,
# and only these two functions know which is which, since the index path is
# theirs alone to read.
plan_branch_index_exists() {
  git cat-file -e "${PERSONAL_NOTES_REFERENCE}:${PLAN_BRANCH_INDEX_PATH}" 2>/dev/null
}

tracked_plan_count() {
  plan_branch_index_exists || { printf '0\n'; return 0; }
  git show "${PERSONAL_NOTES_REFERENCE}:${PLAN_BRANCH_INDEX_PATH}" 2>/dev/null \
    | awk -F'\t' 'NF >= 2 { seen[$2] = 1 } END { print length(seen) }'
}

# %% the package's own environment

# BASSTLER_INSTALL_LOCKS_DIRECTORY: holds the install lock of each environment,
# under the environment's own name.
BASSTLER_INSTALL_LOCKS_DIRECTORY="${BASSTLER_HOME}/install-locks"

# basstler_project_directory: prints the main working tree of PROJECT_ROOT's
# repository, so every worktree of a project names the same one.
basstler_project_directory() {
  local project="${REPOSITORY_COMMON_DIRECTORY%/.git}"
  printf '%s\n' "${project:-/}"
}

# BASSTLER_ENVIRONMENT_DIRECTORY: the package's virtual environment of the
# session's project, which session-start.sh creates where it is missing and
# installs the package into, and exports so every command of the session runs
# it, whichever repository it runs in.
BASSTLER_ENVIRONMENT_DIRECTORY="${BASSTLER_ENVIRONMENT_DIRECTORY:-${BASSTLER_ENVIRONMENTS_DIRECTORY}/$(basstler_environment_name "$(basstler_project_directory)")}"
# BASSTLER_PROJECT_FILE_NAME: the file in an environment naming the project
# directory it belongs to, so a session start can remove the environment once
# that directory is gone.
BASSTLER_PROJECT_FILE_NAME="basstler-project"
BASSTLER_PROJECT_FILE="${BASSTLER_ENVIRONMENT_DIRECTORY}/${BASSTLER_PROJECT_FILE_NAME}"

# basstler_install_lock_of: prints the install lock of the environment $1 - a
# directory held while it is created or installed into, holding the holder's
# process id, so a caller that finds the package missing waits for an install
# already running - typically a session start's - rather than racing it. The path may be
# a person's own spelling: ending in slashes, or with Windows' separators in Git Bash.
basstler_install_lock_of() {
  local environment="$1"
  case "${OSTYPE}" in msys* | cygwin*) environment="${environment//\\//}" ;; esac
  while [ "${environment%/}" != "${environment}" ]; do environment="${environment%/}"; done
  printf '%s/%s\n' "${BASSTLER_INSTALL_LOCKS_DIRECTORY}" "${environment##*/}"
}

# basstler_install_marker_of: prints the file holding the process id of whoever
# holds the install lock $1.
basstler_install_marker_of() {
  printf '%s/pid\n' "$1"
}

BASSTLER_INSTALL_LOCK="$(basstler_install_lock_of "${BASSTLER_ENVIRONMENT_DIRECTORY}")"
# BASSTLER_INSTALL_MARKER: the process id of whoever holds BASSTLER_INSTALL_LOCK,
# so a check run meanwhile can tell "being installed" from "missing" - see
# basstler_install_in_progress.
BASSTLER_INSTALL_MARKER="$(basstler_install_marker_of "${BASSTLER_INSTALL_LOCK}")"
# BASSTLER_INSTALLED_SOURCE_FILE: what the environment's package was last
# installed from, so a plugin update - which names a new source - reinstalls it.
BASSTLER_INSTALLED_SOURCE_FILE="${BASSTLER_ENVIRONMENT_DIRECTORY}/basstler-source"
# BASSTLER_INSTALLED_PLUGIN_DIGEST_FILE: plugin_content_digest of the plugin the
# environment's package was last installed for, so a hook running another copy
# of the plugin readies the package for it again.
BASSTLER_INSTALLED_PLUGIN_DIGEST_FILE="${BASSTLER_ENVIRONMENT_DIRECTORY}/basstler-plugin-digest"
# BASSTLER_INSTALLED_DECLARATIONS_FILE: package_declarations_digest of what the
# environment was last known to hold in full, so a hook tells from files alone
# that a checkout's distributions declare something else since.
BASSTLER_INSTALLED_DECLARATIONS_FILE="${BASSTLER_ENVIRONMENT_DIRECTORY}/basstler-declarations-digest"
# BASSTLER_FAILED_DECLARATIONS_FILE: package_declarations_digest of what the last
# install failed for, then the line saying why, so the hooks after it repeat the
# line rather than the install until BASSTLER_FAILED_INSTALL_RETRY_MINUTES have
# passed. Gone once the environment holds everything.
BASSTLER_FAILED_DECLARATIONS_FILE="${BASSTLER_ENVIRONMENT_DIRECTORY}/basstler-failed-declarations"
BASSTLER_FAILED_INSTALL_RETRY_MINUTES=10
# BASSTLER_PYTHON_REQUIREMENT: the interpreters the package supports - the
# requires-python of the package's pyproject.toml, which a test holds this
# equal to.
BASSTLER_PYTHON_REQUIREMENT=">=3.12"
# BASSTLER_PYTHON_VERSIONS: the versions satisfying that requirement, newest
# first, tried as python3.X on PATH and then through the Windows launcher, py
# -3.X, when uv is not there to install the package with.
BASSTLER_PYTHON_VERSIONS="3.14 3.13 3.12"
# BASSTLER_UV_DIRECTORY: where uv is installed on a machine without one, since
# only uv installs the workspace from its lock - with a supported interpreter's
# pip, else the pip on PATH, so even a machine whose only interpreter is too
# old for the package gets an environment, from an interpreter uv fetches.
BASSTLER_UV_DIRECTORY="${BASSTLER_HOME}/uv"
BASSTLER_INSTALLED_UV="${BASSTLER_UV_DIRECTORY}/bin/uv"
# BASSTLER_REPOSITORY_URL: where an installed plugin's package comes from, at
# the plugin's own release.
BASSTLER_REPOSITORY_URL="${BASSTLER_REPOSITORY_URL:-https://github.com/KAOS-public/basstler}"
# BASSTLER_RELEASES_DIRECTORY: a shallow clone of each release an installed
# plugin's package was installed from, under the release's tag.
BASSTLER_RELEASES_DIRECTORY="${BASSTLER_HOME}/releases"
# PLUGIN_MANIFEST: the plugin's manifest. The source tree's names no version;
# the release workflow writes the release's into the plugin it serves, which is
# how a plugin and its package are kept one release.
PLUGIN_MANIFEST="${PLUGIN_ROOT}/.claude-plugin/plugin.json"

# plugin_release: prints the tag of the release PLUGIN_MANIFEST names; fails
# when it names none, as outside a released plugin.
plugin_release() {
  [ -f "${PLUGIN_MANIFEST}" ] || return 1
  local version
  version="$(sed -n 's/^[[:space:]]*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*$/\1/p' \
    "${PLUGIN_MANIFEST}")"
  [ -n "${version}" ] || return 1
  printf 'v%s\n' "${version}"
}

# basstler_package_source: prints what to install the package from - the
# checkout this plugin sits in, else its repository at the plugin's release.
# Fails for a plugin outside a checkout that names no release.
basstler_package_source() {
  if [ -n "${BASSTLER_CHECKOUT}" ]; then
    printf '%s\n' "${BASSTLER_CHECKOUT}"
    return
  fi
  local release
  release="$(plugin_release)" || return 1
  printf 'basstler @ git+%s@%s\n' "${BASSTLER_REPOSITORY_URL}" "${release}"
}

# basstler_install_command: sets BASSTLER_WORKSPACE to the workspace the
# package is installed from - the checkout this plugin sits in, else where the
# plugin's release is cloned - and the array BASSTLER_INSTALL_COMMAND to the
# sync installing it into the package's environment at the versions its lock
# names, editable from a checkout. Returns 1 for a plugin outside a checkout
# that names no release.
basstler_install_command() {
  if [ -n "${BASSTLER_CHECKOUT}" ]; then
    BASSTLER_WORKSPACE="${BASSTLER_CHECKOUT}"
  else
    local release
    release="$(plugin_release)" || return 1
    BASSTLER_WORKSPACE="${BASSTLER_RELEASES_DIRECTORY}/${release}"
  fi
  local uv
  uv="$(available_uv)" || uv=uv
  BASSTLER_INSTALL_COMMAND=(env "UV_PROJECT_ENVIRONMENT=${BASSTLER_ENVIRONMENT_DIRECTORY}"
    "${uv}" sync --frozen --package basstler --no-dev --project "${BASSTLER_WORKSPACE}")
  [ -n "${BASSTLER_CHECKOUT}" ] || BASSTLER_INSTALL_COMMAND+=(--no-editable)
}

# print_basstler_install_command: prints basstler_install_command's command on
# one line, for a reader to run: each word is quoted where a shell needs it.
print_basstler_install_command() {
  basstler_install_command || return 1
  local quoted
  quoted="$(printf ' %q' "${BASSTLER_INSTALL_COMMAND[@]}")"
  printf '%s\n' "${quoted# }"
}

# told_of_no_checkout <command...>: runs it without the variables that name one, so the
# git it starts works in the repository of the clone it is given.
told_of_no_checkout() (
  unset GIT_DIR GIT_COMMON_DIR GIT_WORK_TREE GIT_INDEX_FILE
  "$@"
)

# clone_basstler_release: clones the plugin's release into BASSTLER_WORKSPACE,
# outside a checkout and where it is missing, leaving what git said in
# BASSTLER_INSTALL_OUTPUT and returning its exit status.
clone_basstler_release() {
  [ -z "${BASSTLER_CHECKOUT}" ] || return 0
  [ ! -d "${BASSTLER_WORKSPACE}/.git" ] || return 0
  mkdir -p "${BASSTLER_RELEASES_DIRECTORY}"
  BASSTLER_INSTALL_OUTPUT="$(told_of_no_checkout git clone --quiet --depth 1 \
    --branch "$(plugin_release)" \
    "${BASSTLER_REPOSITORY_URL}" "${BASSTLER_WORKSPACE}" 2>&1)"
}

# basstler_branch_or_tag: prints the basstler branch or tag a workflow runs to
# match the session's package - the plugin's release, or main in a checkout.
# Fails for a plugin outside a checkout that names no release.
basstler_branch_or_tag() {
  plugin_release && return
  [ -n "${BASSTLER_CHECKOUT}" ] || return 1
  printf 'main\n'
}

# basstler_install_in_progress: succeeds while a running process holds
# BASSTLER_INSTALL_MARKER. A marker whose process has ended - a session start
# that was killed - is not an install in progress.
basstler_install_in_progress() {
  install_held_by_live_process "${BASSTLER_INSTALL_LOCK}"
}

# install_held_by_live_process: succeeds while a running process holds the
# install lock $1.
install_held_by_live_process() {
  local marker
  marker="$(basstler_install_marker_of "$1")"
  [ -f "${marker}" ] || return 1
  kill -0 "$(cat "${marker}")" 2>/dev/null
}

# wait_for_basstler_install: waits up to $1 seconds (300 by default) for an
# install in progress to finish, then resolves BASSTLER_PYTHON again, since the
# install may have created the environment. Fails if it is still running then.
wait_for_basstler_install() {
  local remaining="${1:-300}"
  while basstler_install_in_progress; do
    [ "${remaining}" -gt 0 ] || return 1
    sleep 1
    remaining=$((remaining - 1))
  done
  resolve_basstler_python
}

# resolve_basstler_python: sets BASSTLER_ENVIRONMENT_INTERPRETER, the package
# environment's interpreter - Scripts/python.exe where the environment has one,
# as on Windows, else bin/python - and BASSTLER_PYTHON, the interpreter every
# caller runs a module of the package with: the environment's once it exists,
# python3 until then. Run on sourcing, and again by session-start.sh once it
# has created the environment.
resolve_basstler_python() {
  BASSTLER_ENVIRONMENT_INTERPRETER="${BASSTLER_ENVIRONMENT_DIRECTORY}/Scripts/python.exe"
  [ -x "${BASSTLER_ENVIRONMENT_INTERPRETER}" ] \
    || BASSTLER_ENVIRONMENT_INTERPRETER="${BASSTLER_ENVIRONMENT_DIRECTORY}/bin/python"
  if [ -x "${BASSTLER_ENVIRONMENT_INTERPRETER}" ]; then
    BASSTLER_PYTHON="${BASSTLER_ENVIRONMENT_INTERPRETER}"
  else
    BASSTLER_PYTHON="python3"
  fi
}
resolve_basstler_python

# plugin_content_digest: prints a checksum of the plugin's hooks, skills and
# manifest, which changes whenever the plugin is synced at another commit.
plugin_content_digest() {
  (
    cd "${PLUGIN_ROOT}" || exit 1
    local directory
    for directory in hooks skills .claude-plugin; do
      if [ -d "${directory}" ]; then find "${directory}" -type f; fi
    done | LC_ALL=C sort \
      | while IFS= read -r file; do
          printf '%s\n' "${file}"
          cat "${file}"
        done | cksum
  )
}

# installed_for_this_plugin: whether the environment's package was installed
# for the plugin running now. Always true in a checkout, whose package is the
# checkout's own source.
installed_for_this_plugin() {
  [ -n "${BASSTLER_CHECKOUT}" ] && return 0
  [ -f "${BASSTLER_INSTALLED_PLUGIN_DIGEST_FILE}" ] || return 1
  [ "$(cat "${BASSTLER_INSTALLED_PLUGIN_DIGEST_FILE}")" = "$(plugin_content_digest)" ]
}

# installed_from_current_source: whether the environment's package was installed
# from what basstler_package_source names now, for the plugin running now.
installed_from_current_source() {
  installed_for_this_plugin || return 1
  [ -f "${BASSTLER_INSTALLED_SOURCE_FILE}" ] || return 1
  [ "$(cat "${BASSTLER_INSTALLED_SOURCE_FILE}")" = "$(basstler_package_source)" ]
}

# installed_package_is_current: whether BASSTLER_PYTHON imports the package and
# it was installed from the current source.
installed_package_is_current() {
  installed_from_current_source || return 1
  "${BASSTLER_PYTHON}" -c "import basstler" > /dev/null 2>&1
}

# package_declarations_digest: prints a checksum of what the checkout's
# distributions declare; the same one always outside a checkout, where an
# installed package's declarations change only with its source.
package_declarations_digest() {
  [ -n "${BASSTLER_CHECKOUT}" ] || { printf 'installed\n'; return; }
  cat "${BASSTLER_CHECKOUT}"/packages/*/pyproject.toml | cksum
}

# record_complete_package: records that the environment holds everything the
# package declared when package_declarations_digest printed $1.
record_complete_package() {
  printf '%s\n' "$1" > "${BASSTLER_INSTALLED_DECLARATIONS_FILE}"
  rm -f "${BASSTLER_FAILED_DECLARATIONS_FILE}"
}

# record_failed_package: records that the environment could not be given what
# the package declared when package_declarations_digest printed $1, and why.
# Nothing to record in without an environment.
record_failed_package() {
  [ -d "${BASSTLER_ENVIRONMENT_DIRECTORY}" ] || return 0
  { printf '%s\n' "$1"; basstler_package_failure_line; } \
    > "${BASSTLER_FAILED_DECLARATIONS_FILE}"
}

# package_declarations_failed: whether the last install failed for what the
# package declares now, too short a while ago to try again.
package_declarations_failed() {
  [ -f "${BASSTLER_FAILED_DECLARATIONS_FILE}" ] || return 1
  [ -z "$(find "${BASSTLER_FAILED_DECLARATIONS_FILE}" \
    -mmin "+${BASSTLER_FAILED_INSTALL_RETRY_MINUTES}")" ] || return 1
  [ "$(head -n 1 "${BASSTLER_FAILED_DECLARATIONS_FILE}")" = "$(package_declarations_digest)" ]
}

# package_declarations_are_recorded: whether the environment was last known to
# hold everything the package declares now. Always true outside a checkout,
# where only another plugin declares something else. An install newer than the
# record is of a plugin that kept none.
package_declarations_are_recorded() {
  [ -n "${BASSTLER_CHECKOUT}" ] || return 0
  [ -f "${BASSTLER_INSTALLED_DECLARATIONS_FILE}" ] || return 1
  [ ! "${BASSTLER_INSTALLED_SOURCE_FILE}" -nt "${BASSTLER_INSTALLED_DECLARATIONS_FILE}" ] \
    || return 1
  [ "$(cat "${BASSTLER_INSTALLED_DECLARATIONS_FILE}")" = "$(package_declarations_digest)" ]
}

# package_is_recorded_complete: whether the environment was last known to hold
# everything the package requires, and nothing changed since that a file tells.
# Starts no Python, so it does not notice what was removed from the environment.
# False where the locks' directory cannot be written, which the full check names.
package_is_recorded_complete() {
  [ -x "${BASSTLER_ENVIRONMENT_INTERPRETER}" ] || return 1
  if [ -e "${BASSTLER_INSTALL_LOCKS_DIRECTORY}" ]; then
    [ -d "${BASSTLER_INSTALL_LOCKS_DIRECTORY}" ] || return 1
    [ -w "${BASSTLER_INSTALL_LOCKS_DIRECTORY}" ] || return 1
  fi
  basstler_install_in_progress && return 1
  installed_from_current_source || return 1
  package_declarations_are_recorded
}

# missing_dependencies: prints the requirement specifiers - the package itself,
# then the dependencies it declares - that BASSTLER_PYTHON does not have, space
# separated, and nothing at all when it has every one of them. Returns 1
# without printing when the interpreter is missing or the declaration cannot be
# read, which is a caller's problem to word rather than this function's.
#
# The reading is BASSTLER_DEPENDENCIES_MODULE's rather than a snippet written
# out here: it parses a declaration, and parsing embedded in a shell string is
# code nothing can run on its own or test.
missing_dependencies() {
  command -v "${BASSTLER_PYTHON}" > /dev/null 2>&1 || return 1
  if ! "${BASSTLER_PYTHON}" -c "import basstler" > /dev/null 2>&1; then
    printf 'basstler\n'
    return 0
  fi
  local missing
  # Its failure is reported rather than echoed, since an empty answer is what
  # a caller reads as "nothing to install".
  missing="$("${BASSTLER_PYTHON}" -m "${BASSTLER_DEPENDENCIES_MODULE}")" || return 1
  # Unquoted so the module's one-specifier-per-line output is word split and
  # printed back as one space separated line; Windows ends each with a \r too.
  # shellcheck disable=SC2086
  echo ${missing//$'\r'/}
}

# BASSTLER_INSTALL_WAIT_SECONDS: how long to wait for an install another live
# process holds the lock for, before giving up on it.
BASSTLER_INSTALL_WAIT_SECONDS="${BASSTLER_INSTALL_WAIT_SECONDS:-600}"
# BASSTLER_INSTALL_LOCK_MINUTES: the age past which an install lock is taken over
# whoever it names: its process number may be another program's by then, or that
# of an ended process nothing has cleared away.
BASSTLER_INSTALL_LOCK_MINUTES=30

# package_dependencies_report: prints the status and the detail of the setup
# report's package_dependencies row, tab separated. In bash because it must
# answer where the package is missing, or is being installed right now.
package_dependencies_report() {
  local missing
  if basstler_install_in_progress; then
    printf 'in-progress\t%s\n' \
      "process $(cat "${BASSTLER_INSTALL_MARKER}") is installing them for ${BASSTLER_PYTHON} now - do not install them yourself; run: wait_for_basstler_install, then this check again"
  elif ! command -v "${BASSTLER_PYTHON}" > /dev/null 2>&1; then
    printf 'needs-setup\t%s\n' "${BASSTLER_PYTHON} is not on PATH, so the basstler modules cannot run at all"
  elif ! missing="$(missing_dependencies)"; then
    printf 'unverified\t%s\n' "not checked - the basstler package's declared dependencies could not be read"
  elif [ -z "${missing}" ]; then
    printf 'ok\t%s\n' "the basstler package and every requirement it declares are installed for ${BASSTLER_PYTHON}"
  else
    printf 'needs-setup\t%s\n' \
      "not installed for ${BASSTLER_PYTHON}: ${missing} - a session start installs them, or run: $(print_basstler_install_command)"
  fi
}

# acquire_basstler_install_lock: takes BASSTLER_INSTALL_LOCK, waiting while a
# live process holds it and taking it over from one that died holding it.
# Returns 1, setting BASSTLER_PACKAGE_STATE to locked when it is still held after
# BASSTLER_INSTALL_WAIT_SECONDS, and to lock-unavailable when it cannot be made
# or written, as in a read-only directory or on a full disk.
acquire_basstler_install_lock() {
  local waited=0 refused=0
  mkdir -p "${BASSTLER_INSTALL_LOCKS_DIRECTORY}" 2>/dev/null
  until mkdir "${BASSTLER_INSTALL_LOCK}" 2>/dev/null && claim_made_install_lock; do
    if [ ! -d "${BASSTLER_INSTALL_LOCK}" ]; then
      # Its holder may have released it in between, but not time after time.
      refused=$((refused + 1))
      [ "${refused}" -lt 5 ] && continue
      BASSTLER_PACKAGE_STATE=lock-unavailable
      return 1
    fi
    if basstler_install_lock_is_stale; then
      rm -rf "${BASSTLER_INSTALL_LOCK}" 2>/dev/null
      if [ -d "${BASSTLER_INSTALL_LOCK}" ]; then
        BASSTLER_PACKAGE_STATE=lock-unavailable
        return 1
      fi
      continue
    fi
    if [ "${waited}" -ge "${BASSTLER_INSTALL_WAIT_SECONDS}" ]; then
      BASSTLER_PACKAGE_STATE=locked
      return 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
  if ! printf '%s\n' "$$" 2>/dev/null >| "${BASSTLER_INSTALL_MARKER}"; then
    release_basstler_install_lock
    BASSTLER_PACKAGE_STATE=lock-unavailable
    return 1
  fi
}

# claim_made_install_lock: makes BASSTLER_INSTALL_MARKER in the lock mkdir said it made,
# which only one process can: uutils' mkdir before 0.13, as on Ubuntu 26.04, also says so
# of a directory another process made meanwhile. Where it fails, a lock nobody has claimed
# is removed, to be made again.
claim_made_install_lock() {
  (set -o noclobber; : > "${BASSTLER_INSTALL_MARKER}") 2>/dev/null && return
  rmdir "${BASSTLER_INSTALL_LOCK}" 2>/dev/null
  return 1
}

# basstler_install_lock_is_stale: whether whoever took the held lock is gone: the
# process it names has ended, or it has named none for over a minute, as when
# its holder was stopped or the disk filled up while taking it, or it is older
# than BASSTLER_INSTALL_LOCK_MINUTES.
basstler_install_lock_is_stale() {
  local holder
  [ -z "$(find "${BASSTLER_INSTALL_LOCK}" -maxdepth 0 \
    -mmin "+${BASSTLER_INSTALL_LOCK_MINUTES}" 2>/dev/null)" ] || return 0
  holder="$(cat "${BASSTLER_INSTALL_MARKER}" 2>/dev/null)"
  if [ -n "${holder}" ]; then
    ! kill -0 "${holder}" 2>/dev/null
    return
  fi
  [ -n "$(find "${BASSTLER_INSTALL_LOCK}" -maxdepth 0 -mmin +1 2>/dev/null)" ]
}

# release_basstler_install_lock: gives BASSTLER_INSTALL_LOCK back.
release_basstler_install_lock() {
  rm -rf "${BASSTLER_INSTALL_LOCK}"
}

# ensure_basstler_package: creates the package's environment where it is
# missing and installs the package where it is missing or out of date, holding
# BASSTLER_INSTALL_LOCK throughout. Sets BASSTLER_PACKAGE_STATE to one of
#   current             - nothing was missing
#   created             - the environment was created and the package installed
#   installed           - BASSTLER_PACKAGE_REQUIREMENTS were installed
#   unchecked           - what the package requires could not be read
#   locked              - another process held the lock past the wait
#   lock-unavailable    - the lock could not be made or written
#   environment-failed  - no environment could be created
#   install-failed      - installing BASSTLER_PACKAGE_REQUIREMENTS failed
#   release-not-named   - outside a checkout, the plugin names no release to
#                         install the package at
# and returns 1 for the last six, when the package cannot be run.
ensure_basstler_package() {
  BASSTLER_PACKAGE_REQUIREMENTS=""
  acquire_basstler_install_lock || return 1
  resolve_basstler_python
  # Read first: what a pull changes during the install is not installed by it.
  local status=0 declarations
  declarations="$(package_declarations_digest)"
  if install_basstler_package_where_needed; then
    record_complete_package "${declarations}"
  else
    status=1
    record_failed_package "${declarations}"
  fi
  release_basstler_install_lock
  return "${status}"
}

# install_basstler_package_where_needed: ensure_basstler_package's work, run
# while it holds the lock.
install_basstler_package_where_needed() {
  if ! basstler_package_source > /dev/null; then
    BASSTLER_PACKAGE_STATE=release-not-named
    return 1
  fi
  if [ ! -x "${BASSTLER_ENVIRONMENT_INTERPRETER}" ]; then
    BASSTLER_PACKAGE_REQUIREMENTS="$(basstler_package_source)"
    if ! create_basstler_environment; then
      BASSTLER_PACKAGE_STATE=environment-failed
      return 1
    fi
    resolve_basstler_python
    record_basstler_project
    install_basstler_package_or_fail created
    return
  fi
  if ! installed_package_is_current; then
    BASSTLER_PACKAGE_REQUIREMENTS="$(basstler_package_source)"
    install_basstler_package_or_fail installed
    return
  fi
  if ! BASSTLER_PACKAGE_REQUIREMENTS="$(missing_dependencies)"; then
    BASSTLER_PACKAGE_STATE=unchecked
    return 1
  fi
  if [ -z "${BASSTLER_PACKAGE_REQUIREMENTS}" ]; then
    BASSTLER_PACKAGE_STATE=current
    return 0
  fi
  install_basstler_package_or_fail installed
}

# install_basstler_package_or_fail: installs the package into its environment,
# setting BASSTLER_PACKAGE_STATE to $1 when that works and to install-failed
# when it does not.
install_basstler_package_or_fail() {
  local state_when_installed="$1"
  if ! install_basstler_into_environment; then
    BASSTLER_PACKAGE_STATE=install-failed
    return 1
  fi
  BASSTLER_PACKAGE_STATE="${state_when_installed}"
}

# record_basstler_project: writes basstler_project_directory to
# BASSTLER_PROJECT_FILE.
record_basstler_project() {
  basstler_project_directory > "${BASSTLER_PROJECT_FILE}"
}

# installer_error: prints, on one line, the error in $1, what git or uv printed: its
# first two lines, its last four, where the innermost cause is, and a hint naming an
# option. The last line where none is marked as an error. Leaves out every URL's query.
installer_error() {
  local error
  error="$(printf '%s\n' "$1" | LC_ALL=C awk '
    /^ *(hint|help):/ { hinting = 1; if (/`--/) remedy = $0 }
    !NF { hinting = 0; next }
    /^ *(error:|fatal:|×)/ { found = 1; hinting = 0 }
    found && !hinting { line[++count] = $0 }
    END {
      for (i = 1; i <= count; i++) if (i <= 2 || i > count - 4) print line[i]; else if (i == 3) print "..."
      print remedy
    }' | tr -s ' \r\n' ' ')"
  [ -n "${error// }" ] || error="$(printf '%s' "$1" | tail -1)"
  error="${error# }"
  printf '%s' "${error% }" | sed -E 's#(://[^?[:space:]]*\?)[^[:space:]]+#\1***#g'
}

# basstler_package_failure_line: prints, on one line, why the package cannot be
# run after ensure_basstler_package failed, and what to do about it.
basstler_package_failure_line() {
  case "${BASSTLER_PACKAGE_STATE}" in
    locked)
      printf 'basstler is still being installed by another process after %ss; wait for it, or remove %s if no install is running\n' \
        "${BASSTLER_INSTALL_WAIT_SECONDS}" "${BASSTLER_INSTALL_LOCK}" ;;
    lock-unavailable)
      printf 'basstler cannot be installed: %s cannot be written; free space there or make it writable\n' \
        "${BASSTLER_INSTALL_LOCK}" ;;
    environment-unwritable)
      printf 'basstler cannot be installed: %s cannot be written; free space there or make it writable\n' \
        "${BASSTLER_ENVIRONMENT_DIRECTORY}" ;;
    environment-failed)
      printf 'could not create basstler'"'"'s environment at %s: %s\n' \
        "${BASSTLER_ENVIRONMENT_DIRECTORY}" \
        "$(installer_error "${BASSTLER_ENVIRONMENT_OUTPUT}")" ;;
    install-failed)
      printf 'could not install %s: %s - run: %s\n' "${BASSTLER_PACKAGE_REQUIREMENTS}" \
        "$(installer_error "${BASSTLER_INSTALL_OUTPUT}")" \
        "$(print_basstler_install_command)" ;;
    release-not-named)
      printf 'the plugin at %s names no release in its plugin.json, so there is no basstler package of its release to run - reinstall the plugin from the marketplace\n' \
        "${PLUGIN_ROOT}" ;;
    *)
      printf 'could not read what the basstler package requires for %s - run: %s\n' \
        "${BASSTLER_PYTHON}" "$(print_basstler_install_command)" ;;
  esac
}

# ready_basstler_python: returns at once when the package is installed and can
# import its module $1 (any, when not given), leaving to a process of its own
# what a checkout's distributions declare since. Otherwise completes or waits on
# its install, and exits the calling script with basstler_package_failure_line
# on stderr when it still cannot run.
ready_basstler_python() {
  if installed_package_is_current; then
    package_declarations_are_recorded && return 0
    # A checkout's own source is always found; what it imports may not be.
    if "${BASSTLER_PYTHON}" -c "import basstler${1:+.$1}" > /dev/null 2>&1; then
      { install_changed_declarations_later || true; } | text_without_credentials >&2
      return 0
    fi
  fi
  if ! ensure_basstler_package; then
    basstler_package_failure_line | text_without_credentials >&2
    exit 1
  fi
}

# install_changed_declarations_later: starts installing what the checkout's
# distributions declare since the install, once the calling script has ended, so
# it neither waits nor runs a package that is being replaced. Prints why the
# package runs as it is, and starts nothing where an install cannot work, has
# just failed for the same declarations or is running. Prints nothing where the
# failed install was repaired by hand since.
install_changed_declarations_later() {
  if package_declarations_failed; then
    local missing
    if missing="$(missing_dependencies)" && [ -z "${missing}" ]; then
      record_complete_package "$(package_declarations_digest)"
      return
    fi
    tail -n +2 "${BASSTLER_FAILED_DECLARATIONS_FILE}"
    return
  fi
  if BASSTLER_INSTALL_WAIT_SECONDS=0 acquire_basstler_install_lock; then
    # A failure that cannot be recorded would be repeated by every hook.
    if ! { printf '\n' > "${BASSTLER_FAILED_DECLARATIONS_FILE}"; } 2>/dev/null; then
      BASSTLER_PACKAGE_STATE=environment-unwritable
    fi
    release_basstler_install_lock
    if [ "${BASSTLER_PACKAGE_STATE:-}" = environment-unwritable ]; then
      basstler_package_failure_line
      return
    fi
  elif [ "${BASSTLER_PACKAGE_STATE}" = locked ]; then
    printf 'basstler runs as last installed in %s, while another process installs into it, holding %s\n' \
      "${BASSTLER_ENVIRONMENT_DIRECTORY}" "${BASSTLER_INSTALL_LOCK}"
    return
  else
    basstler_package_failure_line
    return
  fi
  printf 'basstler runs as last installed in %s; what %s declares since is installed once this ends\n' \
    "${BASSTLER_ENVIRONMENT_DIRECTORY}" "${BASSTLER_CHECKOUT}"
  "${BASH}" -c 'source "$1" && install_basstler_package_after "$2"' \
    install-basstler "${HOOKS_DIR}/resolve-personal-notes-config.sh" "$$" \
    < /dev/null > /dev/null 2>&1 &
}

# install_basstler_package_after: installs what the package is missing once the
# process $1 has ended, unless another process is installing or has done so.
install_basstler_package_after() {
  while kill -0 "$1" 2>/dev/null; do sleep 1; done
  package_declarations_are_recorded && return
  BASSTLER_INSTALL_WAIT_SECONDS=0 ensure_basstler_package
}

# require_basstler_python: exits the calling script, saying what to run, unless
# BASSTLER_PYTHON exists and has every requirement of the package. A session
# start installs them; a checkout where that never ran reaches this message
# instead of a traceback. A package installed for another plugin is readied
# first, as ready_basstler_python does.
require_basstler_python() {
  installed_for_this_plugin || ready_basstler_python
  if ! command -v "${BASSTLER_PYTHON}" > /dev/null 2>&1; then
    echo "${BASSTLER_PYTHON} is required to run the basstler package." >&2
    exit 1
  fi
  local missing
  if ! missing="$(missing_dependencies)"; then
    echo "Could not read what the basstler package requires." >&2
    exit 1
  fi
  if [ -n "${missing}" ]; then
    echo "The basstler package's requirements are not installed for ${BASSTLER_PYTHON}: ${missing}" >&2
    echo "Start a new session, or run: $(print_basstler_install_command)" >&2
    exit 1
  fi
}

# compare_plugin_and_package_releases: sets BASSTLER_INSTALLED_VERSION to the
# version of the package BASSTLER_PYTHON imports, BASSTLER_PLUGIN_RELEASE to
# plugin_release, and BASSTLER_RELEASE_STATE to one of
#   checkout    - both are the source of the checkout the plugin sits in
#   matching    - the package is the plugin's own release
#   mismatched  - the package is another release than the plugin's
#   not-named   - the plugin names no release, so nothing pins the package to it
#   not-read    - the package's version could not be read
compare_plugin_and_package_releases() {
  BASSTLER_PLUGIN_RELEASE="$(plugin_release)" || BASSTLER_PLUGIN_RELEASE=""
  if ! BASSTLER_INSTALLED_VERSION="$("${BASSTLER_PYTHON}" \
      -m "${BASSTLER_COMMAND_MODULE}" --version 2>/dev/null)"; then
    BASSTLER_INSTALLED_VERSION=""
    BASSTLER_RELEASE_STATE=not-read
  elif [ -n "${BASSTLER_CHECKOUT}" ]; then
    BASSTLER_RELEASE_STATE=checkout
  elif [ -z "${BASSTLER_PLUGIN_RELEASE}" ]; then
    BASSTLER_RELEASE_STATE=not-named
  elif [ "${BASSTLER_PLUGIN_RELEASE}" = "v${BASSTLER_INSTALLED_VERSION}" ]; then
    BASSTLER_RELEASE_STATE=matching
  else
    BASSTLER_RELEASE_STATE=mismatched
  fi
}

# create_basstler_environment: creates BASSTLER_ENVIRONMENT_DIRECTORY with uv
# from an interpreter satisfying BASSTLER_PYTHON_REQUIREMENT, which uv fetches
# where none is installed, leaving what was said in BASSTLER_ENVIRONMENT_OUTPUT
# and returning 1 when it fails. A uv is installed first where there is none.
create_basstler_environment() {
  mkdir -p "${BASSTLER_ENVIRONMENTS_DIRECTORY}"
  local uv
  if ! uv="$(available_uv)"; then
    if ! install_uv; then
      BASSTLER_ENVIRONMENT_OUTPUT="no uv on PATH, and uv could not be installed: $(printf '%s' "${BASSTLER_ENVIRONMENT_OUTPUT}" | tail -1)"
      return 1
    fi
    uv="${BASSTLER_INSTALLED_UV}"
  fi
  create_basstler_environment_with "${uv}"
}

# available_uv: prints the uv to create the environment with - the one on PATH,
# else the one install_uv installed earlier - and returns 1 when there is none.
available_uv() {
  command -v uv && return
  [ -x "${BASSTLER_INSTALLED_UV}" ] || return 1
  printf '%s\n' "${BASSTLER_INSTALLED_UV}"
}

# create_basstler_environment_with: creates the environment with the uv at $1,
# which fetches a supported interpreter if none is installed. --no-project, so
# a uv project the caller happens to stand in does not impose its own Python
# requirement, which is not the package's.
create_basstler_environment_with() {
  local uv="$1"
  BASSTLER_ENVIRONMENT_OUTPUT="$(NO_COLOR=1 "${uv}" venv --no-project \
    --python "${BASSTLER_PYTHON_REQUIREMENT}" \
    "${BASSTLER_ENVIRONMENT_DIRECTORY}" 2>&1)"
}

# supported_interpreter: prints the full path of the first interpreter found
# that satisfies BASSTLER_PYTHON_REQUIREMENT - python3.X on PATH for each of
# BASSTLER_PYTHON_VERSIONS, then the Windows launcher's py -3.X - and returns 1
# when there is none.
supported_interpreter() {
  local version
  for version in ${BASSTLER_PYTHON_VERSIONS}; do
    command -v "python${version}" > /dev/null 2>&1 || continue
    "python${version}" -c 'import sys; print(sys.executable)' && return
  done
  command -v py > /dev/null 2>&1 || return 1
  for version in ${BASSTLER_PYTHON_VERSIONS}; do
    py "-${version}" -c 'import sys; print(sys.executable)' 2> /dev/null && return
  done
  return 1
}

# install_uv: installs uv into BASSTLER_UV_DIRECTORY with the pip of
# supported_interpreter, else with the pip on PATH, leaving pip's output in
# BASSTLER_ENVIRONMENT_OUTPUT. A target directory rather than the
# interpreter's own packages, so an externally managed interpreter does not
# refuse it.
install_uv() {
  local interpreter pip=(pip)
  interpreter="$(supported_interpreter)" && pip=("${interpreter}" -m pip)
  BASSTLER_ENVIRONMENT_OUTPUT="$("${pip[@]}" install --target \
    "${BASSTLER_UV_DIRECTORY}" uv 2>&1)"
}

# install_basstler_from_pypi: installs the plugin's release from PyPI into the
# environment and succeeds only once the package runs there, leaving uv's output
# in BASSTLER_INSTALL_OUTPUT. Fails at once in a checkout, whose package is the
# checkout's own, and where the plugin names no release.
install_basstler_from_pypi() {
  [ -z "${BASSTLER_CHECKOUT}" ] || return 1
  local release uv
  release="$(plugin_release)" || return 1
  uv="$(available_uv)" || return 1
  BASSTLER_INSTALL_OUTPUT="$(NO_COLOR=1 "${uv}" pip install --python \
    "${BASSTLER_ENVIRONMENT_INTERPRETER}" "basstler==${release#v}" 2>&1)" || return
  "${BASSTLER_ENVIRONMENT_INTERPRETER}" -m basstler --help > /dev/null 2>&1
}

# install_basstler_into_environment: installs the package into its environment,
# from PyPI at the plugin's release where that works, else with
# basstler_install_command's sync, cloning the plugin's release first outside a
# checkout. Leaves the installer's own output (both streams) in
# BASSTLER_INSTALL_OUTPUT for a caller to report, and returns its exit status.
# On success, records the source it installed from.
install_basstler_into_environment() {
  local source
  source="$(basstler_package_source)"
  basstler_install_command || return 1
  if ! available_uv > /dev/null; then
    BASSTLER_INSTALL_OUTPUT="no uv to install the package with"
    return 1
  fi
  if ! install_basstler_from_pypi; then
    clone_basstler_release || return
    BASSTLER_INSTALL_OUTPUT="$(NO_COLOR=1 told_of_no_checkout \
      "${BASSTLER_INSTALL_COMMAND[@]}" 2>&1)" || return
  fi
  printf '%s\n' "${source}" > "${BASSTLER_INSTALLED_SOURCE_FILE}"
  plugin_content_digest > "${BASSTLER_INSTALLED_PLUGIN_DIGEST_FILE}"
}

# PLAN_STATE_SYNC_STAMP: file, kept in the git directory, recording the personal-notes commit
# SHA that was PERSONAL_NOTES_REFERENCE the last time session-start.sh read plan
# state. This is the "last-seen SHA" the recheck-deltas convention in the personal
# notes is built around: a session that wants to know what changed since it last
# looked diffs from this stamp instead of rereading whole files - see
# ./plan-updates-since.sh.
PLAN_STATE_SYNC_STAMP="${REPOSITORY_STATE_DIRECTORY}/plan-state-sync-sha"
# CHECKED_PLAN_STAMPS: directory beside it, holding one such stamp per plan that
# ./plan-updates-since.sh checked since, named by its plan id
# (basstler.locations.RepositoryStateLocation.CHECKED_PLAN_STAMPS).
CHECKED_PLAN_STAMPS="${REPOSITORY_STATE_DIRECTORY}/checked-plan-shas"

# record_plan_state_sync_stamp: stamps PERSONAL_NOTES_REFERENCE as the notes-branch commit
# this clone has now read every plan's state at. Caller must have already fetched
# NOTES_BRANCH successfully (see fetch_personal_notes_branch) - reads
# PERSONAL_NOTES_REFERENCE rather than fetching again itself, same reasoning as
# plan_id_for_branch above.
record_plan_state_sync_stamp() {
  mkdir -p "$(dirname "${PLAN_STATE_SYNC_STAMP}")"
  git rev-parse "${PERSONAL_NOTES_REFERENCE}" > "${PLAN_STATE_SYNC_STAMP}"
  rm -rf "${CHECKED_PLAN_STAMPS}"
}

# record_checked_plan_stamp: stamps PERSONAL_NOTES_REFERENCE as the commit plan $1
# was last read at, leaving every other plan's baseline alone. With no baseline
# recorded for those yet, $2, the commit $1 was compared with, becomes theirs.
record_checked_plan_stamp() {
  local stamp="${CHECKED_PLAN_STAMPS}/$1"
  mkdir -p "$(dirname "${stamp}")"
  [ -f "${PLAN_STATE_SYNC_STAMP}" ] || git rev-parse "$2" > "${PLAN_STATE_SYNC_STAMP}"
  git rev-parse "${PERSONAL_NOTES_REFERENCE}" > "${stamp}"
}

# last_recorded_plan_state_sha: prints the SHA record_plan_state_sync_stamp
# last recorded, and returns 0. Returns 1 (prints nothing) if nothing has
# been recorded yet - a fresh clone, or one whose session-start.sh predates
# this stamp.
last_recorded_plan_state_sha() {
  [ -f "${PLAN_STATE_SYNC_STAMP}" ] || return 1
  cat "${PLAN_STATE_SYNC_STAMP}"
}

# last_recorded_sha_of_plan: prints the SHA plan $1 was last read at, by its own
# check or else by session-start.sh. Returns 1 (prints nothing) if neither
# recorded one.
last_recorded_sha_of_plan() {
  local stamp="${CHECKED_PLAN_STAMPS}/$1"
  if [ -f "${stamp}" ]; then
    cat "${stamp}"
  else
    last_recorded_plan_state_sha
  fi
}
