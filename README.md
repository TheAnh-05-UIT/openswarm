# OpenSwarm cho board ARM

Swarm Learning không cần máy chủ điều phối, chạy trên các board nhỏ như Raspberry Pi 5 và Orange Pi 5.
Mỗi board giữ dữ liệu của mình, huấn luyện tại chỗ, và cùng các board khác tạo ra một mô hình chung.
Không có máy nào làm trung tâm: trạng thái của mỗi vòng nằm trên một chuỗi Ethereum riêng mà mọi board
cùng giữ, và board làm leader tổng hợp mô hình được bầu lại ở mỗi lần đồng bộ.

Đây là bản triển khai cho ARM của [OpenSwarm](https://github.com/PNg-HA/openswarm), một bản viết lại mã
nguồn mở của HPE Swarm Learning. Cùng image chạy được trên `linux/arm64` và `linux/amd64`.

## Cách hoạt động

```mermaid
flowchart LR
  subgraph A["Board A (nút 0, sentinel)"]
    MA["ML A"] <-->|"FIFO + file trọng số"| SA["SL A"]
    SA <-->|"HTTPS mTLS"| NA["SN A"]
    NA -->|"JSON-RPC, loopback"| GA["geth A (signer)"]
  end
  subgraph B["Board B (nút 1)"]
    MB["ML B"] <-->|"FIFO + file trọng số"| SB["SL B"]
    SB <-->|"HTTPS mTLS"| NB["SN B"]
    NB -->|"JSON-RPC, loopback"| GB["geth B (signer)"]
  end
  SA <-->|"HTTPS mTLS: file mô hình"| SB
  GA <-->|"devp2p, mã hóa"| GB
```

| Thành phần | Việc làm |
|---|---|
| **geth** | Một signer của chuỗi Clique (proof-of-authority). Mọi board đều là signer. |
| **SN** | API trạng thái của swarm, ghi và đọc contract `SwarmBlackboard` trên chuỗi. Mỗi board có một SN riêng. |
| **SL** | Nối ML với swarm: check in, nhận vai trò, chuyển file mô hình giữa các board, và (khi là leader) tổng hợp. |
| **ML** | Mã huấn luyện của bạn. Gọi `SwarmCallback` để đồng bộ. Chạy không có mạng, chỉ nói chuyện với SL qua FIFO. |

**Một lần đồng bộ:**

1. Mỗi SL check in trên SN của mình. Contract chọn một **admin** (leader) cho lần đồng bộ này.
2. Admin tải mô hình cục bộ của các nút khác qua HTTPS, bỏ qua nút không trả lời, rồi tổng hợp.
3. Admin đánh dấu kết quả sẵn sàng trên chuỗi. Các follower tải mô hình chung từ admin.
4. Admin chốt lần đồng bộ. Vòng sau có leader khác.

Vì mọi SN đọc cùng một chuỗi, không SN nào là trung tâm. Chi tiết: [kiến trúc](docs/ARCHITECTURE.md),
[giao thức](docs/PROTOCOL.md).

## Đối chiếu với HPE Swarm Learning

| HPE | Ở đây |
|---|---|
| SN: nút blockchain, sentinel khởi tạo mạng | `geth` + `sn` trên mỗi board. Nút 0 là sentinel |
| SL: bầu admin mỗi lần sync, admin tổng hợp | `sl`, một SL cho mỗi ML |
| ML gọi `SwarmCallback` | `ml`, cùng cách dùng. Có bản scikit-learn, PyTorch, TensorFlow và Hugging Face |
| SWOP: operator spawn SL và ML trên từng máy. **Không** điều phối vòng | `scripts/train.sh` làm việc đó trên từng board |
| SWCI: CLI giao task cho SWOP | Chưa có. Bạn chạy `train.sh` trên từng board |
| APLS (license server), SLM-UI | Không có |
| Blockchain Ethereum PoW | Clique proof-of-authority, block 3 giây |
| Weights bằng pickle | safetensors hoặc npz, không dùng pickle |

## Chạy thử

Cần hai board ARM64 (hoặc hai máy amd64) cùng LAN, có Docker Engine và Compose v2.24 trở lên.
[Hướng dẫn cài Docker](docs/install-docker.md).

```bash
# 1. Trên máy vận hành: tạo mạng. Nút đầu tiên là sentinel.
python3 new_chain.py --out ./net rpi5=192.168.1.10 opi5=192.168.1.11

# 2. Chép net/<tên>/ sang đúng board, cùng với repo này.
scp -r net/opi5 user@192.168.1.11:~/openswarm/net/

# 3. Khởi động geth và SN, cùng lúc trên mọi board.
scripts/up.sh net/rpi5        # trên rpi5
scripts/up.sh net/opi5        # trên opi5

# 4. Chạy một job (cùng tên context trên mọi board).
scripts/train.sh net/rpi5 digits-001
scripts/train.sh net/opi5 digits-001

# 5. Dừng. Chuỗi, khóa và kết quả được giữ lại.
scripts/down.sh net/rpi5
```

Ví dụ huấn luyện bộ phân loại tuyến tính trên bộ chữ số của scikit-learn. Dữ liệu được chia lệch: nút 0
chủ yếu thấy chữ số 0 đến 4, nút 1 chủ yếu thấy 5 đến 9. Sau swarm, hai nút giữ cùng một mô hình
(`coef_checksum` bằng nhau). Trọng số tổng hợp là `nodeWeightage` của từng nút. Ví dụ digits đặt giá trị này khoảng 64
trên mọi nút nên là trung bình đều. Xem [phép tổng hợp](docs/ARCHITECTURE.md#phép-tổng-hợp) và [kết quả](docs/RESULTS.md).
[Hướng dẫn đầy đủ](docs/DEPLOYMENT.md).

## Kết quả đã đo

| Môi trường | Kết quả |
|---|---|
| 2 Orange Pi 5 Pro, digits, 30 vòng, 6 lần merge | `up.sh` 57 s, `train.sh` 100 s. Cả hai nút đạt 0.900 trên mọi chữ số, cùng `coef_checksum` |
| Orange Pi 5 Pro và Raspberry Pi 5, image v0.3.0 | Cùng accuracy và checksum với v0.2.2. Pi 5 khởi động nhanh khoảng 2 lần. Tải về 125 MB mỗi nút |
| 3 Orange Pi 5, LoRA trên SmolVLM, chia dữ liệu theo modal | Leader xoay vòng đủ 3 board, kết quả trùng với huấn luyện tập trung. Xem [`openswarm-vfl`](https://github.com/PNg-HA/openswarm-vfl) |

Chi tiết và cách đo: [kết quả](docs/RESULTS.md).

## Giới hạn cần biết

- **Chuỗi tạo trước v0.3.1 dùng contract phiên bản 1.** Trên đó leader hỏng có thể bị bầu lại đúng nút hỏng, và
  `mean` tính mọi follower với trọng số 1.0. Tạo chuỗi mới bằng `new_chain.py` để có contract phiên bản 2
  (loại leader hỏng, đọc trọng số thật). [Chi tiết](docs/ARCHITECTURE.md#khi-leader-hỏng).
- **Chuỗi 2 nút dừng khi mất một nút.** Cần 3 nút để chịu được 1 nút hỏng, và
  chạy job với `MIN_PEERS=2` (mặc định là số nút). [Các trường hợp không cứu được](docs/ARCHITECTURE.md#khi-leader-hỏng).
- **Khóa CA nằm trên máy vận hành.** Mất khóa này thì không cấp được chứng chỉ cho nút mới.
- Image chỉ có ví dụ scikit-learn. Mô hình lớn hơn dùng `han-user-hf` (LoRA trên Qwen3-0.6B, đã chạy trên amd64).

## Bố cục repo

```text
openswarm/
├── compose.yaml    # geth, miner-gate, SN, và khi chạy job thì thêm SL + ML
├── images.env      # image ghim theo digest
├── new_chain.py    # tạo chuỗi, khóa, chứng chỉ mTLS và node.env cho từng nút
├── examples/       # ví dụ ML ngoài scikit-learn: nids-cnn (Keras)
├── scripts/        # up, status, train, down và công cụ sinh chứng chỉ
├── tests/          # kiểm tra offline: không gọi Docker, không mở mạng
└── docs/           # kiến trúc, giao thức, triển khai, cấu hình, tích hợp mô hình, kết quả
```

## Tài liệu

| Bạn muốn | Đọc |
|---|---|
| Hiểu hệ thống chạy thế nào | [Kiến trúc](docs/ARCHITECTURE.md), [Giao thức](docs/PROTOCOL.md) |
| Dựng mạng và chạy job | [Triển khai](docs/DEPLOYMENT.md), [Cài Docker](docs/install-docker.md) |
| Đổi tham số, cổng, phép tổng hợp | [Cấu hình](docs/CONFIGURATION.md) |
| Đưa mô hình của bạn vào | [Tích hợp mô hình](docs/CLIENT_INTEGRATION.md) |
| Biết image gồm gì, build thế nào | [Image](docs/IMAGES.md) |
| Xem số đo | [Kết quả](docs/RESULTS.md) |
| Truy vết thay đổi, commit, digest image, phạm vi đã kiểm | [Thay đổi](docs/CHANGES.md) |
| Chạy kiểm tra, xử lý lỗi | [Kiểm thử](docs/TESTING.md), [Xử lý lỗi](docs/TROUBLESHOOTING.md) |

Xem [LICENSE](LICENSE) và [NOTICE](NOTICE.md).
