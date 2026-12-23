# Giao thức

Tài liệu này mô tả những gì đi qua mạng và qua đĩa trong một lần đồng bộ. API của SN theo cùng đặc tả với HPE
(`/swarmbb`), nên công cụ viết cho HPE đọc được trạng thái.

## Máy trạng thái của một context

Mỗi job là một **context** (tên bạn đặt khi chạy `train.sh`). Contract `SwarmBlackboard` giữ trạng thái của
từng context:

```mermaid
stateDiagram-v2
    [*] --> uninitialized
    uninitialized --> checkin: enroll (lần đầu)
    checkin --> merge: có admin, mark_checkin_complete
    merge --> checkout: set_merged_file_ready
    checkout --> checkin: mark_sync_complete (sync + 1)
    checkout --> completed: mark_sync_complete, mọi nút ok_to_stop
    completed --> [*]
```

| Giá trị | Ý nghĩa |
|---|---|
| `sync` | Số thứ tự lần đồng bộ, bắt đầu từ 0. Chỉ tăng khi `mark_sync_complete` được ghi lên chuỗi |
| `index` | Số thứ tự của nút theo thứ tự đăng ký. SN gán lúc enroll |
| `admin` | Nút làm leader của `sync` hiện tại |
| `weightage`, `loss` | Số nguyên nhân 10000 (fixed-point) |
| `quorum` | Số nút tối thiểu. Mặc định là số nút (`MIN_PEERS`) |

## Các lời gọi SL → SN

Mọi lời gọi là HTTPS với mTLS tới SN cùng board. Ghi là `POST`, đọc là `GET`, tham số nằm trong query.

| Lời gọi | Ai gọi | Tác dụng |
|---|---|---|
| `POST /swarmbb/enroll` | Mọi SL, một lần | Đăng ký nút vào context. Lần đầu khởi tạo máy trạng thái |
| `POST /swarmbb/checkin` | Mọi SL, mỗi sync | Báo đã có mô hình cục bộ. Kèm `weightage`, `make_me_admin`, `ok_to_stop` |
| `GET /swarmbb/am_i_admin` | Mọi SL | Hỏi mình có phải leader của sync này không |
| `POST /swarmbb/mark_checkin_complete` | Admin | Đóng cửa check-in, bắt đầu tổng hợp |
| `POST /swarmbb/set_merged_file_ready` | Admin | Báo mô hình chung đã sẵn sàng để tải |
| `POST /swarmbb/checkout` | Mọi SL | Báo đã nạp mô hình chung, kèm loss tính trên mô hình chung |
| `POST /swarmbb/mark_sync_complete` | Admin | Chốt sync, ghi loss trung bình, tăng `sync` (hoặc đánh dấu `completed`) |
| `POST /swarmbb/clear_admin` | Follower | Báo leader không trả lời, yêu cầu bầu lại. Kèm `admin_uid` của leader bị báo. Bị bỏ qua nếu admin đã đổi hoặc mô hình chung đã xong. Contract loại leader đó khỏi lần bầu lại của sync này |
| `GET /swarmbb/get_current_sync`, `get_member_count`, `get_checked_in_members_count`, `get_checked_out_members_count`, `is_merged_file_ready`, `is_partial_file_ready_at_index`, `get_node_url_at_index`, `get_admin_url`, `get_swarm_state_mc_status`, `get_ok_to_stop_peer_count`, `get_quorum_size`, `get_next_sync_interval`, `get_checkin_weightage_for_current_sync_at_index`, `get_checkin_weightage_default` | SL | Đọc trạng thái để biết bước kế tiếp |
| `GET /is_up` | `up.sh`, `status.sh`, SL | Kiểm tra SN trả lời (`server-up`) |
| `GET /bc_info` | SN không sentinel, một lần | Lấy địa chỉ contract từ sentinel |

Các hàm trong bảng được map sang contract Solidity. Tên và tham số theo đặc tả HPE (swagger.yaml trong repo OpenSwarm).

**Giao dịch và độ trễ:** mỗi lời gọi ghi trở thành một giao dịch Ethereum. Nó chỉ hiển thị cho các lời gọi đọc sau
khi block chứa nó được niêm phong (tối đa một block period, mặc định 3 giây). Mã gọi SN phải coi một lời gọi ghi
là chưa có hiệu lực cho tới khi đọc lại thấy nó. Ví dụ: sau khi enroll, `get_index_from_member_id` có thể trả
`-1`, và một `checkin` gửi quá sớm bị contract bỏ qua mà không báo lỗi.

## File mô hình giữa các board

Mỗi SL chạy một file server HTTPS (mTLS) trên `SL_PORT` (30305 trong container, địa chỉ đã đăng ký với SN lúc
enroll). Tên file theo cùng quy tắc với HPE:

| File | Ai tạo | Ai tải |
|---|---|---|
| `MP_STPARTIAL_CL<context>_ID<index>_SY<sync>.osw` | Mỗi SL, trước khi check in | Admin |
| `MP_STMERGED_CL<context>_ID<ip admin>_SY<sync>.osw` | Admin, sau khi tổng hợp | Mọi follower |

Admin tải file của nút khác sau khi `is_partial_file_ready_at_index` là true. Nút nào không trả lời bị bỏ qua và
phần còn lại vẫn được tổng hợp. Follower tải file chung từ địa chỉ trong `get_admin_url`.

## Định dạng trọng số

Trọng số là một dict có thứ tự `{tên: numpy.ndarray}`, ghi thành safetensors (hoặc npz nếu không có
safetensors), nén gzip khi lớn. **Không dùng pickle.** File có magic `OSW1`. Mọi nút phải gửi cùng tập tên khóa và cùng
shape. Phương pháp tổng hợp kiểm tra hai điều này trước khi tính. Nút có weightage <= 0 (ví dụ
checkinModelOnTrainEnd="inactive") bị loại khỏi lần tổng hợp đó.

## ML ↔ SL trên cùng board

Hai named pipe trên thư mục chung (`/tmp/hpe-swarm`):

- `SL_REQUEST_CHANNEL`: ML gửi SL (`OpenSessionRequest`, `SyncRequest`, `GetLossRequest`, `CloseSessionRequest`).
- `SL_RESPONSE_CHANNEL`: SL gửi ML.

Mỗi thông điệp gồm 4 byte độ dài (big-endian), một header JSON `{apiVersion, msgType, msgSize}`, rồi thân JSON.
Phiên bản API được kiểm trên mọi thông điệp, và không khớp thì lỗi. **Trọng số không đi qua pipe**: ML ghi
`trained_weights.osw` vào thư mục chung và gửi tên file. SL ghi `merged_weights.osw` và trả tên file.

## Thứ tự khi khởi động

1. `up.sh` chạy trên mọi board, cùng lúc. Chuỗi chỉ ra block khi quá nửa số signer trực tuyến.
2. Nút 0 deploy contract. SN của các nút khác chờ `GET /bc_info` của nút 0, rồi mới sẵn sàng.
3. `train.sh` chạy trên mọi board với cùng một context. Mỗi SL enroll, rồi chờ đủ `MIN_PEERS` nút.
4. Mỗi SL phải đăng ký xong trên SN trước khi ML bắt đầu đồng bộ. `train.sh` khởi động SL và ML cùng lúc bằng
   Compose, và ML chờ SL tạo pipe.
