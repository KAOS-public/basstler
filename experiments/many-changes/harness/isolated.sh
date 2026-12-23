#!/bin/bash
# usage: isolated.sh <run folder> <command...>
# CHECKER, when set, is the folder of the statement checker, seen read-only as /checker.
# Runs a command that sees only its own run folder, as /project: other runs, hidden scenarios and transcripts are out of its reach.
set -e
run="$1"; shift
mkdir -p /project /checker
export run CHECKER
exec unshare -m bash -c '
mount --make-rprivate /
mount --bind "$run" /project
if [ -n "$CHECKER" ]; then mount --bind "$CHECKER" /checker; mount -o remount,bind,ro /checker; fi
mount -t tmpfs tmpfs /home/user
mount -t tmpfs tmpfs /root/.claude/projects
mount -t tmpfs tmpfs /tmp
cd /project
for name in $(compgen -e | grep ^BASSTLER_); do unset "$name"; done
export PYTHONDONTWRITEBYTECODE=1
exec "$@"' isolated "$@"
