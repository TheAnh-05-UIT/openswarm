# Image

Repo này không build image. Nó dùng image đã publish trên Docker Hub, ghim theo digest trong
[`images.env`](../images.env). Mã và Dockerfile của image nằm ở
[`PNg-HA/openswarm`](https://github.com/PNg-HA/openswarm) (thư mục `docker/`). Repo này đang ở chế độ riêng tư, nên người ngoài không mở được link; image trên Docker Hub vẫn công khai và kéo được. Mỗi tag là một index
`linux/arm64` + `linux/amd64`, nên cùng một dòng `images.env` chạy trên cả hai kiến trúc.

| Biến | Image | Nén (arm64 / amd64) | Việc |
|---|---|---|---|
| `GETH_IMAGE` | `ethereum/client-go:v1.13.15` | – | geth và miner-gate |
| `SN_IMAGE` | `phamngha/han-sn:v0.3.1` | 78 / 78 MB | SN |
| `SL_IMAGE` | `phamngha/han-sl:v0.3.1` | 57 / 57 MB | SL |
| `USER_IMAGE` | `phamngha/han-user-sklearn:v0.3.1` | 103 / 105 MB | ML ví dụ scikit-learn |

Image khác cùng họ, dùng bằng cách đặt `USER_IMAGE`:

| Image | Nén (arm64 / amd64) | Việc |
|---|---|---|
| `phamngha/han-user-hf:v0.3.1` | 222 / 260 MB | LoRA trên Hugging Face, PyTorch CPU |
| `phamngha/han-torch:v0.3.1` | 177 / 214 MB | PyTorch CPU, lớp nền cho các image ML dùng torch |
| `phamngha/han-swop:v0.3.1` | 61 / 61 MB | Operator SWOP. Repo này không dùng |
| `phamngha/han-user-tf:v0.3.1` | chưa đo | TensorFlow 2.20 / Keras 3 trên `han-base`, dùng với `openswarm.tf` |
| `phamngha/han-user-nids:v0.3.1` | chưa đo (khoảng 1.7 GB giải nén, amd64) | CNN phát hiện xâm nhập ([`examples/nids-cnn`](../examples/nids-cnn)) |
Digest của `han-user-nids:v0.3.1`: `sha256:d8c75ee1964d505697c29b05b72a798bf4424d7cb72a408ee09341d94fda098a`.
Kích thước trong bảng đo ở v0.3.0. v0.3.1 chỉ đổi mã Python (sửa bầu lại leader, trọng số, adapter TensorFlow).
`han-user-nids` không dựng trên `han-base` vì cần TensorFlow 2.15.1 và numpy 1.26 (`han-base` có numpy 2.x),
nên nó không dùng chung lớp nền với SN và SL.

## Vì sao nhẹ

Mục tiêu là board có ít đĩa và RAM, và đĩa chậm (thẻ microSD).

- **Một lớp nền dùng chung.** `han-base` là một lớp duy nhất: Python 3.11 đã bỏ pip, setuptools, header và
  công cụ build, cộng một `/opt/venv` chỉ có thứ SL và client cần (numpy, httpx, safetensors, các gói
  openswarm). `han-sl` chỉ thêm entrypoint, nên **không tốn thêm byte nào**. SN và user-sklearn mỗi cái thêm
  đúng một lớp. Board chạy cả ba chỉ lưu lớp nền một lần.
- **Torch gọn.** `han-torch` dùng bản CPU từ index của PyTorch (bản x86 trên PyPI kéo theo CUDA, vài GB). Bỏ
  header C++, binary test C++ và bảng symbol của các thư viện lớn.
- **Bytecode chỉ cho phần dùng thật.** Container chạy với root chỉ đọc nên Python không tự lưu `.pyc`. Biên dịch
  tất cả làm torch và transformers phình gấp đôi, không biên dịch thì mỗi lần khởi động tốn thời gian. Image biên
  dịch sẵn đúng các module được import lúc khởi động, theo chế độ `unchecked-hash` (PEP 552).

Số đo và so sánh với v0.2.2: [kết quả](RESULTS.md), và `docs/slim-images.md` trong `PNg-HA/openswarm`.

## Đổi hoặc nâng cấp image

```bash
# Lấy digest của một tag
docker buildx imagetools inspect phamngha/han-sn:v0.3.1 | grep '^Digest'
```

1. Với mạng mới: sửa dòng tương ứng trong `images.env` (dạng `tên:tag@sha256:…`), rồi chạy `new_chain.py`.
2. Với mạng đang chạy: sửa các dòng `*_IMAGE` trong `node.env` của từng nút, rồi `down.sh` và `up.sh` lại.
3. Chạy `python3 -B -m unittest discover -s tests`. Test kiểm tra mọi image đều ghim theo digest.

Luôn ghim theo digest, không dùng `latest`: hai board kéo `latest` vào hai thời điểm có thể ra hai phiên bản khác.
Hãy cập nhật mọi board cùng lúc. Chưa kiểm tra được SN hoặc SL khác phiên bản có nói chuyện với nhau không.

## Image dùng riêng

Image ML của bạn cần: Python 3.11, `openswarm-client` và `openswarm-sl` cài sẵn, và mã đọc các biến môi trường trong
[tích hợp mô hình](CLIENT_INTEGRATION.md#những-gì-container-ml-cần). Dựng trên `han-base` để dùng chung lớp nền với SN
và SL. Container ML chạy với root chỉ đọc, nên đừng ghi vào chỗ nào ngoài `/tmp` và `/out`.

## Image cũ

Các image `24520115/independent-*` (SN, SL, SWOP, User-TF) từ kiến trúc điều phối tập trung trước đây không còn
được dùng.
