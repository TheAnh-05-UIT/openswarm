#!/usr/bin/env bash
# Start geth + SN for one node and wait until the SN answers over mTLS.
#   scripts/up.sh <node-dir>
source "$(dirname "$0")/common.sh"
load_node "$@"
export MIN_PEERS="${MIN_PEERS:-$N_NODES}"

mkdir -p "$NODE_DIR/sn-data"   # owned by this user, so the non-root SN can write it
dc --env-file "$NODE_DIR/node.env" up -d geth miner-gate sn
need=$(( N_NODES / 2 + 1 ))
echo "waiting for SN ${NODE_NAME} at https://${NODE_IP}:${SN_PORT} ..."
echo "(the chain only produces blocks while ${need} of ${N_NODES} signers are online:"
echo " run up.sh on the other nodes now, in parallel)"
for _ in $(seq 1 120); do
  if sn_get /is_up | grep -q server-up; then
    echo "SN ${NODE_NAME} is up."
    "$ROOT_DIR/scripts/status.sh" "$NODE_DIR"
    exit 0
  fi
  sleep 5
done
dc --env-file "$NODE_DIR/node.env" logs --tail 40 geth sn >&2
die "SN did not come up within 10 minutes. A non-sentinel SN waits for the sentinel; start node 0 too."
