#!/bin/bash
# Stands in for `systemctl` on PATH: appends its arguments to STUB_SYSTEMCTL_LOG, waits
# STUB_SYSTEMCTL_SECONDS and exits with STUB_SYSTEMCTL_EXIT_CODE.
printf '%s\n' "$*" >> "${STUB_SYSTEMCTL_LOG}"
sleep "${STUB_SYSTEMCTL_SECONDS:-0}"
exit "${STUB_SYSTEMCTL_EXIT_CODE:-0}"
