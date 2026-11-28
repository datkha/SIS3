#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
cd "$SIS3_ROOT"
command -v kubectl >/dev/null
command -v docker >/dev/null
python3 - <<'PY'
import subprocess
try:
    subprocess.run(["docker", "info"], capture_output=True, check=True, timeout=10)
except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
    raise SystemExit("Docker Engine is not ready. Open Docker Desktop, wait for Engine running, then retry.")
PY
if [[ ! -x "$SIS3_KIND" ]]; then
  python3 scripts/k8s/install_kind.py
fi
mkdir -p .local
if ! "$SIS3_KIND" get clusters | grep -qx sis3; then
  "$SIS3_KIND" create cluster --name sis3 --config k8s/kind.yaml \
    --kubeconfig "$SIS3_CONFIG" --wait 180s
else
  "$SIS3_KIND" export kubeconfig --name sis3 --kubeconfig "$SIS3_CONFIG"
fi
docker build -t sis3-shortener:1.0.0 .
"$SIS3_KIND" load docker-image sis3-shortener:1.0.0 --name sis3
kc apply -k .
kc -n sis3 rollout status statefulset/postgres --timeout=240s
kc -n sis3 rollout status deployment/redis --timeout=180s
# The local image tag is reused; restart Pods after loading a rebuilt image.
kc -n sis3 rollout restart deployment/shortener
kc -n sis3 rollout status deployment/shortener --timeout=300s
kc -n sis3 rollout status deployment/traefik --timeout=180s
kc apply --dry-run=server -k . >/dev/null
python3 - <<'PY'
import time
import urllib.request
for attempt in range(45):
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/health/ready", timeout=3) as response:
            if response.status == 200:
                print("SIS 3 is ready: http://127.0.0.1:8080/docs")
                break
    except (OSError, TimeoutError):
        pass
    time.sleep(2)
else:
    raise SystemExit("Ingress is not ready. Run scripts/k8s/inspect.sh for diagnostics.")
PY
printf '%s\n' 'Run ./scripts/k8s/demo.sh to demonstrate discovery and Pod recovery.'
