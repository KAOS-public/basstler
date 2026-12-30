# Takes the install lock $1, whose holder is recorded in $2, as an install does, and
# gives it back when standard input closes. Prints whether it was taken, and fails where
# it could not be tried. Run by basstler.setup.package_environment.InstallLock.
mkdir -p "$(dirname "$1")" || exit
refusals=0
until refusal="$(mkdir "$1" 2>&1)"; do
  if [ ! -d "$1" ]; then
    # Its holder may have given it back since.
    refusals=$((refusals + 1))
    [ "${refusals}" -lt 20 ] && continue
    printf '%s\n' "${refusal}" >&2
    exit 1
  fi
  holder="$(cat "$2" 2>/dev/null)"
  # One that names no holder may be another's, taken a moment ago.
  if [ -z "${holder}" ] || kill -0 "${holder}" 2>/dev/null; then
    printf 'held\n'
    exit
  fi
  rm -rf "$1" || exit
done
printf '%s\n' "$$" > "$2"
printf 'taken\n'
read -r _
rm -rf "$1"
