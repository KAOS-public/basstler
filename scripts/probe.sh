cd "$(cygpath -u "${RUNNER_TEMP}")"
for name in "plain" "a space" "a user's files" "a [b] c" "a user & (files)" "a \$b"; do
  mkdir -p "${name}/project"; git init -q "${name}/project" || (cd "${name}/project" && git init -q)
  path="$(cd "${name}/project" && pwd)"
  echo "== ${path}"
  git -C "${path}" rev-parse --is-inside-work-tree
  (cd "${path}" && git rev-parse --is-inside-work-tree --path-format=absolute --git-common-dir)
  PROBE_PATH="${path}" PYTHONPATH="${path}:${path}/b" python -c 'import os, sys; print("argument", sys.argv[1:]); print("variable", os.environ["PROBE_PATH"]); print("PYTHONPATH", os.environ["PYTHONPATH"])' "${path}" --project="${path}"
  (cd "${path}" && echo "pwd -W: $(pwd -W)")
done
true
