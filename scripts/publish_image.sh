#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
IMAGE="${IMAGE_NAME:-docker.io/kaushalrajpuwar/fraudloop-scorer}"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
SHA="$(git rev-parse HEAD)"
TAG="${IMAGE_TAG:-${SHA:0:12}}"

if [[ -n "$(git status --porcelain)" ]]; then
  echo "Commit your changes before publishing a source-traceable image." >&2
  exit 1
fi
docker info >/dev/null
[[ -x "$PYTHON" ]] || { echo "Set PYTHON to your project Python interpreter." >&2; exit 1; }

echo "[1/5] Train model and enforce quality gate"
BUILD_NUMBER="release-$TAG" "$PYTHON" ml/train.py
echo "[2/5] Run regression tests"
"$PYTHON" -m pytest
echo "[3/5] Build $IMAGE:$TAG"
docker build -f docker/Dockerfile \
  --build-arg APP_VERSION=0.1.0 \
  --build-arg BUILD_NUMBER="release-$TAG" \
  --build-arg GIT_SHA="$SHA" \
  --label "org.opencontainers.image.source=https://github.com/KaushalrajPuwar/fraudloop" \
  --label "org.opencontainers.image.revision=$SHA" \
  -t "$IMAGE:$TAG" -t "$IMAGE:latest" .
echo "[4/5] Push immutable source tag and latest"
docker push "$IMAGE:$TAG"
docker push "$IMAGE:latest"
echo "[5/5] Verify remote manifest"
docker manifest inspect "$IMAGE:$TAG" >/dev/null
printf "Published %s:%s\n" "$IMAGE" "$TAG"
printf "Pull: docker pull %s:%s\n" "$IMAGE" "$TAG"
echo "No Kubernetes deployment was changed."
