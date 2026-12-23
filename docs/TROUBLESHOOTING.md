# Xử lý lỗi

Các lỗi dưới đây đều đã gặp khi chạy thật trên Orange Pi 5, Raspberry Pi 5 hoặc QEMU. Bắt đầu bằng
`scripts/status.sh net/<nút>` và `docker compose logs`.

## Chuỗi

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| Block không tăng | Chuỗi chỉ ra block khi hơn nửa số signer trực tuyến. Chạy `up.sh` trên các board còn lại, cùng lúc |
| geth ghi `signed recently, must wait for others` | Chuỗi 2 nút mất 1 nút, hoặc nút đó ký quá sớm. Bật lại nút kia. Chuỗi chạy tiếp, không mất dữ liệu. Dùng 3 nút để chịu được 1 nút hỏng |
| Một board đứng ở block 0, `peers` đủ | Hai nút bắt tay khi nút kia còn ở block 0 nên không bao giờ nhận block 1. `miner-gate` tự dial lại peer sau khoảng 10 giây. Xem log của `miner-gate`, thường không cần làm gì |
| `peers` thấp hơn `N-1` | Kiểm tra `BOOTNODES` trong `node.env`, tường lửa cho `P2P_PORT` (TCP và UDP), và IP cố định của board |
| geth khởi động rất lâu | Dưới QEMU geth mất vài phút để mở khóa signer (scrypt). Trên board thật chỉ vài giây |
| Chuỗi lỗi sau khi đổi IP | IP nằm trong chứng chỉ và `bootnodes`. Đổi IP là phải tạo chuỗi mới |

## SN

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| `up.sh` chờ SN quá 10 phút | SN không sentinel chờ sentinel deploy xong contract. Chạy `up.sh` cho nút 0 |
| `status.sh` hiện địa chỉ contract khác nhau giữa các board | Sentinel đã deploy contract mới, thường vì mất `net/<nút0>/sn-data`. Tạo chuỗi mới |
| SN không ghi được `sn-data` | Thư mục phải thuộc về người dùng chạy script. `up.sh` tạo nó. Kiểm tra quyền |
| `common.sh`: `missing or not readable` | Thư mục nút được chép sai chủ sở hữu. `chown -R "$USER" net/<nút>` |
| SN lỗi với mọi request | Kiểm tra `RPC_PORT` và log của `geth`. SN cần geth trả lời JSON-RPC trên `127.0.0.1` |

## Job

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| `job … already ran here` | Mỗi job cần context mới. Đổi tên context |
| Job không bắt đầu, SL chờ | `MIN_PEERS` (mặc định là số nút) chưa đủ. Chạy `train.sh` trên mọi board với **cùng** context |
| SL ghi `LFDR: admin … published no merged model within 90s of the quorum` (image trước v0.3.1: `LFDR: admin produced no merged file in 60s`) | Leader không báo mô hình chung trong 90 giây kể từ khi đủ quorum. Trên chuỗi contract phiên bản 2, các follower bầu leader mới và hoàn tất vòng đó. Nếu nút hỏng không quay lại, các vòng sau chỉ chạy tiếp được khi `MIN_PEERS` nhỏ hơn số nút. Trên chuỗi cũ (phiên bản 1) có thể bầu lại đúng nút hỏng, khi đó tạo chuỗi mới hoặc chạy lại job với context mới. Xem [khi leader hỏng](ARCHITECTURE.md#khi-leader-hỏng) |
| SL ghi `SL session error` khi đang tải mô hình chung | Leader chết sau khi báo mô hình chung sẵn sàng. Giai đoạn này không bầu lại được. Chạy lại job với context mới |
| Mất một nút, các vòng sau đứng khoảng 600 giây | `MIN_PEERS` mặc định bằng số nút nên không đủ quorum. Bật lại nút đó, hoặc chạy lại job với context mới và `MIN_PEERS=2` (mạng 3 nút) |
| Một nút treo sau lần bầu lại đầu tiên | Từng gặp khi khởi động ML trước khi cả hai SL đăng ký xong với SN (chạy tay bằng `docker run`). Dùng `train.sh`, khởi động SL và ML cùng lúc bằng Compose. Nếu vẫn gặp, báo lại cùng `sl.log` |
| Cùng kết quả nhưng không phải trung bình theo số mẫu | Trọng số là `nodeWeightage` của từng nút, không phải số mẫu thật. Đặt `nodeWeightage` tỉ lệ với số mẫu để có Weighted FedAvg, hoặc cùng giá trị để trung bình đều. Xem [phép tổng hợp](ARCHITECTURE.md#phép-tổng-hợp) |
| Tổng hợp bị từ chối | Các nút gửi tên tensor hoặc shape khác nhau. Mọi nút phải dùng cùng mô hình |
| ML chạm giới hạn RAM | Giới hạn 2 GB trong `compose.yaml`. Tăng `mem_limit` của `ml` |

## mTLS

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| `certificate verify failed` hoặc `hostname mismatch` | IP mà nút kia dùng để kết nối phải nằm trong SAN của chứng chỉ. Chứng chỉ ghi đúng IP đã đưa vào `new_chain.py`. Dùng địa chỉ khác (ví dụ tên DNS) thì không khớp |
| Chứng chỉ hết hạn | Chứng chỉ có hiệu lực 825 ngày (`OPENSWARM_CERT_DAYS`). Tạo lại chuỗi hoặc cấp chứng chỉ mới bằng khóa CA |
| Muốn thêm nút | Chưa hỗ trợ trên chuỗi đang chạy. Xem [triển khai](DEPLOYMENT.md#thêm-nút-vào-mạng-đang-chạy) |

## Board

| Triệu chứng | Nguyên nhân và cách xử lý |
|---|---|
| Lần đầu sau khi kéo image rất chậm trên thẻ microSD | Bộ nhớ đệm của hệ điều hành còn trống, nên import Python đọc từ thẻ. Lần sau nhanh hơn. Image v0.3.0 giảm khoảng một nửa thời gian này |
| Hết đĩa khi kéo image | Kiểm tra `df -h` tại thư mục dữ liệu của Docker. Sau khi `down.sh`, xóa từng image cũ của repo này bằng `docker rmi <id>`. Tránh `docker image prune -a` trên board dùng chung: nó xóa cả image của dự án khác |
| Không thấy `/var/lib/docker/overlay2` | Trên các board dùng Docker 29, image nằm trong kho của containerd chứ không ở `overlay2`. Đo bằng `docker system df -v`, không dùng `du` trên `/var/lib/docker` |
| `read-only file system` trong container | Container chạy với root chỉ đọc. Mã chỉ ghi vào `/tmp` (và `/out` cho ML) |
