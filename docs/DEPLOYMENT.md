# Triển khai

Hướng dẫn dựng một swarm trên hai hoặc ba board, chạy một job, và dừng. Cần cài Docker trước:
[cài Docker trên Ubuntu ARM64](install-docker.md).

## Chuẩn bị

| Việc | Yêu cầu |
|---|---|
| Mỗi board | Linux `arm64` hoặc `amd64`, Docker Engine, Compose v2.24 trở lên, `curl`, `python3` |
| Máy vận hành | `python3` 3.9 trở lên, `openssl`, `bash`, Docker. Có thể là một trong các board |
| Mạng | Địa chỉ IPv4 riêng định tuyến được giữa các board. Mở `P2P_PORT` (TCP và UDP), `SN_PORT` và `SL_PORT` giữa các board. **Không** mở `RPC_PORT` ra ngoài |
| RAM | Khoảng 1.5 GB trống cho ví dụ scikit-learn. LoRA trên mô hình lớn cần nhiều hơn |
| Đĩa | Ít nhất 1 GB trống. Image chiếm khoảng 0.7 GB (SN + SL + ML + geth), phần còn lại cho chuỗi và kết quả |

**Chọn số nút:** dùng **3 nút** nếu cần chịu được một board hỏng. Chuỗi 2 nút dừng khi mất một nút, vì Clique
cần hơn nửa số signer trực tuyến.

Số nút chỉ giữ cho chuỗi chạy tiếp. Muốn job cũng chạy tiếp khi mất một board, đặt `MIN_PEERS=2` khi gọi `train.sh`
trên mọi board, vì mặc định `MIN_PEERS` bằng số nút. Xem [khi leader hỏng](ARCHITECTURE.md#khi-leader-hỏng).

Mỗi board cần địa chỉ cố định. Chứng chỉ ghi đúng IP đó, nên đổi IP phải tạo lại chứng chỉ.

## 1. Tạo mạng (một lần, trên máy vận hành)

```bash
python3 new_chain.py --out ./net rpi5=192.168.1.10 opi5=192.168.1.11 opi6=192.168.1.12
```

Nút đầu tiên là sentinel. Lệnh tạo `net/<tên>/` cho từng nút, gồm:

| File | Nội dung |
|---|---|
| `geth/genesis.json` | Khối đầu của chuỗi. Liệt kê các signer |
| `geth/nodekey`, `geth/password.txt`, `geth/data/keystore/` | Khóa P2P, mật khẩu và khóa signer của nút |
| `certs/ca/capath/ca.pem`, `certs/sn/`, `certs/sl/` | CA (chỉ phần công khai) và chứng chỉ mTLS của SN và SL |
| `node.env` | Biến môi trường cho `compose.yaml`, gồm cả image đã ghim |

và `net/ca-key.pem`, khóa riêng của CA. **Giữ file này chỉ trên máy vận hành** và sao lưu nó. Mất nó thì không
cấp được chứng chỉ cho nút mới. `new_chain.py` từ chối thư mục đầu ra không rỗng, nên không ghi đè chuỗi cũ.

`new_chain.py` chạy `geth account new` trong Docker để tạo khóa signer, nên máy vận hành cần Docker và kéo được
image geth.

## 2. Chép thư mục nút sang từng board

```bash
scp -r net/opi5 user@192.168.1.11:~/openswarm/net/
```

Mỗi board cần repo này và thư mục nút của chính nó. Người dùng chạy script trên board phải đọc được các file
trong thư mục nút. `common.sh` kiểm tra điều này và dừng với thông báo rõ nếu thiếu.

## 3. Khởi động geth và SN (cùng lúc trên mọi board)

```bash
scripts/up.sh net/rpi5      # board A
scripts/up.sh net/opi5      # board B, chạy ngay, không chờ A xong
scripts/status.sh net/opi5
```

Chuỗi chỉ ra block khi hơn nửa số signer trực tuyến, nên các lệnh `up.sh` phải chạy gần như đồng thời. `up.sh`
chờ tối đa 10 phút cho SN trả lời. SN của nút không phải sentinel chờ cho tới khi sentinel deploy xong contract.

Kết quả của `status.sh` cần có: block tăng dần, `peers` bằng số nút trừ 1, `signers` bằng số nút, SN
`server-up`, và **cùng một địa chỉ contract** trên mọi board.

Đo trên hai Orange Pi 5 Pro: `up.sh` chạy song song mất 57 giây. Trên ba board mất 251 giây, vì một board kẹt ở
block 0 và `miner-gate` phải dial lại peer.

## 4. Chạy một job

Cùng một tên **context** mới trên mọi board:

```bash
scripts/train.sh net/rpi5 digits-001      # board A
scripts/train.sh net/opi5 digits-001      # board B
```

Ví dụ huấn luyện bộ phân loại tuyến tính trên bộ chữ số của scikit-learn, chia lệch giữa các nút. Script in độ
chính xác trước lần tổng hợp đầu và sau khi kết thúc. Sau swarm, các nút giữ cùng một mô hình
(`coef_checksum` bằng nhau). Trên chuỗi cũ (contract phiên bản 1), job ngắn cho mô hình thiên về leader của lần tổng
hợp cuối ([vì sao](ARCHITECTURE.md#phép-tổng-hợp), [số đo](RESULTS.md)). Kết quả nằm trong `net/<nút>/jobs/<context>/`:

| File | Nội dung |
|---|---|
| `out/result.json` | Độ chính xác, số lần merge, `coef_checksum`, thời gian |
| `sl.log` | Log của SL: check-in, vai trò, tổng hợp |

Mỗi job cần context mới. `train.sh` từ chối context đã có `result.json`. Muốn đổi tham số (số vòng, phương pháp
tổng hợp, image ML) xem [cấu hình](CONFIGURATION.md).

## 5. Dừng

```bash
scripts/down.sh net/rpi5
```

Dừng và xóa container. Chuỗi, khóa và kết quả được giữ trong thư mục nút. Lần `up.sh` sau tiếp tục chuỗi cũ.
Để xóa hẳn một mạng, xóa thư mục `net/<nút>` trên từng board và `net/` trên máy vận hành.

## Thử trên một máy

Dùng `--port-offset` để chạy nhiều nút trên cùng một máy với cùng IP. Mỗi nút cộng thêm `10 × chỉ số` vào các
cổng:

```bash
python3 new_chain.py --out ./net --port-offset a=192.168.1.10 b=192.168.1.10
```

Trên máy amd64 muốn thử bản arm64 qua giả lập: `docker run --privileged --rm tonistiigi/binfmt --install arm64`
rồi đặt `DOCKER_DEFAULT_PLATFORM=linux/arm64`. Dưới QEMU, geth mất vài phút để mở khóa signer (scrypt), và số đo
thời gian không dùng được làm hiệu năng.

## Thêm nút vào mạng đang chạy

Chưa hỗ trợ. Danh sách signer nằm trong `genesis.json`, nên thêm nút cần tạo chuỗi mới bằng `new_chain.py`.
Khóa CA chỉ giúp cấp chứng chỉ, không đủ để thêm signer.
