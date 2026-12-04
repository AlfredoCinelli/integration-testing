#!/usr/bin/env bash

set -euo pipefail

if (($# == 0)); then
    set -- src tests jobs notebooks
fi

status=0
# Run linting with auto-fix on given paths, and capture the exit status to return it at the end
uv run ruff check --fix -- "$@" || status=$?
# Run formatting on given paths
uv run ruff format -- "$@"

exit "$status"