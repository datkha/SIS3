#!/usr/bin/env bash
set -euo pipefail
SIS3_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SIS3_CONFIG="$SIS3_ROOT/.local/kubeconfig"
SIS3_KIND="${KIND_BIN:-$SIS3_ROOT/.local/bin/kind}"
kc() {
  kubectl --kubeconfig "$SIS3_CONFIG" --context kind-sis3 "$@"
}
