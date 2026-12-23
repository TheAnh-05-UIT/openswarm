# Kiến trúc

Hệ thống không có thành phần điều phối trung tâm. Trạng thái của swarm nằm trên một chuỗi Ethereum riêng
mà mọi board cùng giữ. Mỗi board chạy cùng một bộ dịch vụ, và vai trò leader được bầu lại ở mỗi lần đồng bộ.

## Các dịch vụ trên một board

| Dịch vụ | Image | Việc làm | Giới hạn | Cổng |
|---|---|---|---|---|
| `geth-init` | `ethereum/client-go` | Khởi tạo chuỗi từ `genesis.json`, chỉ chạy lần đầu | – | – |
| `geth` | `ethereum/client-go` | Signer Clique. Giữ bản sao của chuỗi | 1 GB RAM, 256 pid | P2P 30303 (TCP, UDP). RPC 8545 và Engine 8551 chỉ nghe `127.0.0.1` |
| `miner-gate` | `ethereum/client-go` | Chỉ bật mining khi geth đã nối đủ signer khác. Dial lại peer nếu kẹt ở genesis | 256 MB, 64 pid | – |
| `sn` | `phamngha/han-sn` | API trạng thái swarm, ghi và đọc contract `SwarmBlackboard` | 512 MB, 256 pid | `SN_PORT` 30304 (mTLS) |
| `sl` | `phamngha/han-sl` | Nối ML với swarm. Chỉ chạy khi có job | 1 GB, 256 pid | `SL_PORT` 30305 (mTLS) |
| `ml` | `phamngha/han-user-*` | Mã huấn luyện. Chỉ chạy khi có job | 2 GB, 256 pid, **không có mạng** | – |

Mọi dịch vụ chạy với root chỉ đọc, `cap_drop: ALL`, `no-new-privileges`, user không phải root và log `json-file`
giới hạn 10 MB × 3. Mọi dịch vụ trừ `ml` dùng mạng của host, nên tường lửa của host áp dụng trực tiếp. `ml`
không có mạng: nó chỉ nói chuyện với SL qua FIFO và thư mục chung.

## Chuỗi

- **Cơ chế:** Clique proof-of-authority. Mọi board đều là signer. Block period mặc định 3 giây (`--period`).
- **Quy tắc ký:** mỗi signer chỉ ký tối đa 1 block trong mỗi `floor(N/2)+1` block liên tiếp. Vì vậy chuỗi
  chỉ ra block khi hơn nửa số signer trực tuyến.

| Số nút | Chịu được | Khi mất nút |
|---|---|---|
| 2 | 0 | Chuỗi dừng, geth ghi `signed recently, must wait for others`. Chạy tiếp khi nút quay lại, không mất dữ liệu |
| 3 | 1 nút (theo quy tắc Clique, chưa thử tắt nút trên chuỗi 3 nút) | Chuỗi tiếp tục với 2 nút |

- **`miner-gate`:** hai nút cùng khởi động chuỗi mới có thể mỗi nút tự ký một block 1 riêng, rồi kẹt vì ký
  trùng. Gate chỉ bật mining khi geth đã nối tới ít nhất `floor(N/2)` signer khác. Chỉ nút 0 được ký block 1.
  Các nút khác chờ nhận block 1 rồi mới ký. Nếu một nút kẹt ở block 0 sau khi đã bắt tay với peer, gate dial lại
  peer (`admin.removePeer` rồi `admin.addPeer`) để lấy chuỗi hiện tại. Tình huống này đã gặp thật trên board.
- **Contract:** `NodeRegistry`, `SwarmBlackboard` và `TaskRunner`. Chỉ `SwarmBlackboard` được dùng. Nút 0
  (sentinel) deploy contract khi chuỗi mới. Các nút khác lấy địa chỉ qua `GET /bc_info` của sentinel, bằng mTLS,
  một lần lúc SN khởi động. Địa chỉ được lưu trong `sn-data/`, nên sentinel khởi động lại vẫn dùng contract cũ.
  Nếu mất thư mục này, sentinel deploy contract mới và swarm bị chia làm hai.

## Danh tính và mã hóa

`new_chain.py` tạo một CA riêng và hai chứng chỉ cho mỗi nút (SN và SL). Mọi liên kết giữa các dịch vụ là
HTTPS với mutual TLS: bên kết nối kiểm chứng chỉ của đối phương theo CA và đưa chứng chỉ của mình. Chứng chỉ ghi
đúng IP mà các nút khác dùng để kết nối (SAN). P2P của geth tự mã hóa (RLPx).

| Liên kết | Giao thức |
|---|---|
| ML ↔ SL (cùng board) | Named pipe. Chỉ gửi tên file. Trọng số là file safetensors trên thư mục chung |
| SL → SN (cùng board) | HTTPS REST, mTLS |
| SL ↔ SL (giữa các board) | HTTPS GET file mô hình, mTLS |
| SN → geth (cùng board) | JSON-RPC qua HTTP, chỉ `127.0.0.1` |
| geth ↔ geth | devp2p (RLPx), discovery UDP |
| SN không sentinel → SN sentinel | HTTPS `GET /bc_info`, mTLS, một lần lúc khởi động |

- **Từ chối:** SN và SL yêu cầu chứng chỉ của CA và không nhận HTTP thường. Trên board, SN của nút khác từ chối
  `curl` không có chứng chỉ (exit 56) và `curl` HTTP thường (exit 52). SL file server chỉ được kiểm tra bằng test.
- **Khóa CA** (`net/ca-key.pem`) nằm ngoài thư mục các nút, để không bị chép nhầm sang board khác. Chỉ cần nó khi
  thêm nút mới.
- **Khóa signer** nằm trong `geth/data/keystore` của từng nút. Mật khẩu ở `geth/password.txt` (chmod 600).
- **Không có xác thực người dùng ở mức ứng dụng.** Ai có chứng chỉ do CA cấp đều là thành viên hợp lệ.

## Một lần đồng bộ

```mermaid
sequenceDiagram
    participant MA as ML A
    participant SA as SL A
    participant SNA as SN A
    participant CH as Chuỗi
    participant SB as SL B
    participant MB as ML B
    MA->>SA: Sync (tên file trọng số)
    MB->>SB: Sync (tên file trọng số)
    SA->>SNA: checkin
    SB->>SNA: checkin (qua SN B)
    SNA->>CH: ghi giao dịch
    CH-->>SA: am_i_admin = true (A là admin)
    SA->>SA: chờ đủ check-in, mark_checkin_complete
    SA->>SB: GET mô hình cục bộ của B (mTLS)
    SA->>SA: tổng hợp
    SA->>CH: set_merged_file_ready, checkout
    SB->>SA: GET mô hình chung (mTLS)
    SB->>CH: checkout
    SA->>CH: mark_sync_complete (sync + 1)
    SA-->>MA: mô hình chung
    SB-->>MB: mô hình chung
```

Mỗi giao dịch ghi lên chuỗi chỉ hiển thị sau khi block chứa nó được niêm phong, tối đa một block period (3 giây).
Các bước nối tiếp nhau nên mỗi vòng có chi phí phối hợp cố định cỡ chục giây, bất kể mô hình nhỏ hay lớn.

## Bầu leader

Contract chọn admin theo quy tắc xác định: trong các thành viên có `make_me_admin = true`, xếp theo thứ tự
đăng ký, admin của lần đồng bộ `s` là thành viên thứ `s mod (số thành viên sẵn sàng)`. Quy tắc này không phụ thuộc
vào ai check in trước, nên leader xoay vòng đều. Với 3 nút, leader là nút 0, 1, 2, 0, 1, 2, … Thứ tự đăng ký
(`index`) do SN gán lúc enroll, nên các nút khởi động theo thứ tự nào cũng được.

## Khi leader hỏng

SL của follower chờ file mô hình chung tối đa 90 giây kể từ khi đủ quorum check in: `quorum_wait_seconds` (30 giây,
thời gian leader được chờ nút đến muộn) cộng `leader_failure_timeout` (60 giây). Hết hạn, nó gọi
`clear_admin(context, followers_required, admin_uid)` để bầu lại. Contract (`SwarmBlackboard` phiên bản 2) xử lý như sau:

- Ghi admin vừa hỏng vào danh sách loại của lần đồng bộ hiện tại (`_failedAdmin[context][sync]`), rồi bầu lại
  trong số thành viên còn lại theo quy tắc `s mod n`. Nút hỏng không bao giờ được chọn lại trong cùng lần đồng bộ.
- Bỏ qua lời gọi nếu admin đã đổi hoặc file mô hình chung đã xong (`admin_uid` không khớp). Nhiều follower cùng
  báo một leader hỏng thì chỉ lần đầu có tác dụng, và lời báo muộn không đá nhầm leader mới.
- Đồng hồ phát hiện lỗi bắt đầu khi đủ quorum đã check in, nên follower chờ lâu vì nút khác khởi động chậm không bị
  tính là leader hỏng.
- Leader mà `mark_checkin_complete` hoặc `set_merged_file_ready` trả về `False` (đã bị thay) dừng việc của mình và
  chuyển sang làm follower của admin mới.
- Leader bỏ qua follower không tải được file và tổng hợp phần còn lại.

**Bầu lại không cứu được mọi trường hợp.** Bảng này đọc từ mã SL và contract của v0.3.1, chưa thử trên board:

| Tình huống | Kết quả |
|---|---|
| Leader chết sau khi đủ quorum check in, trước khi báo mô hình chung sẵn sàng | Bầu leader mới sau khoảng 90 giây, vòng hiện tại xong |
| Leader chết sau `set_merged_file_ready`, khi follower chưa tải xong | Contract từ chối bầu lại vì mô hình chung đã xong. Follower tải lỗi, SL ghi `SL session error` rồi thoát. Chạy lại job với context mới |
| Một nút chết hẳn, `MIN_PEERS` bằng số nút (mặc định) | Các vòng sau không đủ quorum nên đồng hồ phát hiện lỗi không chạy. Mỗi vòng chờ tới `merge_timeout_seconds` (600 giây), rồi SL có thể lỗi |
| Một nút chết hẳn, 3 nút, `MIN_PEERS=2` | Job chạy tiếp với 2 nút nhưng chậm hơn. Leader chờ thêm 30 giây mỗi vòng. Khi đến lượt nút đã chết làm leader, mất thêm khoảng 90 giây để bầu lại |

Contract chỉ loại nút hỏng trong lần đồng bộ hiện tại và không xét nút đó còn check in hay không, nên nút đã chết vẫn
được chọn lại ở các lần sau. Muốn job chịu được một nút hỏng, dùng 3 nút và chạy `train.sh` với `MIN_PEERS=2` trên
mọi board.

Hợp đồng đã chạy thử với `anvil` (chuỗi EVM thật) qua `OPENSWARM_TEST_RPC`, gồm cả việc tái hiện lỗi cũ trên
contract phiên bản 1.

**Chuỗi cũ giữ contract phiên bản 1.** SN dùng lại contract đã deploy (xem bảng lưu trữ), nên chuỗi tạo trước
v0.3.1 vẫn bầu lại có thể chọn đúng nút hỏng. Muốn dùng phiên bản 2, tạo chuỗi mới bằng `new_chain.py`. SL tự nhận
biết contract cũ: nó dùng trọng số 1.0 cho follower và ghi một cảnh báo.

## Phép tổng hợp

Leader gom mô hình cục bộ của các nút rồi gọi phương pháp tổng hợp đã chọn (`--merge-method`): `mean`,
`coordmedian`, `geomedian`, `trimmed_mean`, `median`, `krum`, `multi_krum`, `dp_mean`. Có thể thêm phương pháp
bằng entry point `openswarm.merge`, không cần đổi SN hay SL.

Trọng số của `mean`:

- Mỗi nút gửi `nodeWeightage` (1 đến 100) lúc check in. Contract lưu giá trị này theo từng lần đồng bộ và có hàm
  đọc theo `index` (`getCheckinWeightageForCurrentSyncAtIndex`).
- SL của leader đọc trọng số thật của từng nút, kể cả leader, nên `mean` là Weighted FedAvg. Muốn trọng số theo số mẫu,
  đặt `nodeWeightage` tỉ lệ với số mẫu của nút. Muốn trung bình đều, đặt cùng một giá trị (mặc định 1).
- Nút gửi `nodeWeightage = 0` không đóng góp (opt-out).
- Trên contract phiên bản 1 không có hàm đọc này, nên mọi nút được tính 1.0. Cảnh báo ghi một lần trong log SL.
## Lưu trữ và trạng thái

| Dữ liệu | Nơi lưu | Mất thì sao |
|---|---|---|
| Chuỗi (block, trạng thái contract) | `net/<nút>/geth/data` | Chuỗi sync lại từ peer nếu còn đủ signer |
| Địa chỉ contract | `net/<nút>/sn-data` | Sentinel deploy contract mới, swarm bị chia |
| Khóa signer, `nodekey`, chứng chỉ | `net/<nút>/geth`, `net/<nút>/certs` | Nút không tham gia được. Tạo lại cần khóa CA |
| Kết quả job | `net/<nút>/jobs/<context>/` | Chỉ mất kết quả của job đó |

Trạng thái swarm nằm trên chuỗi, nên SN chạy lại vẫn đọc được trạng thái cũ từ chuỗi.
Mỗi job dùng một `context` mới. Context cũ không chạy lại được trên cùng thư mục kết quả.

## Mở rộng cho mô hình nhiều modal

[`openswarm-vfl`](https://github.com/PNg-HA/openswarm-vfl) dùng đúng hạ tầng này (chuỗi, SN, mTLS, bầu leader) nhưng
mỗi board giữ một modal của cùng các mẫu, nên không có gì để lấy trung bình. Merge là bàn giao phần mô hình của
leader cho leader kế tiếp. Chạy trên 3 Orange Pi 5, leader xoay vòng đủ 3 board và kết quả trùng với huấn luyện
tập trung.

## Kiến trúc trước đây

Phiên bản đầu của repo này dùng một bộ điều phối SWOP và một SN giữ trạng thái trong RAM trên máy A, giao tiếp
bằng HTTP không mã hóa, và tổng hợp bằng Weighted FedAvg do repo tự viết. Mô hình đó là federated learning có
server điều phối, và mất phiên SN thì job phải chạy lại. Nó đã được thay bằng kiến trúc trong tài liệu này. Mã cũ
vẫn nằm trong lịch sử git, ở commit trước nhánh `refactor/ledger-architecture`.
