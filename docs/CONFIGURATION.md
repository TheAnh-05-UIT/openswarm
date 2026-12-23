# Cấu hình

Có hai tầng: `node.env` (do `new_chain.py` sinh, cho từng nút) và biến môi trường khi chạy `train.sh` (cho từng
job).

## `net/<nút>/node.env`

| Biến | Ví dụ | Ý nghĩa |
|---|---|---|
| `NODE_NAME`, `NODE_INDEX`, `NODE_IP` | `opi5`, `1`, `192.168.1.11` | Tên, thứ tự (0 là sentinel) và IP của nút |
| `N_NODES` | `3` | Số nút trong mạng |
| `CHAIN_ID` | `1701` | Chain ID của chuỗi riêng (`--chain-id`) |
| `SIGNER` | `0x…` | Địa chỉ tài khoản signer của nút |
| `BOOTNODES` | `enode://…@ip:30303,…` | Các nút khác, để geth tìm peer |
| `P2P_PORT`, `RPC_PORT`, `AUTHRPC_PORT` | 30303, 8545, 8551 | Cổng của geth. RPC và Engine chỉ nghe `127.0.0.1` |
| `SN_PORT`, `SL_PORT` | 30304, 30305 | Cổng HTTPS của SN và SL |
| `SENTINEL_IP`, `SENTINEL_PORT` | IP và `SN_PORT` của nút 0 | Nơi SN không sentinel lấy địa chỉ contract |
| `GETH_IMAGE`, `SN_IMAGE`, `SL_IMAGE`, `USER_IMAGE` | `…@sha256:…` | Image, chép từ `images.env` |

Muốn đổi image cho một chuỗi đã tạo, sửa các dòng `*_IMAGE` trong `node.env` của từng nút. Muốn đổi cho chuỗi
mới, sửa `images.env` trước khi chạy `new_chain.py`. Test kiểm tra mọi image đều ghim theo digest.

### Tùy chọn của `new_chain.py`

| Cờ | Mặc định | Ý nghĩa |
|---|---|---|
| `--out` | bắt buộc | Thư mục kết quả, phải rỗng |
| `--chain-id` | 1701 | Chain ID |
| `--period` | 3 | Giây giữa hai block. Nhỏ hơn thì phối hợp nhanh hơn, nhưng tốn CPU hơn |
| `--images` | `images.env` | File image đã ghim |
| `--p2p-port`, `--rpc-port`, `--authrpc-port`, `--sn-port`, `--sl-port` | 30303, 8545, 8551, 30304, 30305 | Cổng cơ sở |
| `--port-offset` | tắt | Cộng `10 × chỉ số` vào các cổng, để chạy nhiều nút trên một máy |
| `name=ip …` | bắt buộc | Các nút. Tên: chữ thường, số, gạch ngang. Nút đầu là sentinel. IP phải là địa chỉ riêng |

## Biến môi trường của `train.sh`

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `ROUNDS` | 30 | Số lượt huấn luyện cục bộ (ví dụ digits) |
| `SYNC_EVERY` | 5 | Số lượt giữa hai lần tổng hợp |
| `MERGE` | `mean` | Phương pháp tổng hợp. Xem bên dưới |
| `MIN_PEERS` | `N_NODES` | Số nút tối thiểu để một lần đồng bộ bắt đầu. Giữ mặc định thì mất một nút là không đủ quorum. Đặt 2 cho mạng 3 nút nếu cần chịu một nút hỏng, cùng giá trị trên mọi board |
| `USER_IMAGE` | từ `node.env` | Image ML khác, cùng giao thức |

`train.sh` nhận `<thư mục nút>` và `<context>`. Context khớp `[A-Za-z0-9._-]{1,64}`. Tên khớp trên mọi board.

## Phương pháp tổng hợp (`MERGE`)

| Giá trị | Ý nghĩa |
|---|---|
| `mean` | Trung bình có trọng số theo `nodeWeightage`. Xem [phép tổng hợp](ARCHITECTURE.md#phép-tổng-hợp) |
| `coordmedian`, `median` | Trung vị theo từng phần tử |
| `geomedian` | Trung vị hình học |
| `trimmed_mean` | Trung bình sau khi cắt các giá trị cực đoan |
| `krum`, `multi_krum` | Chọn các cập nhật gần nhau nhất, chống nút gửi dữ liệu xấu |
| `dp_mean` | Trung bình có thêm nhiễu (differential privacy) |

Thêm phương pháp mới: đóng gói một lớp `MergeMethod` và đăng ký qua entry point `openswarm.merge`.

## Tham số của SL do `compose.yaml` đặt

| Tham số | Giá trị | Ghi chú |
|---|---|---|
| `--sync-interval` | 1 | Cố định ở 1. Tần suất đồng bộ do ML quyết định (`SYNC_EVERY`, `syncFrequency`) |
| `--min-peers` | `MIN_PEERS` | |
| `--merge-method` | `MERGE` | |
| `--member-id` | `sl-<tên nút>` | |
| `leader_failure_timeout` | 60 s | Trong mã SL, chưa có cờ. Follower chờ giá trị này cộng `quorum_wait_seconds`, tổng 90 s kể từ khi đủ quorum. Xem [khi leader hỏng](ARCHITECTURE.md#khi-leader-hỏng) |
| `quorum_wait_seconds` | 30 s | Trong mã SL. Leader chờ thêm tối đa bấy lâu sau khi đủ quorum, nếu còn nút chưa check in |
| `merge_timeout_seconds` | 600 s | Trong mã SL. Thời gian tối đa cho một lần đồng bộ |

## Giới hạn tài nguyên (trong `compose.yaml`)

| Dịch vụ | RAM | pid |
|---|---|---|
| `geth` | 1 GB | 256 |
| `miner-gate` | 256 MB | 64 |
| `sn` | 512 MB | 256 |
| `sl` | 1 GB | 256 |
| `ml` | 2 GB | 256 |

Muốn chạy mô hình lớn, tăng `mem_limit` của `ml` trong `compose.yaml`.

## Cổng và tường lửa

| Cổng | Giao thức | Mở giữa các board? |
|---|---|---|
| `P2P_PORT` 30303 | TCP và UDP | Có |
| `SN_PORT` 30304 | TCP, mTLS | Có (SN không sentinel gọi sentinel) |
| `SL_PORT` 30305 | TCP, mTLS | Có (admin tải file mô hình) |
| `RPC_PORT` 8545, `AUTHRPC_PORT` 8551 | TCP | **Không.** Chỉ nghe `127.0.0.1` |

Các dịch vụ dùng mạng host nên tường lửa của host áp dụng trực tiếp. Không chuyển tiếp các cổng này ra Internet.
