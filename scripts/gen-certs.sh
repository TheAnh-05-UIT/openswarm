#!/usr/bin/env bash
# Generate a swarm CA and one mTLS certificate per node for OpenSwarm.
#
# Every SN and SL presents a cert signed by this CA and checks its peer against it.
# Each cert's SAN must contain the host/IP peers dial:
#   SN cert: the address the SLs pass as --sn-ip
#   SL cert: the address it advertises as --host-ip (peers fetch models from it)
#
# Usage:
#   gen-certs.sh <out-dir> <name>=<san>[,<san>...] [<name>=<san>...]
# Example (two VPS, one SN + one SL each):
#   gen-certs.sh ./certs sn-A=10.20.30.134,osw-sn sl-A=10.20.30.134,sl-A \
#                        sn-B=10.20.30.85,osw-sn  sl-B=10.20.30.85,sl-B
#
# Output:
#   <out-dir>/ca/capath/ca.pem      -> mount as --capath (file or this directory)
#   <out-dir>/ca/ca-key.pem         -> keep offline; only needed to sign new nodes
#   <out-dir>/<name>/cert.pem, key.pem
set -euo pipefail

if [[ $# -lt 2 ]]; then
  sed -n '2,20p' "$0"; exit 1
fi
out="$1"; shift
days="${OPENSWARM_CERT_DAYS:-825}"

mkdir -p "$out/ca/capath"
umask 077
if [[ ! -f "$out/ca/ca-key.pem" ]]; then
  openssl ecparam -name prime256v1 -genkey -noout -out "$out/ca/ca-key.pem"
  openssl req -x509 -new -key "$out/ca/ca-key.pem" -sha256 -days "$days" \
    -subj "/CN=OpenSwarm CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -out "$out/ca/capath/ca.pem"
  echo "created CA: $out/ca/capath/ca.pem"
fi

for spec in "$@"; do
  name="${spec%%=*}"; sans="${spec#*=}"
  [[ "$name" != "$spec" && -n "$sans" ]] || { echo "bad arg: $spec (want name=san,...)" >&2; exit 1; }
  san_list=""
  IFS=',' read -ra items <<< "$sans"
  for s in "${items[@]}"; do
    if [[ "$s" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then san_list+="IP:$s,"; else san_list+="DNS:$s,"; fi
  done
  san_list="${san_list%,}"

  d="$out/$name"; mkdir -p "$d"
  openssl ecparam -name prime256v1 -genkey -noout -out "$d/key.pem"
  openssl req -new -key "$d/key.pem" -subj "/CN=$name" -out "$d/req.csr"
  ext="$(mktemp)"
  printf 'basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth,clientAuth\nsubjectAltName=%s\n' \
    "$san_list" > "$ext"
  openssl x509 -req -in "$d/req.csr" -CA "$out/ca/capath/ca.pem" -CAkey "$out/ca/ca-key.pem" \
    -CAserial "$out/ca/ca.srl" -CAcreateserial -sha256 -days "$days" -extfile "$ext" \
    -out "$d/cert.pem" 2>/dev/null
  rm -f "$d/req.csr" "$ext"
  chmod 644 "$d/cert.pem"
  echo "created $name: $d/cert.pem  SAN=$san_list"
done
chmod 644 "$out/ca/capath/ca.pem"
