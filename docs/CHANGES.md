# Nhật ký thay đổi và truy vết

Tài liệu này ghi mỗi thay đổi của nhánh `refactor/ledger-architecture` (PR #5), commit nguồn, image đã build,
digest, và phạm vi đã kiểm chứng. Dùng nó để truy ngược một hành vi về mã và về lần chạy đo nó.

## 1. Kiến trúc: một kiến trúc duy nhất

| Thay đổi | Chi tiết |
|---|---|
| Gỡ kiến trúc cũ có bộ điều phối trung tâm | `config/`, `multihost/`, `scripts/` cũ, `tests/` cũ, `secrets/`, `.env.example`, các tài liệu triển khai cũ. Mã cũ nằm trong lịch sử git, trước nhánh này |
| Đưa `ledger/` lên gốc repo | `compose.yaml`, `images.env`, `new_chain.py`, `scripts/`, `tests/test_swarm.py`. Tên project Compose `osl-<nút>` và nhãn container giữ nguyên |
| CI | Một workflow. Test kiểm tra link markdown và không còn từ ngữ của kiến trúc cũ. `.gitignore` chặn `net/` |

## 2. Sửa lỗi framework (v0.3.1)

Mã nằm ở repo `PNg-HA/openswarm` (riêng tư). Hai lỗi được tìm ra bằng cách đọc mã, rồi tái hiện bằng đo.

### Lỗi 1: bầu lại leader có thể chọn đúng nút vừa hỏng

| | |
|---|---|
| Nguyên nhân | `clearAdmin` trong `SwarmBlackboard.sol` xóa admin rồi chạy lại `currentSync % willingCount`. `currentSync` không đổi nên kết quả có thể không đổi |
| Tái hiện | Artifact v1 trên `anvil`: admin trước `clearAdmin` là `n0`, sau cũng `n0` |
| Sửa | Contract v2: `_failedAdmin[ctx][sync][index]` loại nút hỏng khỏi lần bầu lại của sync đó. `clearAdmin(context, followersRequired, adminUid)` không làm gì nếu không có admin, mô hình chung đã xong, hoặc `adminUid` không khớp |
| Sửa ở SL | Đồng hồ LFDR bắt đầu khi đủ quorum check in. Leader mà `mark_checkin_complete` hoặc `set_merged_file_ready` trả `False` thì dừng và làm follower của admin mới. Chờ checkout bị giới hạn bởi `leader_failure_timeout` |
| Sửa ở ledger | `EthereumLedger.send` mô phỏng bằng `eth_call` và trả đúng bool của contract (trước đây luôn trả `True`) |
| Commit | `PNg-HA/openswarm` `6edcb26` |

### Lỗi 2: `mean` không dùng trọng số theo vòng

| | |
|---|---|
| Nguyên nhân | Contract không có getter trọng số theo vòng. SL của leader dùng 1.0 cho follower và `nodeWeightage` thật cho chính mình |
| Tái hiện | Digits `ROUNDS=10`, 2 lần merge, image v0.3.0: nút a độ chính xác chữ số 0–4 từ 0.982 xuống 0.653, gần mô hình cục bộ của nút b (0.649). `docs/evidence/result-{a,b}.json` |
| Sửa | Contract v2 thêm `getCheckinWeightageForCurrentSyncAtIndex`, `getCheckinWeightageDefault`, `isFailedAdminAtIndex`, `VERSION=2`. SL đọc trọng số thật. `0` nghĩa là nút không đóng góp. Contract v1: dùng 1.0 và ghi một cảnh báo |
| Commit | `PNg-HA/openswarm` `6edcb26` |

### Tương thích

- Chuỗi cũ giữ contract v1 (SN dùng lại contract đã deploy). Muốn contract v2 phải tạo chuỗi mới bằng `new_chain.py`.
- Lời gọi `clear_admin` không kèm `admin_uid` vẫn được contract v2 chấp nhận (dùng bởi `openswarm-vfl`).
- Đây là thay đổi phá vỡ với chuỗi tạo trước v0.3.1 về mặt hành vi, không về giao thức.

## 3. Adapter và ví dụ ML

| Thay đổi | Chi tiết | Commit |
|---|---|---|
| Adapter TensorFlow/Keras 3 (`openswarm/tf.py`) | Mô hình lưu ở `self._net` (Keras 3: `Callback.model` chỉ đọc), khóa trọng số `"<vị trí>:<tên>"` vì tên Keras 3 bị trùng, lệch cấu trúc thì báo lỗi | `PNg-HA/openswarm` `19321bb` |
| `SwarmCallbackBase.sync()` công khai | Cho phép ví dụ tự quyết thời điểm merge | `PNg-HA/openswarm` `0feefbc` |
| NIDS CNN (`examples/nids-cnn/`) | Thay đường huấn luyện CNN của giao thức cũ (đã gỡ). Dùng `nids_ml.models.flow_cnn` của `nids-ml-pipeline`, merge qua `SwarmCallback`. Dữ liệu mặc định là tổng hợp | `openswarm-arm` `25e8e74` |
| `common.sh` | Biến môi trường của người gọi (`USER_IMAGE`, `MERGE`, `ROUNDS`, `SYNC_EVERY`, `MIN_PEERS`, `JOB_CONTEXT`, `JOB_DIR`) thắng `node.env`. Trước đây `node.env` ghi đè, trái với tài liệu. Có test | `openswarm-arm` `25e8e74` |

## 4. Image v0.3.1 (Docker Hub, `phamngha/`)

Mỗi tag là index `linux/arm64` + `linux/amd64`, có thêm tag `-arm64`, `-amd64`. Build: `docker/build-multiarch.sh` trong
`PNg-HA/openswarm`, arm64 (QEMU trên WSL2) rồi amd64 (native), cùng một phiên.

| Image | Digest của index `v0.3.1` |
|---|---|
| `han-base` | `sha256:72637161c10a0324482a113c88cecf1529d4b8c5f5437e3ffa9a6003a1cfd49f` |
| `han-sl` | `sha256:48e8eb21559d9f79de627b181b416ad39ba6e9d03a91ed4efe9e6df818504741` |
| `han-sn` | `sha256:d1f9417287e1c745ac94e6b0eb6d2b78843f85e11ff4ca1f29467bdb15b02e49` |
| `han-swop` | `sha256:4dd4b73ee2377ff0bbdc4526816d1478860bf6048b9a4e53eef7396b0fc71ffa` |
| `han-user-sklearn` | `sha256:ada1394c6dff00314b61e8d2c1cb455809d4600607c05cb15ce0064396fa8e13` |
| `han-user-tf` | `sha256:35d3cdf32e29b5459fd4ad805c432c0f8c3649cf8087df03a2de665492fe05ce` |
| `han-torch` | `sha256:19a9f87d9dcd0562b884fe39f7d6d45fb244a691e1b0406ad7619a141c0efb7a` |
| `han-user-hf` | `sha256:a3d82a24288365905713838bf747850c4c3246eb0fedf5a7df0e8a638ea9f172` |
| `han-user-nids` | `sha256:d8c75ee1964d505697c29b05b72a798bf4424d7cb72a408ee09341d94fda098a` |
| `han-vfl:v0.2.1` (repo `openswarm-vfl`) | `sha256:127a61fe8a70e2665757a8d24d211a4af5253a33ae0a365946ed54bf99c45701` |

`images.env` ghim `han-sn`, `han-sl`, `han-user-sklearn` theo các digest trên. `han-user-tf` được dựng lại thành bản
slim (TF 2.20 trên `han-base`, `tensorflow-cpu` cho amd64, `tensorflow` cho arm64). `han-user-nids` dựng riêng (TF 2.15.1,
Keras 2.15, numpy 1.26.4) vì `han-base` có numpy 2.x. Mã nguồn NIDS lấy từ clone cạnh của `nids-ml-pipeline`.

Image v0.3.0 và `han-vfl:v0.2.0` vẫn còn trên Docker Hub và vẫn mang hai lỗi ở mục 2.

## 5. Đã kiểm chứng và chưa

| Kiểm tra | Môi trường | Kết quả |
|---|---|---|
| Test của repo này | `python3 -B -m unittest discover -s tests` | 21 pass |
| Máy trạng thái, router, SL, hợp nhất | unit test của `openswarm` | merge 21, api 34 (+10 bỏ qua), sl 23 (+1 bỏ qua), client 6 + 13 |
| Contract v2 trên chuỗi EVM thật | `anvil`, `OPENSWARM_TEST_RPC` | 7/7 |
| Adapter TF | Keras 3 (TF 2.20), Keras 2 (TF 2.15.1) | 13/13 |
| NIDS CNN, 1 nút loopback | `han-user-nids` amd64, root chỉ đọc, không mạng | 6 vòng, loss 0.986 → 0.619 |
| Luồng đầy đủ trên cây mới | WSL2 amd64, image v0.3.0 | xem [RESULTS](RESULTS.md) |

**Chưa chạy:**

- Image v0.3.1 trên board arm64 với chuỗi mới (contract v2): kiểm tra trọng số bằng tính tay.
- Tắt leader giữa vòng trên board.
- NIDS CNN qua swarm 2 nút, và với dữ liệu thật.
- Chuỗi 3 signer chịu mất 1 nút (suy ra từ Clique, chưa thử trên board).

Các số đo trong [RESULTS](RESULTS.md) ngoài mục v0.3.1 được đo trên image cũ.

## 6. Đính chính tài liệu và sửa `train.sh` (2026-12-23)

`scripts/train.sh` in `coef_checksum` ở dòng cuối, nhưng `examples/nids-cnn` ghi `weights_checksum`, nên script báo
`KeyError` sau khi job NIDS đã xong. Giờ script in khóa `*_checksum` có trong `result.json`, và chấp nhận job chưa có
số đo cục bộ (ít vòng hơn `SYNC_EVERY`). Có test. Tìm ra bằng cách đọc mã, chưa chạy job NIDS trên swarm.

Tài liệu được đối chiếu với mã SL và contract v0.3.1. Không đổi image, không có phép đo mới.

| Chỗ sai hoặc thiếu | Đã sửa thành | Căn cứ trong `PNg-HA/openswarm` |
|---|---|---|
| Follower chờ leader 60 giây | 90 giây kể từ khi đủ quorum (30 + 60), và dòng log mới | `round_driver.py`, `_run_follower` |
| Leader hỏng thì "job tiếp tục" | Liệt kê trường hợp bầu lại không cứu được, và khi nào cần `MIN_PEERS=2` | `_run_follower`, `clearAdmin`, `_eligible` |
| Job ngắn thiên về leader cuối | Chỉ đúng với contract phiên bản 1 | Lỗi 2 ở mục 2 |

Hai giới hạn còn trong mã, chưa sửa: SL thoát khi tải mô hình chung lỗi, và nút đã chết vẫn được bầu ở các lần đồng bộ
sau.

## 7. Trạng thái PR

- PR #5 nằm trên PR #4 (pin image v0.3.0). Merge #4 trước, hoặc merge #5 rồi đóng #4. Cả hai đều đổi `images.env`: #5 ghim v0.3.1.
- Repo nguồn của image (`PNg-HA/openswarm`) và `openswarm-vfl` ở chế độ riêng tư. Image trên Docker Hub công khai.
