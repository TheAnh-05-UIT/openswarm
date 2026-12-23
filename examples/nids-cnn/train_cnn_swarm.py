"""Train the NIDS Flow CNN across swarm nodes with OpenSwarm.

The model, input contract and Adam training step come from nids-ml-pipeline
(`nids_ml.models.flow_cnn`: 2,241 parameters, input 20 packets x 11 features, sigmoid output).
The swarm part is `openswarm.tf.SwarmCallback`; this script only decides when to merge.

Data: by default each node generates a deterministic *synthetic* flow set with a skewed label mix
(node 0 sees mostly benign flows, node 1 mostly DDoS). That is a stand-in so the pipeline can be run
and tested anywhere; it says nothing about detection quality on real traffic. To train on real
flows, replace `load_local_data()` with a reader that returns float32 `(N, 20, 11, 1)` features in
[0, 1] and float32 `(N, 1)` labels in {0, 1}, e.g. built on `nids_ml.storage.hdf5.iter_batches`.

Environment (set by compose.yaml / train.sh unless noted):
  NODE_INDEX, N_NODES   which shard, how many nodes
  MIN_PEERS, MERGE      swarm quorum and merge method
  ROUNDS                local passes over the shard      (default 30)
  SYNC_EVERY            passes between merges            (default 5)
  OUT                   result JSON path                 (default /out/result.json)
  SAMPLES (1200)        flows per node, BATCH (64), SEED (42)    optional
  SWARM_LOOPBACK=1      train locally, no swarm
"""
import json
import os
import time

import numpy as np

from nids_ml.models.flow_cnn import backend, build_model, configuration, predict_flow, train_step
from openswarm.tf import SwarmCallback

NODE = int(os.environ.get("NODE_INDEX", "0"))
N_NODES = int(os.environ.get("N_NODES", "2"))
MIN_PEERS = int(os.environ.get("MIN_PEERS", str(N_NODES)))
MERGE = os.environ.get("MERGE", "mean")
ROUNDS = int(os.environ.get("ROUNDS", "30"))
SYNC_EVERY = int(os.environ.get("SYNC_EVERY", "5"))
OUT = os.environ.get("OUT", "/out/result.json")
SAMPLES = int(os.environ.get("SAMPLES", "1200"))
BATCH = int(os.environ.get("BATCH", "64"))
SEED = int(os.environ.get("SEED", "42"))
SHAPE = (20, 11, 1)


def flows(rng, n, attack_share):
    """Synthetic flows in [0, 1]. DDoS flows: more packets per window, short and uniform."""
    y = (rng.random(n) < attack_share).astype("float32").reshape(-1, 1)
    x = rng.uniform(0.0, 0.5, (n, *SHAPE)).astype("float32")
    pattern = np.zeros(SHAPE, dtype="float32")
    pattern[:, [1, 5, 8], :] = 0.35          # packet length, TCP length, window size
    pattern[:10, [2, 7], :] = 0.25           # protocol and TCP flags in the first half of the window
    x += y.reshape(-1, 1, 1, 1) * pattern
    return np.clip(x, 0.0, 1.0), y


def load_local_data():
    """This node's training flows. Node k keeps a skewed label mix (see module docstring)."""
    share = [0.15, 0.85] + [0.5] * max(0, N_NODES - 2)
    return flows(np.random.default_rng(SEED + 1000 + NODE), SAMPLES, share[NODE % len(share)])


def eval_data():
    """Same balanced held-out flows on every node, so accuracy is comparable across nodes."""
    return flows(np.random.default_rng(SEED + 7), 800, 0.5)


def metrics(model, config, x, y):
    p = np.concatenate([predict_flow(model, x[i:i + 128], config) for i in range(0, len(x), 128)])
    eps = 1e-7
    loss = float(-np.mean(y * np.log(p + eps) + (1 - y) * np.log(1 - p + eps)))
    return {"loss": round(loss, 4), "accuracy": round(float(((p > 0.5) == (y > 0.5)).mean()), 4)}


def main():
    backend()                                   # fails early if TF / numpy are not the validated versions
    config = configuration(seed=SEED)           # same seed on every node = same initial weights
    model = build_model(config)
    x, y = load_local_data()
    xe, ye = eval_data()
    swarm = SwarmCallback(syncFrequency=SYNC_EVERY, minPeers=MIN_PEERS, model=model,
                          adsValData=(xe, ye), adsValBatchSize=128, mergeMethod=MERGE, nodeWeightage=1)
    rng = np.random.default_rng(SEED + NODE)
    t0 = time.time()
    local_only, merges = None, 0
    swarm.on_train_begin()
    for r in range(1, ROUNDS + 1):
        order = rng.permutation(len(x))
        for i in range(0, len(order) - BATCH + 1, BATCH):
            b = order[i:i + BATCH]
            train_step(model, x[b], y[b], config)
        if r == SYNC_EVERY:
            local_only = metrics(model, config, xe, ye)         # before any merge
        if r % SYNC_EVERY == 0 and r < ROUNDS and not swarm.loopback:
            swarm.sync()                                        # merge now; model holds the merged weights
            merges += 1
            print(f"[node {NODE}] pass {r}: merged, eval {metrics(model, config, xe, ye)}", flush=True)
    swarm.on_train_end()                                        # final merge (checkinModelOnTrainEnd=snapshot)
    final = metrics(model, config, xe, ye)
    merges += 0 if swarm.loopback else 1
    result = {
        "node": NODE, "train_flows": int(len(x)), "attack_share": round(float(y.mean()), 3),
        "local_only_after_first_block": local_only, "final_after_swarm": final,
        "merges": merges, "wall_seconds": round(time.time() - t0, 2),
        "weights_checksum": float(np.round(sum(float(w.sum()) for w in model.get_weights()), 6)),
        "data": "synthetic",
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(result, f, indent=2)
    print("RESULT", json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
