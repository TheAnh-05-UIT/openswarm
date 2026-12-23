# Cài Docker trên Ubuntu ARM64

Các bước dưới đây áp dụng cho Ubuntu Server 64-bit 22.04 hoặc 24.04 trên ARM64, gồm Raspberry Pi 5 và Orange Pi 5 Pro. Với máy đã có Docker, kiểm tra môi trường ở mục 1 và 4. Thực hiện cài đặt hoặc nâng cấp khi máy đã kết thúc các job đang chạy.

## 1. Kiểm tra trước khi cài

```bash
uname -m
cat /etc/os-release
dpkg --print-architecture
command -v docker || true
```

Kiến trúc cần là `aarch64` và `arm64`. Nếu OS không phải Ubuntu, dùng hướng dẫn
đúng distro; không gán codename Ubuntu tùy ý cho Armbian/Debian. Bản Ubuntu tùy
biến của nhà sản xuất có thể cần kiểm tra hỗ trợ riêng.

Nếu đã có Docker:

```bash
sudo docker version
sudo docker compose version
sudo docker ps -a
```

Giữ nguyên môi trường đang chạy tốt. Nếu gặp xung đột package `docker.io`,
`containerd`, `runc` hoặc bản cài khác, dừng để lập phương án migration; hướng dẫn
này không yêu cầu gỡ chúng tự động hoặc xóa `/var/lib/docker`.

## 2. Cài từ APT repository chính thức — chỉ máy mới

Tham chiếu [Docker Engine cho Ubuntu](https://docs.docker.com/engine/install/ubuntu/).
Các lệnh thay đổi package/config hệ thống; đọc từng bước trước khi chạy.

```bash
sudo apt update
sudo apt install ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

Thêm repository phù hợp kiến trúc và codename OS đã xác minh:

```bash
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Không chạy lại mục này để nâng Docker của job hiện có. Ghi lại version thực tế;
hướng dẫn không pin một version Docker mới cho mọi board.

## 3. Chọn cách cấp quyền

Cách đơn giản là dùng `sudo docker ...`. Các script của repo (`scripts/up.sh` và các script khác) gọi
`docker compose`, nên người dùng chạy chúng cần quyền dùng Docker. Đọc [quyền Docker trên Linux](https://docs.docker.com/engine/install/linux-postinstall/):
thành viên nhóm `docker` có quyền tương đương root qua daemon.

Nếu quản trị viên chọn cấp quyền này cho tài khoản hiện tại:

```bash
sudo usermod -aG docker "$USER"
```

Đăng xuất rồi đăng nhập lại, sau đó thử `docker info`. Không dùng
`chmod 666 /var/run/docker.sock`; không mở Docker TCP socket ra mạng.

## 4. Kiểm tra sau cài, không tạo container thử

```bash
sudo systemctl is-active docker
sudo docker context show
sudo docker context inspect --format '{{.Endpoints.docker.Host}}'
sudo docker info --format 'OS={{.OSType}} ARCH={{.Architecture}} ROOT={{.DockerRootDir}}'
sudo docker compose version
git --version
free -h
df -h /
df -i /
```

Engine cần `linux/aarch64` hoặc `linux/arm64`, endpoint local `unix://...`.
Compose cần hỗ trợ các tính năng trong repo; mốc tham khảo là v2.24+, không loại
trừ Compose major mới hơn. `docker-compose` bản legacy không phải lệnh được dùng.
Nếu service chưa active trên máy mới, kiểm tra `sudo journalctl -u docker -n 50
--no-pager` trước; không tự restart Engine đang phục vụ job khác.

Không cần `hello-world`, QEMU, Docker Desktop hoặc build source để kiểm tra các điều kiện trên.
Các script của repo cần thêm `bash`, `curl` và `python3`. Máy vận hành chạy `new_chain.py` cần thêm `openssl`.

## 5. Lưu trữ, logging và mạng

- Xem dung lượng tại DockerRootDir và containerd storage thực tế, không chỉ `/`.
  Images, layer giải nén, checkpoint và logs đều chiếm đĩa; kiểm cả inode.
- `compose.yaml` đặt `json-file`, `max-size=10m`, `max-file=3` cho mọi container. Đây là mức xoay vòng
  danh nghĩa, không phải giới hạn cứng về tổng dung lượng.
- Các dịch vụ chạy với `network_mode: host`, nên không có cổng nào được Docker publish và tường lửa của host
  (ví dụ UFW) áp dụng trực tiếp. Mở `P2P_PORT` (TCP và UDP), `SN_PORT` và `SL_PORT` cho các board khác trong
  mạng, và không mở `RPC_PORT` hay `AUTHRPC_PORT`. Xem [cấu hình](CONFIGURATION.md#cổng-và-tường-lửa).
  Không chuyển tiếp các cổng này ra Internet.
- Trên board dùng thẻ microSD, đặt thư mục dữ liệu của Docker và các thư mục nút trên cùng ổ có đủ chỗ.
  Chuỗi geth và image là phần lớn dung lượng.

Tiếp tục với [triển khai](DEPLOYMENT.md). Dừng một job bằng `scripts/down.sh`, việc này không gỡ Docker Engine
hay xóa dữ liệu của daemon.
