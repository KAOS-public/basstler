#!/bin/bash
# usage: PUBLISHED=<export.py output> check_published.sh <task> <image> <command in /testbed> <test command>
# Run from this folder. Before, the first drawn published "wrong" fix, and the project's fix.
set -u
n=judge-pub; d=$PUBLISHED/$1
docker rm -f $n >/dev/null 2>&1
docker run -d --rm --network none --memory 4g --pids-limit 2000 --name $n "$2" sleep infinity >/dev/null
for f in fix project tests; do docker cp $d/$f.diff $n:/tmp/$f.diff; done
docker cp probe-opensandbox.py.txt $n:/tmp/opensandbox.py; docker cp probe-pdm.sh $n:/tmp/pdm.sh
docker cp probe-hf.py.txt $n:/tmp/hf.py; docker cp probe-nat_probe.py.txt $n:/tmp/nat_probe.py
docker cp probe-vz.py.txt $n:/tmp/vz.py
for state in before fix project; do
  echo "== $1 $state"
  docker exec $n bash -lc "source /opt/conda/etc/profile.d/conda.sh; conda activate testbed; cd /testbed; git checkout -q -f . ; git clean -fdq
    [ $state = before ] || git apply /tmp/$state.diff || echo APPLY-FAILED
    $3 2>&1 | grep -v ' INFO ' | tail -30
    cd /testbed; git apply /tmp/tests.diff && $4 2>&1 | grep -E '^FAILED|^E |passed|failed' | tail -14 | cut -c1-220"
done
docker rm -f $n >/dev/null
