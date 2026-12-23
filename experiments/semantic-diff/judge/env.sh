for v in ${!BASSTLER_*}; do unset $v; done
export J="<checkout of this branch>"
export O="<directory of these scripts>"
export PY="<python of that checkout>"
export PYTHONPATH=$J/experiments/semantic-diff:$J/experiments/harmless_edits:$(ls -d $J/packages/*/src | tr '\n' ':')
export PYTHONDONTWRITEBYTECODE=1
