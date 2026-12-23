"""Kiểm tra offline: không gọi Docker, không mở mạng.

    python3 -B -m unittest discover -s tests -v
"""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("new_chain", ROOT / "new_chain.py")
nc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nc)


class Secp256k1(unittest.TestCase):
    def test_generator_point(self):
        # Private key 1 -> the curve generator G (SEC 2).
        self.assertEqual(nc.enode_id("00" * 31 + "01"),
                         "79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"
                         "483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8")

    def test_known_vector_2g(self):
        self.assertEqual(nc.enode_id("00" * 31 + "02"),
                         "c6047f9441ed7d6d3045406e95c07cd85c778e4b8cef3ca7abac09b95c709ee5"
                         "1ae168fea63dc339a3c58419466ceaeef7f632653266d0e1236431a950cfe52a")

    def test_rejects_out_of_range(self):
        with self.assertRaises(ValueError):
            nc.pubkey_from_privkey(0)


class Genesis(unittest.TestCase):
    A = "0xE8be9ded60ff2bc0fcd042b37e934bfab450a2dd"
    B = "0x760a83feca27b23559c3672606d8d6db1e05f958"

    def test_extradata_layout_sorted(self):
        x = nc.clique_extradata([self.A, self.B])
        body = x[2:]
        self.assertEqual(len(body), 2 * (32 + 2 * 20 + 65))
        self.assertEqual(body[64:104], self.B[2:].lower())   # sorted: 760a... first
        self.assertEqual(body[104:144], self.A[2:].lower())
        self.assertEqual(set(body[:64] + body[144:]), {"0"})

    def test_genesis_funds_signers(self):
        g = nc.genesis(1701, 3, [self.A, self.B])
        self.assertEqual(g["config"]["chainId"], 1701)
        self.assertEqual(g["config"]["clique"]["period"], 3)
        self.assertEqual(set(g["alloc"]), {self.A[2:].lower(), self.B[2:].lower()})

    def test_bad_address(self):
        with self.assertRaises(ValueError):
            nc.clique_extradata(["0x1234"])


class NodeSpec(unittest.TestCase):
    PORTS = {"p2p_port": 30303, "rpc_port": 8545, "authrpc_port": 8551, "sn_port": 30304, "sl_port": 30305}

    def test_parse(self):
        n = nc.parse_node("rpi5=192.168.1.10", 0, self.PORTS, False)
        self.assertEqual((n["name"], n["ip"], n["sn_port"]), ("rpi5", "192.168.1.10", 30304))

    def test_public_ip_rejected(self):
        with self.assertRaises(ValueError):
            nc.parse_node("a=8.8.8.8", 0, self.PORTS, False)

    def test_bad_name_rejected(self):
        with self.assertRaises(ValueError):
            nc.parse_node("Bad_Name=10.0.0.1", 0, self.PORTS, False)

    def test_offset_ports_do_not_collide(self):
        nodes = [nc.parse_node(f"n{i}=10.0.0.1", i, self.PORTS, True) for i in range(3)]
        ports = [n[k] for n in nodes for k in self.PORTS]
        self.assertEqual(len(ports), len(set(ports)))


class ComposeContract(unittest.TestCase):
    """Every variable compose.yaml needs is produced by new_chain.py or the scripts."""
    def test_variables_are_provided(self):
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        used = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", text))
        src = (ROOT / "new_chain.py").read_text(encoding="utf-8")
        node_env = set(re.findall(r'"([A-Z][A-Z0-9_]+)": ', src.split("env = {", 1)[1].split("}", 1)[0]))
        images = set(nc.read_env(ROOT / "images.env"))
        common = (ROOT / "scripts" / "common.sh").read_text(encoding="utf-8")
        from_scripts = {"NODE_DIR", "HOST_UID", "HOST_GID"} | set(re.findall(r"export ([A-Z_]+)=", common)) \
            | set(re.findall(r" ([A-Z_]+)=\"\$\{", common))
        missing = used - node_env - images - from_scripts
        self.assertFalse(missing, f"compose variables nobody sets: {sorted(missing)}")

    def test_images_pinned_by_digest(self):
        images = nc.read_env(ROOT / "images.env")
        self.assertEqual(set(images), {"GETH_IMAGE", "SN_IMAGE", "SL_IMAGE", "USER_IMAGE"})
        for k, v in images.items():
            self.assertRegex(v, r"^[a-z0-9./_-]+:[A-Za-z0-9._-]+@sha256:[0-9a-f]{64}$", k)

    def test_rpc_stays_on_loopback(self):
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("--http.addr=127.0.0.1", text)
        self.assertIn("--authrpc.addr=127.0.0.1", text)
        self.assertNotIn("0.0.0.0", text)

    def test_sentinel_contracts_persist(self):
        # Without a volume a restarted sentinel deploys new contracts and splits
        # the swarm across two blackboards.
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("/sn-data:/platform/swarm/SMLNODE", text)
        self.assertIn('mkdir -p "$NODE_DIR/sn-data"',
                      (ROOT / "scripts" / "up.sh").read_text(encoding="utf-8"))

    def test_geth_does_not_mine_before_peering(self):
        # Starting --mine before peers connect forks a fresh 2-signer Clique chain.
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        geth = text.split("\n  geth:\n", 1)[1].split("\n  miner-gate:\n", 1)[0]
        self.assertNotIn("- --mine\n", geth)
        self.assertIn("miner.start()", text)
        # only node 0 may seal block 1; others wait to receive it
        self.assertIn('if [ "$$IDX" = "0" ]; then minblk=0; else minblk=1; fi', text)
        self.assertIn("eth.blockNumber >= $$minblk", text)

    def test_hardening_applies_to_every_service(self):
        text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        services = text.split("\nservices:\n", 1)[1]
        names = re.findall(r"^  ([a-z][a-z0-9-]*):\n", services, re.M)
        self.assertEqual(set(names), {"geth-init", "geth", "miner-gate", "sn", "sl", "ml"})
        self.assertEqual(services.count("<<: *hardening"), len(names))
        for key in ("read_only: true", "cap_drop: [ALL]", "no-new-privileges:true"):
            self.assertIn(key, text)


class Files(unittest.TestCase):
    def test_shell_scripts_lf_and_strict(self):
        for p in (ROOT / "scripts").glob("*.sh"):
            data = p.read_bytes()
            self.assertNotIn(b"\r\n", data, p.name)
            if p.name != "common.sh":
                self.assertTrue(data.startswith(b"#!/usr/bin/env bash"), p.name)

    def test_markdown_links_resolve(self):
        files = [ROOT / "README.md", ROOT / "NOTICE.md", *sorted((ROOT / "docs").glob("*.md"))]
        self.assertGreater(len(files), 3)
        for md in files:
            text = md.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
                if not target.startswith(("http:", "https:", "mailto:")):
                    self.assertTrue((md.parent / target).exists(), f"{md.name}: {target}")

    def test_train_prints_result_of_every_example(self):
        import json, subprocess, sys, tempfile
        script = (ROOT / "scripts/train.sh").read_text(encoding="utf-8")
        code = re.search(r"python3 -c '(.*?)' \"\$JOB_DIR", script, re.S).group(1)
        base = {"final_after_swarm": {"accuracy": 0.91234}, "merges": 2, "wall_seconds": 3.5}
        cases = [("coef_checksum", {"accuracy": 0.5}), ("weights_checksum", {"accuracy": 0.5}),
                 ("weights_checksum", None)]     # None: fewer rounds than SYNC_EVERY
        for key, local in cases:
            with self.subTest(key=key, local=local), tempfile.TemporaryDirectory() as d:
                result = Path(d) / "result.json"
                result.write_text(json.dumps({**base, "local_only_after_first_block": local, key: -1.25}))
                run = subprocess.run([sys.executable, "-c", code, str(result)], capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn(f"{key}: -1.25", run.stdout)
                self.assertIn("0.912", run.stdout)

    def test_caller_env_wins_over_node_env(self):
        import shutil, subprocess, tempfile
        bash = shutil.which("bash")
        if not bash or not shutil.which("docker"):
            self.skipTest("needs bash and docker")
        with tempfile.TemporaryDirectory() as d:
            node = Path(d)
            for f in ("geth/genesis.json", "geth/nodekey", "geth/password.txt", "certs/sn/key.pem",
                      "certs/sl/key.pem", "certs/ca/capath/ca.pem", "geth/data/keystore/UTC--x"):
                (node / f).parent.mkdir(parents=True, exist_ok=True)
                (node / f).write_text("x")
            (node / "node.env").write_text("USER_IMAGE=from/node-env:1\nMERGE=median\nROUNDS=7\n")

            def run(env_extra):
                script = f'. "{(ROOT / "scripts/common.sh").as_posix()}"; load_node "{node.as_posix()}"; ' \
                         'echo "$USER_IMAGE $MERGE $ROUNDS $SYNC_EVERY"'
                import os
                env = {k: v for k, v in os.environ.items() if k not in
                       ("USER_IMAGE", "MERGE", "ROUNDS", "SYNC_EVERY", "MIN_PEERS")}
                env.update(env_extra)
                out = subprocess.run([bash, "-c", script], env=env, capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, out.stderr)
                return out.stdout.split()

            self.assertEqual(run({}), ["from/node-env:1", "median", "7", "5"])
            self.assertEqual(run({"USER_IMAGE": "my/img:2", "MERGE": "trimmed_mean", "ROUNDS": "99"}),
                             ["my/img:2", "trimmed_mean", "99", "5"])

    def test_no_coordinator_leftovers(self):
        # The repo describes one architecture: leader elected on chain, mTLS, no SWOP coordinator.
        text = "\n".join(p.read_text(encoding="utf-8") for p in
                         [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))])
        for stale in ("independent-sn", "independent-swop", "SWOP điều phối tập trung", "IUTFW"):
            self.assertNotIn(stale, text, stale)


if __name__ == "__main__":
    unittest.main()
