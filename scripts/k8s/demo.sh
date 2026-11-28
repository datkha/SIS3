#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
cd "$SIS3_ROOT"
python3 scripts/k8s/demo.py "$@"
