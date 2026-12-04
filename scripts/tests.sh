#!/usr/bin/env bash

set -euo pipefail

if (($#)); then
    exec uv run --group testing pytest "$@"
fi

coverage_dir="$(mktemp -d)"
trap 'rm -f -- "$coverage_dir/.coverage"; rmdir -- "$coverage_dir"' EXIT
coverage_file="$coverage_dir/.coverage"

if command -v cygpath >/dev/null 2>&1; then
    # Convert the coverage file path to a Windows path if running on Cygwin
    coverage_file="$(cygpath -w "$coverage_file")"
fi

COVERAGE_FILE="$coverage_file" uv run --group testing pytest \
    --cov=src \
    --cov-report=term \
    tests
