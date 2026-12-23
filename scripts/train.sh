#!/usr/bin/env bash
# Run one training job on this node: SL + ML, until the ML finishes.
# Run it on every node with the SAME <context>; a fresh context per job.
#   scripts/train.sh <node-dir> <context>
# Optional env: ROUNDS (30), SYNC_EVERY (5), MERGE (mean), MIN_PEERS (all nodes),
#               USER_IMAGE (default from node.env).
source "$(dirname "$0")/common.sh"
[[ $# -eq 2 ]] || die "usage: $(basename "$0") <node-dir> <context>"
load_node "$1"
JOB_CONTEXT="$2"
[[ "$JOB_CONTEXT" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || die "context must match [A-Za-z0-9._-]{1,64}"
export JOB_CONTEXT MIN_PEERS="${MIN_PEERS:-$N_NODES}"
export JOB_DIR="$NODE_DIR/jobs/$JOB_CONTEXT"
[[ ! -e "$JOB_DIR/out/result.json" ]] || die "job $JOB_CONTEXT already ran here ($JOB_DIR). Use a new context."
sn_get /is_up | grep -q server-up || die "local SN is not up; run scripts/up.sh first"
mkdir -p "$JOB_DIR/fifo" "$JOB_DIR/sl-data" "$JOB_DIR/out"

echo "job ${JOB_CONTEXT} on ${NODE_NAME}: min_peers=${MIN_PEERS} merge=${MERGE} rounds=${ROUNDS}"
set +e
dc --env-file "$NODE_DIR/node.env" --profile job up --no-deps --exit-code-from ml sl ml
rc=$?
set -e
dc --env-file "$NODE_DIR/node.env" --profile job logs --no-color sl > "$JOB_DIR/sl.log" 2>&1 || true
dc --env-file "$NODE_DIR/node.env" --profile job rm -f -s sl ml >/dev/null 2>&1 || true
[[ $rc -eq 0 && -s "$JOB_DIR/out/result.json" ]] || die "job failed (exit $rc). SL log: $JOB_DIR/sl.log"
echo "result: $JOB_DIR/out/result.json"
# Every example writes its own checksum key (coef_checksum, weights_checksum), so print whichever is there.
python3 -c 'import json,sys
r=json.load(open(sys.argv[1]))
fmt=lambda m: {k: round(v,3) for k,v in (m or {}).items()}
print("  local only (before 1st merge):", fmt(r.get("local_only_after_first_block")))
print("  after swarm                   :", fmt(r.get("final_after_swarm")))
sums=" ".join(f"{k}: {v}" for k,v in r.items() if k.endswith("_checksum"))
print("  merges:", r.get("merges"), "", sums, " wall:", r.get("wall_seconds"), "s")' "$JOB_DIR/out/result.json"
