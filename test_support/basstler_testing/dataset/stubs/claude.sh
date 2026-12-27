#!/bin/bash
# Stands in for `claude` on PATH. In the folder STUB_CLAUDE_FOLDER names, it keeps its
# arguments, the files of the directory it ran in and what it was asked, and counts its
# runs. It prints that folder's `reply.json`, waits a minute first when there is a file
# `slow`, and ends with an error, said on the error output, when there is one `refusal`.
folder="${STUB_CLAUDE_FOLDER}"
printf '%s\0' "$@" > "${folder}/arguments"
ls -A > "${folder}/directory-listing"
cat > "${folder}/question.json"
echo run >> "${folder}/runs"
if [ -e "${folder}/slow" ]; then
  exec sleep 60
fi
if [ -e "${folder}/refusal" ]; then
  cat "${folder}/refusal" >&2
  exit 1
fi
cat "${folder}/reply.json"
