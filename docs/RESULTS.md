# Kết quả đã đo

Mọi số liệu dưới đây lấy từ các lần chạy thật. Số đo thô và script nằm trong
[`PNg-HA/openswarm`](https://github.com/PNg-HA/openswarm) (thư mục `bench/`) và
[`PNg-HA/openswarm-vfl`](https://github.com/PNg-HA/openswarm-vfl) (thư mục `results/`).

## Hai Orange Pi 5 Pro (2026-12-22)

`oran51` (Ubuntu 22.04) và `oran52` (Ubuntu 24.04): arm64, 8 nhân, 16 GB, cùng LAN `192.168.50.0/24`. Image v0.2.2,
chuỗi mới tạo bằng `new_chain.py`. Ví dụ digits, `ROUNDS=30`, `SYNC_EVERY=5`, 6 lần merge.

| Bước | Thời gian |
|---|---|
| `up.sh` chạy song song trên 2 board: geth peer, ra block, sentinel deploy contract, cả 2 SN trả lời qua mTLS | 57 s |
| `train.sh` chạy song song | 100 s (ML 91 s) |

| | oran51 (chủ yếu chữ số 0–4) | oran52 (chủ yếu chữ số 5–9) |
|---|---|---|
| Chỉ cục bộ, chữ số 0–4 | 0.982 | 0.649 |
| Chỉ cục bộ, chữ số 5–9 | 0.572 | 0.967 |
| Sau swarm, tất cả chữ số | 0.900 | 0.900 |
| `coef_checksum` | -9.91363234 | -9.91363234 |

- Mỗi nút giỏi ở nhóm chữ số mà dữ liệu của nó có nhiều, và kém ở nhóm kia. Sau swarm cả hai đạt 0.900 và giữ
  cùng một mô hình. Kiến thức đã đi từ nút này sang nút kia mà không chuyển dữ liệu.
- Log SL mỗi board có 0 request `http://` và khoảng 200 request `https://` tới SN của chính nó (cổng 30304) và
  tới SL của board kia (cổng 30305).
- Từ oran52, SN của oran51 từ chối client không có chứng chỉ (curl exit 56) và HTTP thường (curl exit 52).
- Lần chạy này dùng image trước v0.3.1, khi SL tính trọng số 1.0 cho follower còn leader dùng `nodeWeightage` (khoảng
  64) của chính nó, nên phép tổng hợp thiên về phần của leader trong mỗi vòng. Từ v0.3.1 SL đọc trọng số thật của
  mọi nút ([phép tổng hợp](ARCHITECTURE.md#phép-tổng-hợp)), nên số liệu này không còn mô tả cách tổng hợp hiện tại.

## Giả lập QEMU

2 nút `linux/arm64` trên một máy (WSL2, x86-64), image v0.2.2, cùng cấu hình digits.

| | Nút 0 (chủ yếu chữ số 0–4) | Nút 1 (chủ yếu chữ số 5–9) |
|---|---|---|
| Chỉ cục bộ, chữ số 0–4 | 0.982 | 0.649 |
| Chỉ cục bộ, chữ số 5–9 | 0.572 | 0.967 |
| Sau swarm, chữ số 0–4 | 0.985 | 0.985 |
| Sau swarm, chữ số 5–9 | 0.836 | 0.836 |
| Sau swarm, tất cả chữ số | 0.911 | 0.911 |
| `coef_checksum` | -6.81352767 | -6.81352767 |
| Số lần merge | 6 | 6 |

- Trong lần chạy này SL của nút 1 enroll trước, nên SN gán cho nó index 0 và nút 0 tự dùng index 1.
- Restart SN của sentinel giữ nguyên địa chỉ contract.
- Thời gian dưới QEMU chậm hơn nhiều so với board thật. Không dùng làm số đo hiệu năng.

## Chạy lại toàn bộ luồng sau khi tái cấu trúc repo (2026-12-23)

Sau khi đưa `ledger/` lên gốc repo, mình chạy lại `new_chain.py`, `up.sh`, `status.sh`, `train.sh` và `down.sh` từ
cây thư mục mới. Môi trường: WSL2 amd64, 2 nút trên một máy (`--port-offset`), image v0.3.0 amd64, digits,
`ROUNDS=10`, `SYNC_EVERY=5`. Mọi bước chạy được. Không chạy trên board arm64.

| | Nút a (leader sync 0) | Nút b (leader sync 1) |
|---|---|---|
| Cục bộ, tất cả chữ số | 0.778 | 0.807 |
| Cục bộ, chữ số 0–4 / 5–9 | 0.982 / 0.572 | 0.649 / 0.967 |
| Sau swarm, tất cả chữ số | 0.809 | 0.809 |
| Sau swarm, chữ số 0–4 / 5–9 | 0.653 / 0.967 | 0.653 / 0.967 |
| `coef_checksum` | -1.23302511 | -1.23302511 |
| Số lần merge, thời gian | 2, 31.7 s | 2, 31.8 s |
| Request `http://` / `https://` trong log SL | 0 / 64 | 0 / 70 |

- `status.sh` trên cả hai nút: block tăng, `peers` 1/1, 2 signer, SN `server-up`, **cùng địa chỉ contract**.
- Hai nút giữ cùng một mô hình. Leader luân phiên: nút a ở sync 0, nút b ở sync 1.
- **Với image v0.3.0 (trước bản sửa), mô hình chung gần như là mô hình của leader cuối.** Nút b làm leader ở lần tổng hợp cuối, và kết quả chung
  (0.653 / 0.967) gần trùng mô hình cục bộ của b (0.649 / 0.967). Nút a mất khả năng ở chữ số 0–4 (0.982 → 0.653).
  Đây là hệ quả của [trọng số trong tổng hợp](ARCHITECTURE.md#phép-tổng-hợp): digits đặt `nodeWeightage` khoảng
  64, leader dùng giá trị đó cho mình và 1.0 cho follower. Đã đọc ra từ mã trước khi đo, và lần chạy này khớp.
- Vì vậy kết quả 0.900 trên hai Orange Pi (30 vòng, 6 lần merge, leader đổi qua nhiều lần) khác với kết quả này:
  nhiều lần tổng hợp với leader luân phiên pha trộn dần hai mô hình, còn job ngắn thì không.
- Đã sửa trong v0.3.1: SL đọc trọng số của từng nút từ contract phiên bản 2 (xem phần v0.3.1 ở cuối: chưa đo lại trên board). Với chuỗi cũ, đặt `nodeWeightage=1` trên mọi nút để `mean` là trung bình đều.
- File kết quả của hai nút: `docs/evidence/result-a.json` và `result-b.json`.

## Image v0.3.0 so với v0.2.2 trên Orange Pi 5 Pro và Raspberry Pi 5 (2026-12-23)

Job nhỏ nhất: digits, 2 nút trên một board, 4 vòng, SN dùng ledger bộ nhớ. Hardening giống `compose.yaml`: root chỉ
đọc, `--cap-drop ALL`, giới hạn RAM SN 512 MB, SL 1 GB, ML 2 GB. Metric lấy mỗi giây (`bench/mon.sh`).
Orange Pi 5 Pro dùng eMMC. Raspberry Pi 5 dùng thẻ microSD.

| | oran51 v0.2.2 | oran51 v0.3.0 | rpi5 v0.2.2 | rpi5 v0.3.0 |
|---|---|---|---|---|
| Import của SN khi khởi động (s, 3 lần) | 3.21–3.28 | 3.29–3.64 | 8.34–11.26 | 4.48–5.50 |
| Import của ML (s) | 3.11–3.35 | 2.80–2.89 | 7.37–10.47 | 4.08–4.85 |
| Cả job (s) | 9.47 | 9.80 | 18.96 | 15.12 |
| Accuracy cuối, cả 2 nút | 0.9185 | 0.9185 | 0.9185 | 0.9185 |
| `coef_checksum` | -0.03607117 | -0.03607117 | -0.03607117 | -0.03607117 |
| RAM đỉnh SN / SL / ML (MB) | 37 / 26 / 83 | 43 / 26 / 83 | 42 / 26 / 82 | 42 / 26 / 82 |

- Kết quả huấn luyện giống hệt giữa hai phiên bản. RAM không đổi.
- Raspberry Pi 5 (microSD) được lợi nhiều nhất: import nhanh khoảng 2 lần, cả job ngắn hơn 20%. Orange Pi 5 Pro
  (eMMC) gần như không đổi.
- Tải về mỗi nút (SN + SL + ML, lớp chung tính một lần): **180 MB → 125 MB** trên arm64.
- Dung lượng trên đĩa đo trên rpi5: lớp base dùng chung 254 MB, SN thêm 105 MB, SL thêm 0, user-sklearn thêm 218 MB.

## Ba Orange Pi 5, học dọc theo modal (2026-12-23)

Cùng chuỗi, SN, mTLS và cơ chế bầu leader, nhưng mỗi board giữ một modal (ảnh, âm thanh, chữ) của cùng các
mẫu và không có gì để lấy trung bình. Xem [`openswarm-vfl`](https://github.com/PNg-HA/openswarm-vfl).

| Đo | Kết quả |
|---|---|
| Chuỗi 3 signer lên | 251 s. Một board kẹt ở block 0, `miner-gate` dial lại và gỡ được |
| Leader | Xoay vòng đủ 3 board trong 20 vòng, không có sự kiện leader hỏng |
| Một vòng | Trung vị 76 s: 58.8 s huấn luyện, 16.5 s phối hợp qua chuỗi (block 3 s) |
| Kết quả | Loss từng bước trùng bit-for-bit với huấn luyện tập trung. Exact match 1.00 trên 100 mẫu |

## Chưa đo

- Tắt leader giữa vòng trên board (xem [khi leader hỏng](ARCHITECTURE.md#khi-leader-hỏng)).
- Job nhiều vòng trên ba board với job scikit-learn. Mới đo hai board.
- Luồng mới trên board arm64 sau khi đưa các file lên gốc repo. Mới chạy trên WSL amd64.
- Hiệu năng của `han-user-hf` trên arm64. Đã chạy trên amd64.
- Chuỗi chạy liên tục nhiều ngày.

## v0.3.1: sửa bầu lại leader và trọng số (2026-12-23)

Phạm vi kiểm chứng của bản sửa này, nói rõ cái gì đã chạy và cái gì chưa.

| Kiểm tra | Môi trường | Kết quả |
|---|---|---|
| Máy trạng thái bộ nhớ, router HTTP, SL (leader thay, follower đổi leader, trọng số) | unit test | api 34 pass, sl 23 pass, merge 21 pass |
| Contract `SwarmBlackboard` v2 trên chuỗi EVM thật | `anvil`, `OPENSWARM_TEST_RPC` | 7/7 pass. Trên artifact v1, `clearAdmin` giữ nguyên admin `n0` (tái hiện lỗi cũ) |
| Adapter TensorFlow | Keras 3 (TF 2.20) và Keras 2 (TF 2.15.1) | 13/13 pass. Keras 3 cần khóa trọng số theo vị trí và `self._net` |
| NIDS CNN, 1 nút, `SWARM_LOOPBACK=1`, root chỉ đọc, không mạng | image `han-user-nids`, amd64 | 6 vòng, loss 0.986 → 0.619. Shard lệch nhãn nên accuracy 0.48, đúng dự kiến |

**Chưa đo:** chạy trên board arm64 với chuỗi mới (contract v2), tắt leader giữa vòng trên board, và NIDS CNN qua
swarm hai nút. Các phép thử này cần chuỗi mới vì chuỗi cũ giữ contract v1. Số đo ở các phần trên của tài liệu này
vẫn là của image cũ.
