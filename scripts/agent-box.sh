#!/usr/bin/env bash
# agent-box — Hardened, disposable OrbStack/Docker sandbox mounting ONLY the target directory.
# Auto-starts OrbStack if stopped, auto-builds groundhog-agent-box:latest on first use,
# and runs offline (--network=none, --read-only, --cap-drop=ALL, non-root) by default.
set -euo pipefail

SOURCE="${BASH_SOURCE[0]}"
while [[ -L "$SOURCE" ]]; do
  DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)"
  SOURCE="$(readlink "$SOURCE")"
  [[ "$SOURCE" != /* ]] && SOURCE="${DIR}/${SOURCE}"
done
SCRIPT_DIR="$(cd -P "$(dirname "$SOURCE")" && pwd)"
DEFAULT_IMAGE="groundhog-agent-box:latest"
DOCKERFILE_DIR="${SCRIPT_DIR}/agent-box"

NET_MODE="none"
IMAGE="$DEFAULT_IMAGE"
MOUNT_DIR="$PWD"
MEMORY="4g"
CPUS="4"
RW_GIT=0
ALLOW_SENSITIVE_DIR=0
FORCE_BUILD=0
NO_BUILD=0
CMD=()

usage() {
  cat <<'EOF'
Usage: agent-box [OPTIONS] [-- COMMAND...]

Options:
  --net                  Enable outbound bridge network (default: offline / none)
  --image <name>         Container image (default: groundhog-agent-box:latest)
  --dir <path>           Host directory to mount at /workspace (default: $PWD)
  --memory <limit>       Container memory limit (default: 4g)
  --cpus <count>         Container CPU limit (default: 4)
  --rw-git               Mount .git read-write instead of read-only
  --allow-sensitive-dir  Allow mounting sensitive host directories ($HOME, /, ~/.ssh, etc.)
  --build                Rebuild the groundhog-agent-box image before running
  --no-build             Fail instead of auto-building if the image is missing
  -h, --help             Show this help

Examples:
  agent-box                                  # Offline interactive bash on $PWD
  agent-box -- make verify                   # Run verify command offline in $PWD
  agent-box --dir ../wt -- uv run pytest -q  # Run tests offline in a worktree
  agent-box --net --image python:3.13-slim   # Custom image with outbound network
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --net)
      NET_MODE="bridge"
      shift
      ;;
    --image)
      IMAGE="${2:?--image requires a value}"
      shift 2
      ;;
    --dir)
      MOUNT_DIR="${2:?--dir requires a value}"
      shift 2
      ;;
    --memory)
      MEMORY="${2:?--memory requires a value}"
      shift 2
      ;;
    --cpus)
      CPUS="${2:?--cpus requires a value}"
      shift 2
      ;;
    --rw-git)
      RW_GIT=1
      shift
      ;;
    --allow-sensitive-dir)
      ALLOW_SENSITIVE_DIR=1
      shift
      ;;
    --build)
      FORCE_BUILD=1
      shift
      ;;
    --no-build)
      NO_BUILD=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    --)
      shift
      CMD=("$@")
      break
      ;;
    *)
      CMD=("$@")
      break
      ;;
  esac
done

resolve_dir() {
  local target="$1"
  if [[ -d "$target" ]]; then
    (cd -P "$target" && pwd -P)
  else
    printf '%s\n' "$target"
  fi
}

normalize_path_for_compare() {
  local path="$1"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    printf '%s\n' "$path" | tr '[:upper:]' '[:lower:]'
  else
    printf '%s\n' "$path"
  fi
}

if [[ ! -d "$MOUNT_DIR" ]]; then
  echo "agent-box: directory not found: ${MOUNT_DIR}" >&2
  exit 1
fi
MOUNT_DIR="$(cd -P "$MOUNT_DIR" && pwd -P)"

check_sensitive_dir() {
  if [[ "$ALLOW_SENSITIVE_DIR" -eq 1 ]]; then
    return 0
  fi

  local mount_cmp
  mount_cmp="$(normalize_path_for_compare "$MOUNT_DIR")"

  local resolved_home=""
  if [[ -n "${HOME:-}" ]]; then
    resolved_home="$(resolve_dir "$HOME")"
  fi

  local exact_dirs=(
    "/"
    "/Users"
    "$(resolve_dir "/Users")"
  )

  if [[ -n "$resolved_home" ]]; then
    exact_dirs+=(
      "$resolved_home"
      "${resolved_home}/.config"
      "$(resolve_dir "${resolved_home}/.config")"
    )
  fi

  local sensitive sensitive_cmp
  for sensitive in "${exact_dirs[@]}"; do
    sensitive_cmp="$(normalize_path_for_compare "$sensitive")"
    if [[ -n "$sensitive_cmp" && "$mount_cmp" == "$sensitive_cmp" ]]; then
      echo "agent-box: refusing to mount sensitive host directory '${MOUNT_DIR}' (pass --allow-sensitive-dir to override)." >&2
      exit 1
    fi
  done

  if [[ -n "$resolved_home" ]]; then
    local subtree_dirs=()
    local sub
    for sub in ".ssh" ".aws" ".gnupg" ".config/groundhog" ".config/gh"; do
      subtree_dirs+=(
        "${resolved_home}/${sub}"
        "$(resolve_dir "${resolved_home}/${sub}")"
      )
    done
    for sensitive in "${subtree_dirs[@]}"; do
      sensitive_cmp="$(normalize_path_for_compare "$sensitive")"
      if [[ -n "$sensitive_cmp" && ( "$mount_cmp" == "$sensitive_cmp" || "$mount_cmp" == "${sensitive_cmp}/"* ) ]]; then
        echo "agent-box: refusing to mount sensitive host directory '${MOUNT_DIR}' (pass --allow-sensitive-dir to override)." >&2
        exit 1
      fi
    done
  fi
}

check_sensitive_dir

if [[ "$RW_GIT" -eq 0 && -L "${MOUNT_DIR}/.git" ]]; then
  echo "agent-box: refusing to bind-mount symlinked .git path '${MOUNT_DIR}/.git' (pass --rw-git to skip .git overlay)." >&2
  exit 1
fi

ensure_docker() {
  if ! command -v docker >/dev/null 2>&1; then
    echo "agent-box: 'docker' CLI not found on PATH. Install OrbStack first." >&2
    exit 1
  fi
  if docker info >/dev/null 2>&1; then
    return 0
  fi
  if ! command -v orb >/dev/null 2>&1; then
    echo "agent-box: Docker daemon is not running and 'orb' CLI was not found. Start OrbStack or Docker and retry." >&2
    exit 1
  fi
  echo "agent-box: OrbStack is stopped — starting it..." >&2
  if ! orb start >/dev/null 2>&1; then
    echo "agent-box: failed to start OrbStack. Open OrbStack.app and check its status." >&2
    exit 1
  fi
  local _
  for _ in $(seq 1 20); do
    if docker info >/dev/null 2>&1; then
      echo "agent-box: OrbStack is ready." >&2
      return 0
    fi
    sleep 1
  done
  echo "agent-box: timed out waiting for Docker daemon after starting OrbStack." >&2
  exit 1
}

ensure_image() {
  if [[ "$FORCE_BUILD" -eq 1 ]]; then
    if [[ ! -f "${DOCKERFILE_DIR}/Dockerfile" ]]; then
      echo "agent-box: Dockerfile not found at ${DOCKERFILE_DIR}/Dockerfile" >&2
      exit 1
    fi
    echo "agent-box: building ${DEFAULT_IMAGE}..." >&2
    docker build -t "$DEFAULT_IMAGE" "$DOCKERFILE_DIR"
    return 0
  fi
  if docker image inspect "$IMAGE" >/dev/null 2>&1; then
    return 0
  fi
  if [[ "$IMAGE" == "$DEFAULT_IMAGE" && "$NO_BUILD" -eq 0 && -f "${DOCKERFILE_DIR}/Dockerfile" ]]; then
    echo "agent-box: ${DEFAULT_IMAGE} not found — building it once..." >&2
    docker build -t "$DEFAULT_IMAGE" "$DOCKERFILE_DIR"
    return 0
  fi
  echo "agent-box: image '${IMAGE}' not found locally (pass --build or pull it first)." >&2
  exit 1
}

ensure_docker
ensure_image

DOCKER_ARGS=(
  run --rm --init
  --user 1000:1000
  --network "$NET_MODE"
  --cap-drop=ALL
  --security-opt=no-new-privileges:true
  --read-only
  --tmpfs "/tmp:rw,exec,nosuid,nodev,size=1g,mode=1777"
  --tmpfs "/home/agent:rw,nosuid,nodev,size=512m,uid=1000,gid=1000,mode=0755"
  --pids-limit 256
  --memory "$MEMORY"
  --cpus "$CPUS"
  -e HOME=/home/agent
  -e UV_CACHE_DIR=/tmp/uv-cache
  -e UV_PROJECT_ENVIRONMENT=/tmp/uv-venv
  -e VIRTUAL_ENV=/tmp/uv-venv
  -e UV_PYTHON_PREFERENCE=only-system
  -v "${MOUNT_DIR}:/workspace"
  -w /workspace
)

if [[ "$NET_MODE" == "none" ]]; then
  DOCKER_ARGS+=(-e UV_OFFLINE=1)
fi

if [[ "$RW_GIT" -eq 0 && ! -L "${MOUNT_DIR}/.git" && -d "${MOUNT_DIR}/.git" ]]; then
  DOCKER_ARGS+=(-v "${MOUNT_DIR}/.git:/workspace/.git:ro")
elif [[ "$RW_GIT" -eq 0 && ! -L "${MOUNT_DIR}/.git" && -f "${MOUNT_DIR}/.git" ]]; then
  gitdir_line=""
  IFS= read -r gitdir_line < "${MOUNT_DIR}/.git" || true
  if [[ "$gitdir_line" == "gitdir: "* ]]; then
    raw_gitdir="${gitdir_line#gitdir: }"
    if [[ "$raw_gitdir" != /* ]]; then
      raw_gitdir="${MOUNT_DIR}/${raw_gitdir}"
    fi
    if [[ ! -L "$raw_gitdir" && -d "$raw_gitdir" ]]; then
      worktree_gitdir="$(cd -P "$raw_gitdir" && pwd -P)"
      common_gitdir="$worktree_gitdir"
      if [[ ! -L "${worktree_gitdir}/commondir" && -f "${worktree_gitdir}/commondir" ]]; then
        commondir_rel=""
        IFS= read -r commondir_rel < "${worktree_gitdir}/commondir" || true
        if [[ -n "$commondir_rel" ]]; then
          if [[ "$commondir_rel" != /* ]]; then
            commondir_cand="${worktree_gitdir}/${commondir_rel}"
          else
            commondir_cand="$commondir_rel"
          fi
          if [[ ! -L "$commondir_cand" && -d "$commondir_cand" ]]; then
            common_gitdir="$(cd -P "$commondir_cand" && pwd -P)"
          fi
        fi
      fi
      DOCKER_ARGS+=(-v "${common_gitdir}:${common_gitdir}:ro")
      if [[ "$worktree_gitdir" != "$common_gitdir" && "$worktree_gitdir" != "${common_gitdir}/"* ]]; then
        DOCKER_ARGS+=(-v "${worktree_gitdir}:${worktree_gitdir}:ro")
      fi
    fi
  fi
fi

if [[ ${#CMD[@]} -eq 0 ]]; then
  if [[ -t 0 && -t 1 ]]; then
    DOCKER_ARGS+=(-it)
  fi
  echo "agent-box: ${IMAGE} [network=${NET_MODE}, mount=${MOUNT_DIR}:/workspace]" >&2
  exec docker "${DOCKER_ARGS[@]}" "$IMAGE" sh -c 'command -v bash >/dev/null && exec bash || exec sh'
else
  if [[ -t 0 && -t 1 ]]; then
    DOCKER_ARGS+=(-it)
  fi
  exec docker "${DOCKER_ARGS[@]}" "$IMAGE" "${CMD[@]}"
fi
