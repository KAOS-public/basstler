#!/bin/bash
# Stands in for `systemctl` on PATH: appends its arguments to STUB_SYSTEMCTL_LOG and
# exits with STUB_SYSTEMCTL_EXIT_CODE. A call holding the word STUB_SYSTEMCTL_HELD_CALL
# first waits until the file STUB_SYSTEMCTL_LET_GO exists.
printf '%s\n' "$*" >> "${STUB_SYSTEMCTL_LOG}"
case " $* " in
  *" ${STUB_SYSTEMCTL_HELD_CALL:-no call} "*)
    until [ -e "${STUB_SYSTEMCTL_LET_GO}" ]; do sleep 0.05; done ;;
esac
exit "${STUB_SYSTEMCTL_EXIT_CODE:-0}"
