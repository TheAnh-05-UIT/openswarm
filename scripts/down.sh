#!/usr/bin/env bash
# Stop this node's containers. Chain data, keys and job results stay in <node-dir>.
#   scripts/down.sh <node-dir>
source "$(dirname "$0")/common.sh"
load_node "$@"
export MIN_PEERS="${MIN_PEERS:-$N_NODES}"
dc --env-file "$NODE_DIR/node.env" --profile job down
echo "stopped ${NODE_NAME}. Data kept in ${NODE_DIR}."
