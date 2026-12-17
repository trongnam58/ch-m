# BPIC2017 v3.7 · Bằng chứng theo hồ sơ và theo offer

[Quy tắc đã chốt](contracts.json) · [Giao thức](protocol.json) · [Dấu nguồn](lock.json) · [Đối chứng v3.6](../docs/BPIC2017_WORKFLOW_V36.md)

## Đọc kết quả

Mỗi hồ sơ đi qua hai đường kiểm trên cùng bản Parquet. Đường kỹ thuật giữ sáu nghĩa vụ và bộ phiếu mù của v3.5. Đường sàng lọc biên dịch 22 quy tắc từ KG, đối chiếu từng thuộc tính với hợp đồng trong `contracts.json`, rồi kiểm tra từng mốc trên đồ thị sự kiện. Bản v3.7 đặt riêng để toàn bộ các tệp nguồn và mẫu đường dẫn đã băm từ v3.6 vẫn có thể kiểm lại. Luồng mặc định không gọi LLM.

| Tệp trong thư mục workflow | Mục đích |
|---|---|
| `review.html` | Xem từng mốc R12 và các cách bổ sung bằng chứng. Bấm mã sự kiện để chuyển sang bảng đối chiếu. |
| `events.html`, `events.jsonl` | Đối chiếu dòng Parquet toàn cục, dòng gốc trong hồ sơ, mã nút và dòng trên giao diện kỹ thuật. Chỉ số bắt đầu từ 0. |
| `technical/review/index.html` | Xem hàng đợi kỹ thuật theo sáu nghĩa vụ. |
| `screen/workflow.jsonl` | Đọc trạng thái kích hoạt, kết quả theo vết, phạm vi mở, mốc và nhân chứng. R18 có bảng `same_offer` riêng. |
| `screen/coverage.json` | Tách số hồ sơ, số mốc kích hoạt, mốc chưa rõ và kết quả của từng kênh gửi. |
| `screen/r12_review.jsonl` | Xem từng hồ sơ R12, các mốc cần xác minh và bằng chứng còn thiếu. |
| `screen/affinity.json`, `screen/components.json` | Xem điểm xếp hạng yêu cầu và kiểm tra các liên kết tới KG pháp lý. |
| `receipt.json` | Điều phối viên giữ bản ghi nguồn đợt. Lưu SHA-256 in ra khi tạo đợt ở nơi riêng. |

`activation` cho biết có quan sát thấy mốc kích hoạt hay chưa. `observed` mô tả điều kiện trên vết. `open_world` cho biết điều còn khẳng định được nếu lịch sử có thể bị thiếu. `NOT_ACTIVATED` đứng ngoài nhóm thỏa điều kiện. Chỉ có thể xác nhận trực tiếp sự hiện diện đã quan sát hoặc cặp bị cấm có đủ chứng cứ. `VIOLATION` trên vết và điểm tín dụng bằng 0 đều chưa đủ để kết luận vi phạm pháp luật. Các trường hợp như nội dung tư vấn hoặc quyền thực hiện ngoài thời gian thu thập cần hồ sơ bổ sung và đánh giá của người có thẩm quyền.

* R17 xét điểm dương ở cấp hồ sơ trước từng A_Pending. R18 ở cấp hồ sơ xét số kỳ dương trước lần gửi. Biến thể R18 theo offer yêu cầu cùng nguồn, phiên bản và hồ sơ, đối chiếu OfferID lần gửi với EventID lần tạo và kiểm trạng thái hoàn tất. Không mượn chứng cứ từ offer khác. Bản sao giống hệt có mã được gộp và giữ các vị trí gốc. Xung đột liên quan được chuyển kiểm tra.
* Thời gian quy về UTC. Với cặp bị cấm cần chỉ đúng cặp có trật tự xác định. Với quy tắc liền kề, thử các hoán vị liên quan, tối đa 128. Vượt giới hạn thì chuyển xác minh. Khi chỉ thiếu giá trị ở một điều kiện tồn tại đơn điệu, hai phép gán biên cho biết hai kết luận có thể xảy ra. Điều này giữ nguyên số sự kiện và thời điểm của vết.
* R12 tách lịch gọi, bắt đầu, hoàn tất và nội dung. Các gói yêu cầu tối thiểu được xác định theo danh mục bằng chứng và chi phí giả định trong giao thức. Có thể dùng một bản ghi có đủ thời gian và nội dung, hoặc ghép hồ sơ hoàn tất với tài liệu nội dung. MiniLM cục bộ chỉ sắp xếp các phương án đồng chi phí. Ngân sách minh họa là 2 đơn vị. Tác động thực tế cần đo với người duyệt.
* D4 giữ tập truy vấn mù, chấm đúng một lần trên mỗi application và báo riêng nhóm có từ hai offer cạnh tranh. So sánh chính là B6 với B5. `predictions.jsonl` và `historical_v35` giữ dữ liệu đối chứng v3.5. `return_controls.jsonl` ghi từng dự đoán của cả hai phiên bản cho từng biến thể. Bảng `neural_study` và `return_controls` dùng chung các dòng này. Khi không xác định duy nhất lượt trả hợp lệ, v3.7 rút gợi ý, vẫn giữ hồ sơ trong mẫu số và dùng chính sách tra cứu cố định. Không gộp dữ liệu tự nhiên, dữ liệu che trường và cặp phản chứng.

## Chạy từ thư mục gốc

Môi trường kiểm thử dùng Python 3.11.9. Thư mục giải nén sạch có thể kiểm thử tổng hợp và dựng lại ZIP. Để tái lập dev, cần [dữ liệu ngoài Git](../docs/BPIC2017_WORKFLOW_V32.md), encoder cục bộ và các đầu ra đối chứng tới [v3.6](../docs/BPIC2017_WORKFLOW_V36.md). Khóa bên dưới phải đến từ bản phát hành đã tin cậy. Không lấy SHA từ bản đang cần xác minh rồi coi đó là xác nhận độc lập.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lock = "ecf28a5f340e0bac1c8bab733cfb6d69002361e1cfa17c42e7ae0a44f3b55c1f"
$dev = "results/loan/qa_v2_dev/dev.parquet"
$encoder = "results/loan/encoder"
$root = "results/loan/workflow_v37"
& $py -m pip install -r requirements-dev.txt
& $py -X utf8 -B -m pytest -q -p no:cacheprovider v37/tests
& $py -X utf8 -B -m v37 package --lock-sha256 $lock
& $py -X utf8 -B -m v37 preflight --root $root --lock-sha256 $lock
```

Nếu chưa có đầu ra dev, dùng một thư mục mới. Lệnh ghi sẽ từ chối ghi đè kết quả. Khi tái lập, lưu dấu đợt được in ra từ `workflow` ngay lúc tạo và kiểm tra mã thoát của từng lệnh.

```powershell
$root = "results/loan/replay_v37"
$wf = "$root/dev/workflow"
& $py -X utf8 -B -m v37 workflow --batch dev-37 --events $dev --out $wf --encoder $encoder --lock-sha256 $lock
& $py -X utf8 -B -m v37 prepare --root $root --lock-sha256 $lock
& $py -X utf8 -B -m v37 run --root $root --lock-sha256 $lock
& $py -X utf8 -B -m v37 verify --root $root --lock-sha256 $lock
& $py -X utf8 -B -m v37 preflight --root $root --lock-sha256 $lock
```

`verify-workflow` cần cùng tùy chọn encoder và thêm `--receipt-sha256` lấy từ đợt ban đầu. `screen` và `verify-screen` chỉ làm việc với thư mục sàng lọc. Muốn giữ xếp hạng thuần theo chi phí thì bỏ `--encoder` ở cả bước tạo và kiểm tra workflow. Tùy chọn này độc lập với encoder dùng cho so sánh B5/B6 trên D4.

## Thực nghiệm riêng

**D4 dành riêng.** Chủ nghiên cứu quyết định thời điểm mở. Sau khi dev đã được tái lập, dùng lần lượt `prepare`, `run` và `verify` với cùng `--root`, `--lock-sha256`, `--split heldout_test` và hai lần `--exclude-protocol` trỏ tới hai tệp giao thức lấy mẫu đã ghim. Tùy chọn `--events` phải trỏ đúng log chính thức. Mã kiểm hai giao thức trước khi đọc log. Không chọn lại ngưỡng sau khi mở tập này.

**Nghiên cứu người duyệt.** Dùng `workflow` với mã đợt riêng và `--cohort natural` hoặc `--cohort challenge`. Truyền đúng mã, phân nhóm, log, SHA-256 đợt và đường dẫn `technical/review/queue.jsonl` cho `human-prepare`. Giữ `receipt.json`, dấu ngoài, trang điều phối, thiết kế và đáp án tách khỏi phiếu mù. SHA xác nhận tính nhất quán với bản đã lưu. Việc giữ dấu độc lập thuộc trách nhiệm của điều phối viên.

Dùng `python -m v37 human-prepare --help` để xem các vai trò. Tiếp theo dùng `human-adjudicate`, `human-seal`, `human-reveal`, `human-score` và nếu cần `human-finalize` theo [quy trình v3.5](../docs/BPIC2017_WORKFLOW_V35.md). Mỗi bước cần dấu nguồn v3.7 và dấu thiết kế ban đầu. Bản ghi `.lineage.json` bên cạnh báo cáo liên kết dấu báo cáo với thiết kế và đợt nguồn. Phiếu mù đo nhiệm vụ kỹ thuật tại lần chấp nhận đầu tiên. Muốn đo tác dụng của giao diện R12 cần thí nghiệm riêng.

## Bộ đệm tùy chọn

Dùng `v37.cache.load_bpic2017_dataframe` để gắn SHA của XES, phiên bản trình đọc, tùy chọn và phiên bản schema vào Parquet. `v37.cache.RealLLMClient` dùng SQLite riêng, khóa theo endpoint, model, nhiệt độ, giới hạn, phiên bản prompt và danh sách trường bắt buộc. Chỉ dùng cho tác vụ tùy chọn với cấu hình phù hợp. Luồng kiểm tra chính chạy ngoại tuyến. Các phiên bản cũ tiếp tục dùng bộ đệm riêng để tái lập mốc cũ.
