# Nguồn gốc và phạm vi sử dụng

**File trong repo này** (`compose.yaml`, `new_chain.py`, `scripts/`, `tests/`, `docs/`) do dự án viết và áp dụng
giấy phép MIT kèm trong [LICENSE](LICENSE). Giữ nguyên văn bản giấy phép và thông báo bản quyền khi phân phối.
LICENSE được giữ bằng tiếng Anh để bảo toàn văn bản pháp lý gốc.

**Image** `phamngha/han-*` không nằm trong repo này. Chúng được build từ
[PNg-HA/openswarm](https://github.com/PNg-HA/openswarm), một bản viết lại mã nguồn mở của HPE Swarm Learning
từ đặc tả công khai. Tại thời điểm viết, repo đó chưa có file LICENSE, nên repo này **không** khẳng định giấy phép
của image. Kiểm tra repo đó trước khi phân phối lại image.

**Thành phần bên thứ ba.** `ethereum/client-go` (geth) và các dependency, base image trong Docker image giữ giấy
phép riêng của chúng. Repo này không khẳng định nghĩa vụ SBOM, mã nguồn tương ứng hoặc phân phối cho mọi image chỉ
vì image đã được publish hay vì chúng chạy thành công.

**Không liên kết với HPE.** Dự án không tuyên bố được HPE bảo trợ, và không tuyên bố tương thích sản phẩm của HPE
ngoài việc dùng cùng tên và tham số của API trạng thái (`/swarmbb`). Không dùng mã nguồn, launcher, binary hay image
của HPE Swarm Learning.

Repo này không thực hiện một cuộc kiểm toán giấy phép mới. Nó cũng không có Monitoring/Grafana trong cấu hình mặc
định.
