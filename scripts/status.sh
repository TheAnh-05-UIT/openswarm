#!/usr/bin/env bash
# Print chain and SN status for one node. Read-only.
#   scripts/status.sh <node-dir>
source "$(dirname "$0")/common.sh"
load_node "$@"
export MIN_PEERS="${MIN_PEERS:-$N_NODES}"

hexint() { python3 -c 'import json,sys
r=json.load(sys.stdin).get("result")
print(int(r,16) if isinstance(r,str) and r.startswith("0x") else r)' 2>/dev/null || echo "?"; }

echo "node      : ${NODE_NAME} (index ${NODE_INDEX}, ${NODE_IP})"
echo "block     : $(rpc eth_blockNumber | hexint)"
echo "peers     : $(rpc net_peerCount | hexint)   (expected $((N_NODES - 1)))"
echo "mining    : $(rpc eth_mining | hexint)"
echo "signers   : $(rpc clique_getSigners '["latest"]' | python3 -c 'import json,sys;print(len(json.load(sys.stdin)["result"]))' 2>/dev/null || echo '?')"
echo "SN        : $(sn_get /is_up | python3 -c 'import json,sys;print({i["key"]:i["value"] for i in json.load(sys.stdin)["result"]}.get("status"))' 2>/dev/null || echo 'not reachable')"
echo "contracts : $(sn_get /bc_info | python3 -c 'import json,sys;d={i["key"]:i["value"] for i in json.load(sys.stdin)["result"]};print(d.get("contract_swarm_blackboard","?"))' 2>/dev/null || echo '?')"
dc --env-file "$NODE_DIR/node.env" ps --format 'table {{.Service}}\t{{.Status}}'
