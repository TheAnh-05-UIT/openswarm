"""Tạo bộ cấu hình cho một mạng OpenSwarm mới.

Chạy một lần trên máy của người vận hành. Với mỗi nút, script tạo:

  <out>/<name>/geth/       keystore của tài khoản signer, password.txt, nodekey, genesis.json
  <out>/<name>/certs/      chứng chỉ mTLS của SN và SL, và CA (chỉ phần công khai)
  <out>/<name>/node.env    biến môi trường cho compose.yaml

và <out>/ca-key.pem: khóa riêng của CA. Giữ file này trên máy vận hành.

Mọi nút đều là signer Clique. Clique cần quá nửa số signer trực tuyến:
2 nút không chịu được nút nào hỏng, 3 nút chịu được 1.

Ví dụ:
  python3 new_chain.py --out ./net \\
      rpi5=192.168.1.10 opi5=192.168.1.11

Cần: Python 3.9+, openssl, Docker (để chạy `geth account new`).
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_IMAGES = HERE / "images.env"

# secp256k1, dùng để suy ra enode (public key) từ nodekey. Không cần keccak.
_P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
      0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,30}$")


def _point_add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % _P == 0:
        return None
    if a == b:
        m = 3 * a[0] * a[0] * pow(2 * a[1], -1, _P)
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], -1, _P)
    m %= _P
    x = (m * m - a[0] - b[0]) % _P
    return x, (m * (a[0] - x) - a[1]) % _P


def pubkey_from_privkey(priv: int):
    if not 1 <= priv < _N:
        raise ValueError("private key out of range")
    result, addend = None, _G
    while priv:
        if priv & 1:
            result = _point_add(result, addend)
        addend = _point_add(addend, addend)
        priv >>= 1
    return result


def enode_id(nodekey_hex: str) -> str:
    """128 ký tự hex: X||Y của public key, đúng định dạng enode của geth."""
    x, y = pubkey_from_privkey(int(nodekey_hex, 16))
    return f"{x:064x}{y:064x}"


def clique_extradata(signers) -> str:
    """32 byte vanity + địa chỉ các signer (đã sắp xếp) + 65 byte chữ ký rỗng."""
    addrs = sorted(a.lower().removeprefix("0x") for a in signers)
    for a in addrs:
        if not re.fullmatch(r"[0-9a-f]{40}", a):
            raise ValueError(f"bad signer address: {a}")
    return "0x" + "00" * 32 + "".join(addrs) + "00" * 65


def genesis(chain_id: int, period: int, signers) -> dict:
    return {
        "config": {
            "chainId": chain_id, "homesteadBlock": 0, "eip150Block": 0, "eip155Block": 0,
            "eip158Block": 0, "byzantiumBlock": 0, "constantinopleBlock": 0,
            "petersburgBlock": 0, "istanbulBlock": 0, "berlinBlock": 0,
            "clique": {"period": period, "epoch": 30000},
        },
        "difficulty": "1",
        "gasLimit": "0x1C9C380",
        "extradata": clique_extradata(signers),
        "alloc": {a.lower().removeprefix("0x"): {"balance": "0x" + "f" * 30} for a in signers},
    }


def parse_node(spec: str, index: int, base_ports: dict, offset: bool) -> dict:
    """``name=ip`` → thông tin nút. ``offset`` cộng ``index`` vào các cổng,
    dùng khi chạy nhiều nút trên cùng một máy để thử nghiệm."""
    name, sep, ip = spec.partition("=")
    if not sep or not NAME_RE.fullmatch(name):
        raise ValueError(f"bad node spec {spec!r}: want name=ipv4, name = [a-z0-9-]")
    addr = ipaddress.IPv4Address(ip)
    if not (addr.is_private or addr.is_loopback):
        raise ValueError(f"{name}: {ip} is not a private IPv4 address")
    d = 10 * index if offset else 0
    return {"name": name, "index": index, "ip": ip,
            **{k: v + d for k, v in base_ports.items()}}


def read_env(path: Path) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            k, _, v = line.partition("=")
            out[k.strip()] = v.strip()
    return out


def geth_account_new(geth_image: str, geth_dir: Path) -> str:
    """Tạo tài khoản signer bằng chính image geth của mạng; trả về địa chỉ."""
    user = [] if not hasattr(os, "getuid") else ["--user", f"{os.getuid()}:{os.getgid()}"]
    # Ask for the host's own platform: a locally cached image of another
    # architecture (e.g. after an emulated test run) would otherwise be reused.
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(
        platform.machine().lower())
    plat = ["--platform", f"linux/{arch}"] if arch else []
    cmd = ["docker", "run", "--rm", "--network", "none", *user, *plat,
           "-v", f"{geth_dir.resolve()}:/g", geth_image,
           "account", "new", "--datadir", "/g/data", "--password", "/g/password.txt"]
    out = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
    m = re.search(r"0x[0-9a-fA-F]{40}", out)
    if not m:
        raise RuntimeError(f"cannot read address from geth output:\n{out}")
    return m.group(0).lower()


def gen_certs(out: Path, nodes) -> None:
    script = HERE / "scripts" / "gen-certs.sh"
    specs = []
    for n in nodes:
        specs += [f"{n['name']}-sn={n['ip']}", f"{n['name']}-sl={n['ip']}"]
    subprocess.run(["bash", str(script), str(out / "pki"), *specs], check=True)


def build(args) -> None:
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        sys.exit(f"ERROR: {out} is not empty. Use a new directory for a new chain.")
    images = read_env(Path(args.images))
    base_ports = {"p2p_port": args.p2p_port, "rpc_port": args.rpc_port, "authrpc_port": args.authrpc_port,
                  "sn_port": args.sn_port, "sl_port": args.sl_port}
    nodes = [parse_node(s, i, base_ports, args.port_offset) for i, s in enumerate(args.nodes)]
    if len({n["name"] for n in nodes}) != len(nodes):
        sys.exit("ERROR: node names must be unique")
    if not args.port_offset and len({n["ip"] for n in nodes}) != len(nodes):
        sys.exit("ERROR: two nodes share an IP. Use --port-offset to run them on one host.")
    if len(nodes) < 2:
        sys.exit("ERROR: need at least 2 nodes")

    out.mkdir(parents=True, exist_ok=True)
    for n in nodes:
        g = out / n["name"] / "geth"
        g.mkdir(parents=True)
        (g / "password.txt").write_text(secrets.token_urlsafe(24) + "\n", encoding="ascii")
        key = secrets.token_hex(32)
        while not 1 <= int(key, 16) < _N:
            key = secrets.token_hex(32)
        (g / "nodekey").write_text(key, encoding="ascii")
        n["enode"] = enode_id(key)
        n["signer"] = geth_account_new(images["GETH_IMAGE"], g)
        print(f"{n['name']}: signer {n['signer']}")

    gen = genesis(args.chain_id, args.period, [n["signer"] for n in nodes])
    gen_certs(out, nodes)
    sentinel = nodes[0]
    for n in nodes:
        nd = out / n["name"]
        (nd / "geth" / "genesis.json").write_text(json.dumps(gen, indent=2) + "\n", encoding="utf-8")
        certs = nd / "certs"
        (certs / "ca").mkdir(parents=True)
        shutil.copytree(out / "pki" / "ca" / "capath", certs / "ca" / "capath")
        shutil.copytree(out / "pki" / f"{n['name']}-sn", certs / "sn")
        shutil.copytree(out / "pki" / f"{n['name']}-sl", certs / "sl")
        bootnodes = ",".join(f"enode://{p['enode']}@{p['ip']}:{p['p2p_port']}"
                             for p in nodes if p is not n)
        env = {
            "NODE_NAME": n["name"], "NODE_INDEX": n["index"], "NODE_IP": n["ip"],
            "N_NODES": len(nodes),
            "CHAIN_ID": args.chain_id, "SIGNER": n["signer"], "BOOTNODES": bootnodes,
            "P2P_PORT": n["p2p_port"], "RPC_PORT": n["rpc_port"], "AUTHRPC_PORT": n["authrpc_port"],
            "SN_PORT": n["sn_port"], "SL_PORT": n["sl_port"],
            "SENTINEL_IP": sentinel["ip"], "SENTINEL_PORT": sentinel["sn_port"],
            **images,
        }
        lines = [f"# OpenSwarm node {n['name']} (generated by new_chain.py)"]
        lines += [f"{k}={v}" for k, v in env.items()]
        (nd / "node.env").write_text("\n".join(lines) + "\n", encoding="utf-8")
    # Khóa CA ra ngoài các thư mục nút, để không bị chép nhầm sang máy khác.
    shutil.move(str(out / "pki" / "ca" / "ca-key.pem"), str(out / "ca-key.pem"))
    shutil.rmtree(out / "pki")
    for p in out.rglob("*"):
        if p.is_file() and (p.name in ("key.pem", "password.txt", "nodekey", "ca-key.pem")
                            or "keystore" in p.parts):
            os.chmod(p, 0o600)
    print(f"\nDone. Copy {out}/<name>/ to each host. Keep {out}/ca-key.pem on this machine.")
    if len(nodes) == 2:
        print("NOTE: with 2 signers the chain stops while either node is down. Use 3 nodes "
              "to tolerate one failure.")


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True, help="thư mục kết quả (phải rỗng)")
    p.add_argument("--chain-id", type=int, default=1701)
    p.add_argument("--period", type=int, default=3, help="giây giữa hai block")
    p.add_argument("--images", default=str(DEFAULT_IMAGES), help="file image đã ghim digest")
    p.add_argument("--p2p-port", type=int, default=30303)
    p.add_argument("--rpc-port", type=int, default=8545)
    p.add_argument("--authrpc-port", type=int, default=8551, help="cổng Engine API của geth (chỉ loopback)")
    p.add_argument("--sn-port", type=int, default=30304)
    p.add_argument("--sl-port", type=int, default=30305)
    p.add_argument("--port-offset", action="store_true",
                   help="cộng 10 x chỉ số nút vào các cổng (chạy thử nhiều nút trên một máy)")
    p.add_argument("nodes", nargs="+", metavar="name=ip", help="nút đầu tiên là sentinel")
    build(p.parse_args(argv))


if __name__ == "__main__":
    main()
