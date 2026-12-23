# Kiểm thử

## Kiểm tra offline

Không gọi Docker, không mở mạng, chạy trong vài giây. Cần Python 3.9 trở lên.

```bash
python3 -B -m unittest discover -s tests -v
for f in scripts/*.sh; do bash -n "$f"; done
```

Nhóm kiểm tra trong `tests/test_swarm.py`:

| Nhóm | Kiểm tra |
|---|---|
| Tạo khóa | Phép tính điểm trên secp256k1 (để suy ra enode từ nodekey), khớp vector đã biết, từ chối khóa ngoài miền |
| Chuỗi | `extradata` của genesis Clique đúng định dạng và sắp xếp, signer được cấp quỹ |
| Tham số | Tên nút và IP hợp lệ (từ chối IP công khai), các cổng không trùng khi dùng `--port-offset` |
| `compose.yaml` | Mọi biến đều có nguồn (`new_chain.py`, `images.env` hoặc scripts), image ghim theo digest |
| Bảo mật | RPC chỉ nghe loopback, hardening áp dụng cho từng dịch vụ (root chỉ đọc, bỏ capability, `no-new-privileges`) |
| Khởi động chuỗi | Geth không tự mining trước khi có peer. Chỉ nút 0 ký block 1. Contract của sentinel được lưu qua `sn-data` |
| Script | Không có CRLF, và mỗi script (trừ `common.sh`) bắt đầu bằng `#!/usr/bin/env bash`. `bash -n` đạt trong CI |
| Tài liệu | Mọi link tương đối trong `README.md`, `NOTICE.md` và `docs/*.md` trỏ tới file có thật. Tài liệu không còn nhắc kiến trúc điều phối tập trung cũ |

Kiểm tra `compose.yaml` hợp lệ (cần Docker Compose, không tạo container):

```bash
set -a; . images.env; set +a
NODE_NAME=ci NODE_DIR=/tmp/ci JOB_DIR=/tmp/ci/job JOB_CONTEXT=ci HOST_UID=1000 HOST_GID=1000 \
NODE_INDEX=0 NODE_IP=10.0.0.1 N_NODES=2 CHAIN_ID=1701 SIGNER=0x0000000000000000000000000000000000000001 \
BOOTNODES=enode://00@10.0.0.2:30303 P2P_PORT=30303 RPC_PORT=8545 AUTHRPC_PORT=8551 SN_PORT=30304 SL_PORT=30305 \
SENTINEL_IP=10.0.0.1 SENTINEL_PORT=30304 MIN_PEERS=2 MERGE=mean ROUNDS=30 SYNC_EVERY=5 \
docker compose -f compose.yaml --profile job config --quiet
```

GitHub Actions (`.github/workflows/ci.yml`) chạy ba bước trên mỗi push và pull request.

## Kiểm tra trên board

Các kiểm tra offline không chứng minh chuỗi ra block hay swarm hội tụ. Cần chạy thật:

1. `scripts/up.sh` trên mọi board, rồi `scripts/status.sh`. Cần thấy: block tăng, `peers` bằng số nút trừ 1,
   `signers` bằng số nút, SN `server-up`, và cùng địa chỉ contract trên mọi board.
2. `scripts/train.sh` trên mọi board với cùng context. Cần thấy: `coef_checksum` bằng nhau trên mọi nút.
3. Kiểm mTLS: từ một board, `curl` tới SN của board khác không có chứng chỉ phải lỗi (exit 56), và `curl` HTTP
   thường cũng lỗi (exit 52).
4. Đếm request trong `net/<nút>/jobs/<context>/sl.log`: phải có 0 request `http://`.

## Đo hiệu năng

Script đo (`fw.sh`, `mon.sh`) nằm ở [`PNg-HA/openswarm`](https://github.com/PNg-HA/openswarm/tree/main/bench).
Chúng chạy trên board, ghi CPU và RAM của từng container và của host mỗi giây. Kết quả: [kết quả](RESULTS.md).
