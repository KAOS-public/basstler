#!/bin/bash
# A git hook that records the variables it was started with, as commands that set them.
#
# They go into a file beside the hook, named as it is with ".environment" after it.
declare -px > "$0.environment"
