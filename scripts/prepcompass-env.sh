#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

usage() {
  echo "Usage: $0 {init|up|down|ps|logs|config} {dev|release}"
  exit 2
}
[[ $# -eq 2 ]] || usage
ACTION="$1"
TARGET="$2"
case "$TARGET" in
  dev) SUFFIX=dev; PROJECT=prepcompass-dev ;;
  release) SUFFIX=release; PROJECT=prepcompass-release ;;
  *) usage ;;
esac
ROOT_ENV=".env.$SUFFIX"
BACKEND_ENV="backend/.env.$SUFFIX"

if [[ "$ACTION" == "init" ]]; then
  [[ -e "$ROOT_ENV" || -e "$BACKEND_ENV" ]] && {
    echo "Refusing to overwrite existing $ROOT_ENV or $BACKEND_ENV." >&2
    exit 1
  }
  cp ".env.$SUFFIX.example" "$ROOT_ENV"
  cp "$BACKEND_ENV.example" "$BACKEND_ENV"
  if command -v openssl >/dev/null 2>&1; then
    SECRET="$(openssl rand -hex 32)"
  else
    echo "openssl is required to generate a database password." >&2
    rm -f "$ROOT_ENV" "$BACKEND_ENV"
    exit 1
  fi
  if [[ "$OSTYPE" == darwin* ]]; then
    sed -i '' "s/GENERATE_ON_INIT/$SECRET/" "$ROOT_ENV"
  else
    sed -i "s/GENERATE_ON_INIT/$SECRET/" "$ROOT_ENV"
  fi
  chmod 600 "$ROOT_ENV" "$BACKEND_ENV"
  mkdir -p ".prepcompass/$SUFFIX/data"
  echo "Initialized isolated $TARGET environment."
  echo "Review $ROOT_ENV and $BACKEND_ENV before starting."
  exit 0
fi

[[ -f "$ROOT_ENV" && -f "$BACKEND_ENV" ]] || {
  echo "Environment not initialized. Run: $0 init $TARGET" >&2
  exit 1
}
compose() {
  docker compose --env-file "$ROOT/$ROOT_ENV" --project-name "$PROJECT" -f "$ROOT/docker-compose.yml" "$@"
}
case "$ACTION" in
  up) compose up -d --build ;;
  down) compose down ;;
  ps) compose ps ;;
  logs) compose logs -f --tail=200 ;;
  config) compose config ;;
  *) usage ;;
esac
