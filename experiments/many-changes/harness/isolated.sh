#!/bin/bash
# usage: isolated.sh <run folder> <command...>
# CHECKER, when set, is the folder with the program that runs at the end of a session, seen read-only as /checker.
# Runs a command that sees only its own run folder, as /project: other runs, their processes, the hidden scenarios, the
# reference programs, transcripts and the access tokens of this machine are out of its reach. The network is not cut off.
set -e
run="$1"; shift
mkdir -p /project /checker
export run CHECKER
exec unshare -m -p -f --kill-child --mount-proc bash -c '
mount --make-rprivate /
mount --bind "$run" /project
if [ -n "$CHECKER" ]; then mount --bind "$CHECKER" /checker; mount -o remount,bind,ro /checker; fi
for hidden in /home/user /root/.claude/projects /root/.claude/file-history /tmp; do
  if [ -d "$hidden" ]; then mount -t tmpfs tmpfs "$hidden"; fi
done
cd /project
for name in $(compgen -e | grep -E "^(BASSTLER_|AWS_|GH_|GITHUB_|CLOUDSDK_AUTH|CLAUDE_CODE_USER_EMAIL|run$|CHECKER$|OLDPWD$|CLAUDE_CODE_MESSAGING)"); do unset "$name"; done
export PYTHONDONTWRITEBYTECODE=1
exec "$@"' isolated "$@"
