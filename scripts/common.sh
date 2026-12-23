# Shared helpers for scripts/*.sh. Source it; do not run it.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Variables a caller may set on the command line. They win over node.env, which only supplies defaults.
OVERRIDABLE_VARS=(USER_IMAGE MERGE ROUNDS SYNC_EVERY MIN_PEERS JOB_CONTEXT JOB_DIR)
for _v in "${OVERRIDABLE_VARS[@]}"; do
  if [[ -n "${!_v+x}" ]]; then printf -v "_CALLER_$_v" '%s' "${!_v}"; fi
done
die() { echo "ERROR: $*" >&2; exit 1; }

# load_node <node-dir>: export node.env and the paths compose needs.
load_node() {
  [[ $# -ge 1 ]] || die "usage: $(basename "$0") <node-dir> ..."
  [[ -f "$1/node.env" ]] || die "$1/node.env not found (create it with new_chain.py)"
  NODE_DIR="$(cd "$1" && pwd)"
  set -a
  # shellcheck disable=SC1091
  . "$NODE_DIR/node.env"
  set +a
  local v c
  for v in "${OVERRIDABLE_VARS[@]}"; do
    c="_CALLER_$v"
    if [[ -n "${!c+x}" ]]; then export "$v=${!c}"; fi
  done
  export NODE_DIR HOST_UID="$(id -u)" HOST_GID="$(id -g)"
  for f in geth/genesis.json geth/nodekey geth/password.txt certs/sn/key.pem certs/sl/key.pem \
           certs/ca/capath/ca.pem; do
    [[ -r "$NODE_DIR/$f" ]] || die "$NODE_DIR/$f missing or not readable by $(id -un)"
  done
  ls "$NODE_DIR"/geth/data/keystore/UTC--* >/dev/null 2>&1 || die "no signer keystore in $NODE_DIR/geth/data/keystore"
  docker compose version >/dev/null 2>&1 || die "docker compose v2 is required"
}

# These defaults only fill variables compose requires; jobs override them.
export JOB_CONTEXT="${JOB_CONTEXT:-unset}" JOB_DIR="${JOB_DIR:-/nonexistent}"
export MIN_PEERS="${MIN_PEERS:-}" MERGE="${MERGE:-mean}" ROUNDS="${ROUNDS:-30}" SYNC_EVERY="${SYNC_EVERY:-5}"

dc() { docker compose -f "$ROOT_DIR/compose.yaml" "$@"; }

rpc() {  # rpc <method> [params-json]
  curl -s -m 3 -X POST -H 'Content-Type: application/json' \
    --data "{\"jsonrpc\":\"2.0\",\"method\":\"$1\",\"params\":${2:-[]},\"id\":1}" \
    "http://127.0.0.1:${RPC_PORT}"
}

sn_get() {  # sn_get <path>: mTLS GET to the local SN
  curl -s -m 5 --cacert "$NODE_DIR/certs/ca/capath/ca.pem" \
    --cert "$NODE_DIR/certs/sl/cert.pem" --key "$NODE_DIR/certs/sl/key.pem" \
    "https://${NODE_IP}:${SN_PORT}$1"
}
