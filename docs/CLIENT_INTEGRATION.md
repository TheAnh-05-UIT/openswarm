# Đưa mô hình của bạn vào swarm

Mã huấn luyện của bạn chạy trong container `ml`. Nó không có mạng và chỉ nói chuyện với SL cùng board, qua
[hai named pipe và một thư mục chung](PROTOCOL.md#ml--sl-trên-cùng-board). Bạn không phải viết mã mạng. Bạn
tạo một `SwarmCallback`, gọi nó khi muốn đồng bộ, và nhận về mô hình chung.

## Ba bước

1. **Tạo callback** với số bước giữa hai lần đồng bộ, số nút tối thiểu, và mô hình của bạn.
2. **Huấn luyện cục bộ** như bình thường. Gọi đồng bộ theo chu kỳ.
3. **Kết thúc**: `on_train_end()` thực hiện lần tổng hợp cuối. Sau đó mô hình trong tay bạn là mô hình chung.

## Adapter theo framework

| Framework | Import | Cách đồng bộ |
|---|---|---|
| scikit-learn | `from openswarm.sklearn import SwarmCallback` | Gọi `swarm.sync()` thủ công sau mỗi lượt |
| PyTorch | `from openswarm.pyt import SwarmCallback` | PyTorch không có hệ thống callback, nên bạn tự gọi `on_train_begin()`, `on_batch_end()`, `on_epoch_end()`, `on_train_end()` trong vòng lặp. Truyền thêm `lossFunction` và `metricFunction` nếu cần |
| TensorFlow / Keras | `from openswarm.tf import SwarmCallback` | Là một `keras.callbacks.Callback`. Truyền vào `model.fit(callbacks=[…])`, Keras tự gọi các hook |
| Hugging Face | `from openswarm.hf_transformers import SwarmCallback` | Là một `TrainerCallback`, truyền vào `Trainer(callbacks=[…])`. Cũng gọi tay được, như ví dụ LoRA |

Mỗi adapter cung cấp ba hàm cho lớp cơ sở: lấy trọng số, nạp trọng số, và tính loss trên dữ liệu kiểm định cục
bộ. Gói `swarmlearning.*` là lớp tương thích để mã viết cho HPE chạy được với import cũ.

## Ví dụ tối thiểu (scikit-learn)

Rút gọn từ [`examples/sklearn-digits`](https://github.com/PNg-HA/openswarm/blob/main/examples/sklearn-digits/digits_sgd.py).

```python
import os
from openswarm.sklearn import SwarmCallback

swarm = SwarmCallback(
    syncFrequency=5,                  # chỉ dùng cho adapter theo batch; sklearn gọi sync() tay
    minPeers=int(os.environ["MIN_PEERS"]),
    model=model,                      # mô hình đã có sẵn coef_ và intercept_
    adsValData=(x_val, y_val),        # dùng để tính loss trên mô hình chung
    mergeMethod=os.environ.get("MERGE", "mean"),
    nodeWeightage=1,                  # 1 đến 100, xem ghi chú bên dưới
)

swarm.on_train_begin()                # mở phiên với SL
for r in range(1, ROUNDS + 1):
    model.partial_fit(x_local, y_local)          # huấn luyện cục bộ
    if r % SYNC_EVERY == 0 and r < ROUNDS:
        swarm.sync()                  # tổng hợp. model đã mang trọng số chung khi hàm trả về
swarm.on_train_end()                  # lần tổng hợp cuối
```

## Những gì container ML cần

`compose.yaml` truyền các biến sau cho `ml`. Mã của bạn đọc chúng, không phải tự đặt:

| Biến | Giá trị | Ý nghĩa |
|---|---|---|
| `SL_REQUEST_CHANNEL`, `SL_RESPONSE_CHANNEL` | `/tmp/hpe-swarm/req.pipe`, `resp.pipe` | Hai pipe tới SL |
| `SWARM_SHARED_DIR` | `/tmp/hpe-swarm` | Thư mục chung. Trọng số đi qua đây |
| `NODE_INDEX`, `N_NODES`, `MIN_PEERS` | từ `node.env` | Dùng để chia dữ liệu và đặt quorum |
| `MERGE`, `ROUNDS`, `SYNC_EVERY` | từ `train.sh` | Tham số của job |
| `OUT` | `/out/result.json` | Nơi ghi kết quả. Thư mục này gắn vào `net/<nút>/jobs/<context>/out` |
| `SWARM_LOOPBACK` | tùy chọn | `1` bỏ qua swarm, chỉ huấn luyện cục bộ. Hữu ích để kiểm tra mô hình trước |

Container chạy với root chỉ đọc và `HOME=/tmp`. Mã chỉ ghi được vào `/tmp` và `/out`. Dữ liệu và mô hình lớn
gắn vào bằng volume read-only. Ví dụ LoRA gắn mô hình ở `/hf_cache`.

## Quy tắc để các nút tổng hợp được

- **Cùng cấu trúc.** Mọi nút gửi cùng tập tên tensor và cùng shape. Khác thì tổng hợp bị từ chối.
- **Cùng khởi tạo.** Các nút nên bắt đầu từ cùng một trọng số, hoặc từ một checkpoint chung. Nếu khác, lần tổng
  hợp đầu có thể làm mô hình xấu đi.
- **Trọng số là mảng số.** Adapter chuyển sang `{tên: numpy.ndarray}`. Thuộc tính không phải số (cấu hình, từ
  vựng) không được tổng hợp.
- **Dữ liệu cục bộ.** Không gửi dữ liệu thô. Chỉ trọng số rời khỏi container ML.

## Ghi chú về `nodeWeightage`

`nodeWeightage` (1 đến 100) là trọng số của nút trong phép tổng hợp `mean`. Leader đọc giá trị của từng nút từ
chuỗi, nên giá trị tỉ lệ với số mẫu cho Weighted FedAvg, và cùng một giá trị cho trung bình đều. `0` nghĩa là nút
không đóng góp. Trên chuỗi tạo trước v0.3.1 (contract phiên bản 1), mọi nút được tính 1.0. Xem
[phép tổng hợp](ARCHITECTURE.md#phép-tổng-hợp).

## Chạy ví dụ có sẵn

| Ví dụ | Image | Dùng khi |
|---|---|---|
| `sklearn-digits` | `han-user-sklearn` | Thử nhanh, board nhỏ, không cần tải dữ liệu |
| `nids-cnn` | `han-user-nids` | CNN 2.241 tham số phát hiện xâm nhập từ [`nids-ml-pipeline`](https://github.com/TheAnh-05-UIT/nids-ml-pipeline). Dữ liệu mặc định là tổng hợp để thử luồng chạy, không đo chất lượng phát hiện. Muốn dữ liệu thật, thay `load_local_data()` |
| `hf-lora` | `han-user-hf` | LoRA trên Qwen3-0.6B bằng PyTorch CPU. Mô hình gắn từ ngoài. Đã chạy trên amd64 |

Dùng image khác bằng cách đặt `USER_IMAGE` khi chạy `train.sh`. Image tự build cần cùng giao thức: cài
`openswarm-client` và `openswarm-sl`, và đọc các biến ở trên. Xem [image](IMAGES.md).
