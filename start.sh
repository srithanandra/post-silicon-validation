#!/usr/bin/env bash
# Launch the Post-Silicon Validation tool.
# Usage: ./start.sh --datasheet datasheets/stm32f103c8t6.yaml [--mock] [...]
set -euo pipefail
cd "$(dirname "$0")"

# Activate the local virtualenv if present (supports both Windows and *nix layouts).
if [ -f ".venv/Scripts/activate" ]; then
  # shellcheck disable=SC1091
  source .venv/Scripts/activate
elif [ -f ".venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

# Default to the STM32F103C8T6 datasheet model if no args are given.
if [ "$#" -eq 0 ]; then
  set -- --datasheet datasheets/stm32f103c8t6.yaml
fi

exec python -m psv "$@"
