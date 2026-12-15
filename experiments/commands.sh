#!/usr/bin/env bash
# Run from anywhere: bash /path/to/Purdue\ SURF/experiments/commands.sh test
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"
PYTHON="$PROJECT_DIR/.venv/bin/python"
case "${1:-help}" in
  test)
    "$PYTHON" -m unittest discover -s tests -v
    ;;
  smoke)
    "$PYTHON" -m experiments run --settings experiments/validation_settings.json \
      --output study_runs/validation --scenarios core_A_balanced_low core_B_balanced_low \
      core_C_two_adjacent_high core_D_two_adjacent_high extra_overload extra_surge --seeds 1 2
    ;;
  pilot)
    "$PYTHON" -m experiments run --scenarios core_D_balanced_medium --seeds 1 2 3
    ;;
  core)
    "$PYTHON" -m experiments run --suite core --seeds 1 2 3 4 5 6 7 8 9 10
    ;;
  extra)
    "$PYTHON" -m experiments run --suite extra --seeds 1 2 3 4 5 6 7 8 9 10
    ;;
  report)
    STUDY_RUN_DIR="$("$PYTHON" -m experiments path)"
    "$PYTHON" -m experiments extract --root "$STUDY_RUN_DIR"
    ;;
  *)
    echo 'Usage: bash experiments/commands.sh {test|smoke|pilot|core|extra|report}'
    ;;
esac
