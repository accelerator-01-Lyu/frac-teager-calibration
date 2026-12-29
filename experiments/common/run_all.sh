#!/usr/bin/env bash
# Run all Phase 0 unit tests (POSIX mirror of run_all.ps1).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python "$ROOT/experiments/common/unit_tests.py"
