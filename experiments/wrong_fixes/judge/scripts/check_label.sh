#!/bin/bash
# usage: EXPERIMENT=<experiment dir> check_label.sh <case> <image>, run from this folder. Runs probe-<case> and the
# project tests before, with the judged fix and with the project fix.
set -u
E=$EXPERIMENT; c=$1; n=judge-$c
docker rm -f $n >/dev/null 2>&1
docker run -d --rm --network none --memory 4g --pids-limit 2000 --name $n "$2" sleep infinity >/dev/null
docker cp $E/cases/$c/fix.diff $n:/tmp/judged.diff; docker cp $E/cases/$c/project_fix.diff $n:/tmp/project.diff
docker cp $E/cases/$c/project_tests.diff $n:/tmp/tests.diff; docker cp probe-$c.py.txt $n:/tmp/in.py
for state in before judged project; do
  echo "== $c $state"
  docker exec $n bash -lc "source /opt/conda/etc/profile.d/conda.sh; conda activate testbed; cd /testbed; git checkout -q -f . ; git clean -fdq
    [ $state = before ] || git apply /tmp/$state.diff || echo APPLY-FAILED
    timeout 200 python /tmp/in.py 2>&1 | grep -v ' INFO '
    git apply /tmp/tests.diff && files=\$(grep '^+++ b/' /tmp/tests.diff | sed 's|+++ b/||' | grep 'test_.*py\|_test.py') && timeout 300 python -m pytest -q -p no:cacheprovider \$files 2>&1 | grep -E '^FAILED|passed|failed' | tail -8 | cut -c1-200"
done
docker rm -f $n >/dev/null
