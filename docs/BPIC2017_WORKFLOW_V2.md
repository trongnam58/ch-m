# BPIC2017 v2 · Kiểm tra trước thực nghiệm và cách chạy

**Phạm vi đã sẵn sàng** gồm tái hiện quy tắc nghiệp vụ, kiểm thử phản ứng khi thay đổi bằng chứng, đo độ phủ và so sánh truy xuất. Độ chính xác pháp lý và thời gian tiết kiệm cho người duyệt cần dữ liệu tham chiếu riêng. Máy dự án đã có đầu vào của hai tập và kết quả dev. Phần kiểm tra chính thức vẫn dành cho người thực nghiệm.

[Giao thức](../configs/loan_benchmark_protocol_v2.json) · [Khóa v2](../configs/loan_benchmark_lock_v2.json) · [Biên bản QA](BPIC2017_PRE_EXPERIMENT_QA.md) · [Phạm vi chứng cứ](BPIC2017_EVIDENCE_WORKFLOW.md)

## 1. Kiểm tra trên máy đã chuẩn bị

Chạy từ thư mục gốc bằng PowerShell. Môi trường đã dùng là Python 3.11.9. Lệnh này kiểm tra SHA-256 của 34 tệp nguồn và cấu hình, 10 tệp đầu vào, phân hoạch, phiên bản gói, Parquet, mô hình MiniLM và khả năng tái lập dự đoán dev. Việc dựng lại đầu vào cùng các nhãn tham chiếu không chạy bộ dự đoán trên tập kiểm tra.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$bundle = "results/loan/workflow_v2"
$lock = "1a8a36a9d6c53cf40b907e322ae7229154fae7c950b77a27e0725f1701c83856"
& $py scripts/run_pipeline.py preflight --strict --lock-sha256 $lock
if ($LASTEXITCODE -ne 0) { throw "Dừng vì kiểm tra đầu vào thất bại" }
& $py scripts/run_pipeline.py benchmark verify --out $bundle
if ($LASTEXITCODE -ne 0) { throw "Dừng vì kết quả đã lưu không hợp lệ" }
```

Kết quả mong đợi gồm `status=PASS`, `dev=reproduced` và `legal_accuracy=not assessed`. Trạng thái cuối dành cho phép đo pháp lý riêng. Giữ giá trị khóa ở nơi độc lập khi đăng ký trước. Mã băm giúp phát hiện thay đổi so với bản đã biết, tự nó không xác thực người gán nhãn.

## 2. Dữ liệu, đơn vị và cách diễn giải

| Tập | Đơn vị và cỡ mẫu | Chỉ số cần đọc | Giới hạn |
|---|---|---|---|
| D1 | 300 cặp hồ sơ–biểu thức công khai, 150 dev và 150 kiểm tra | `metrics.json → all.mail_and_online.macro_f1`, độ phủ kích hoạt, từ chối và thay đổi khi xét cả hai kênh | Kiểm tra lại quy tắc đã biết. Phân tích riêng hồ sơ thật, dấu vết nhân tạo và quy tắc ngoài phạm vi |
| D2 | 352 nhóm tổng hợp × 5 mẫu, 176 nhóm mỗi tập | `d2_metrics.json → counterfactual_consistency`, `irrelevant_invariance`, quyết định thiếu căn cứ và hai đối chứng | Cùng 22 biểu thức ở hai tập. Mỗi nhóm có một A và tối đa một B theo thiết kế, với trường hợp ẩn A. Không đánh giá khả năng học quy tắc mới |
| D3 | 31.509 application trong log gốc, 22 quy tắc mỗi application, hai cấu hình kênh gửi | `coverage.json` tách hồ sơ có kích hoạt, có quyết định và có cảnh báo khi lịch sử có thể thiếu | Không có gold cho toàn log. Không cộng số cặp hồ sơ–quy tắc thành số hồ sơ |
| Truy xuất | Một mốc chấp nhận có bản ghi tạo offer tham chiếu | Precision, recall, tỷ lệ nhầm offer, mốc còn dùng được, recall khi mốc còn, số lần trả sai tín hiệu | Định danh gốc là đối chiếu kỹ thuật. Tách riêng nhóm nhiều offer |
| Thành phần pháp lý | Hồ sơ, offer và khoản trong mẫu người duyệt | Số đơn vị đủ điều kiện, có nhãn, được quyết định, cần duyệt và nằm ngoài phạm vi | Sáu thành phần cấu hình sẵn. Ánh xạ mặc định chưa đủ điều kiện chấm tự động |

**D1.** Giữ nguyên phân hoạch và gold từ [nguồn công khai đã khóa](../scripts/fetch_loan_benchmark.py). Đầu vào dự đoán chỉ có `uid`, `predicate` và `events`. Tách 125 hồ sơ thật trên dev và 99 hồ sơ thật trên tập kiểm tra theo nguồn. Ở dev, chỉ cần xét biểu thức có trong danh mục cũng tách được 50 mẫu BASELESS khỏi 100 mẫu khác. Vì vậy kết quả D1 không đủ chứng minh năng lực nhận diện thiếu bằng chứng. Đối chiếu bên ngoài dùng `--external <tệp.jsonl>` ngay lúc chạy, đúng một dòng gồm hai trường `uid` và `label` cho mỗi mẫu D1. Mã gốc có tiền tố gợi nhãn. Số liệu tổng hợp của tác giả chỉ dùng mô tả. Bộ công khai có đáp án nên việc tuân thủ quy trình mù còn phụ thuộc cách tổ chức thực nghiệm.

**D2.** Mỗi nhóm có mẫu thỏa, mẫu trái điều kiện, mẫu thiếu dữ kiện, mẫu bị giới hạn lịch sử và mẫu đổi trường không liên quan. Bộ tạo nhãn tham chiếu dùng hàm riêng, không gọi bộ kiểm. Cờ `complete_history` là giả định của thí nghiệm. Một số mẫu có lịch sử thiếu vẫn chứa chứng cứ xác định. Một nhóm đạt khi đúng cả năm mẫu. Độ bất biến chỉ xét sự nhất quán giữa cặp gốc và cặp đổi trường phụ. Nếu tính khoảng tin cậy, lấy mẫu lại theo nhóm. Thiết kế tổng hợp vẫn dùng chung mẫu quy tắc và giả định với bộ kiểm, nên cần báo tách khỏi kết quả hồ sơ thật.

**D3.** Mỗi dòng ghi cả kết quả trên vết quan sát và `open_world`. Hệ thống giữ kết luận khi đã có chứng cứ tồn tại hoặc cặp sự kiện bị cấm có thể xác định. Thiếu lịch sử để kết luận dẫn tới `BASELESS`. Không có mốc kích hoạt được báo riêng bằng `NOT_ACTIVATED`. `OUT_OF_SCOPE` cần xác định phạm vi riêng. Các tổng `open_world_decided_applications` và `open_world_applications_with_alert` đếm mỗi hồ sơ tối đa một lần trên mỗi cấu hình. Cảnh báo ở đây là tín hiệu nghiệp vụ để rà soát.

## 3. Lệnh dành cho người thực nghiệm

Chỉ chạy phần này sau khi chốt thiết kế. `benchmark run` kiểm chứng dev trước khi mở lượt kiểm tra. Nó ghi đồng thời D1 và D2 của tập được chỉ định, từ chối ghi đè. Lệnh `verify` tính lại chỉ số từ dự đoán đã lưu, kể cả các lượt đã hoàn tất.

```powershell
& $py scripts/run_pipeline.py benchmark run --split heldout_test --out $bundle
if ($LASTEXITCODE -ne 0) { throw "Kiểm tra thư mục kết quả trước khi tiếp tục" }
& $py scripts/run_pipeline.py benchmark verify --out $bundle
```

Chạy D3 riêng nếu cần đo độ phủ toàn log. Dùng `--events` cho bản sao Parquet cùng mã băm. Chế độ `--exploratory` dành cho dữ liệu khác, được đánh dấu trong manifest.

```powershell
$screen = "results/loan/screen_workflow_v2"
& $py scripts/run_pipeline.py benchmark screen --out $screen
if ($LASTEXITCODE -ne 0) { throw "Không tạo được báo cáo độ phủ" }
& $py scripts/run_pipeline.py benchmark verify --out $screen
```

Đo truy xuất bằng mô hình cục bộ, không gọi LLM. Máy dự án đã có `knowledge_workflow_v2.json` và manifest. Khi thiếu, dựng lại theo [hướng dẫn bằng chứng](BPIC2017_EVIDENCE_WORKFLOW.md). Bản `knowledge_v2.json` cũ thiếu bảng xếp hạng truy xuất mới.

```powershell
& $py scripts/run_pipeline.py experiment --knowledge results/loan/knowledge_workflow_v2.json --stress --out results/loan/hybrid_workflow_v2
```

| Phương pháp | Cách tìm bản ghi |
|---|---|
| B1 · application | Lấy các dòng tạo trước mốc chấp nhận cùng hồ sơ, không cần OfferID tại mốc |
| B2 · SQL | Nối bằng định danh và thứ tự thời gian trên cùng phép chiếu dữ liệu |
| B3 · KG | Truy theo đúng offer, kiểm tra xung đột, thứ tự và lifecycle |
| B4 · MiniLM + KG | Xếp hạng sự kiện hoàn tất trước mốc bằng độ tương đồng hoạt động với “Create offer”, lấy ba sự kiện đầu rồi giao với bằng chứng KG. Nếu thiếu bản ghi cần thiết, hệ thống giữ lại tín hiệu để rà soát |

Đọc `retrieval.json` cho E0–E11. So sánh cùng tập truy vấn được xác định trước khi gây nhiễu. Mốc biến mất vẫn nằm trong mẫu số. Thời gian báo cáo cho các phương pháp loại trừ bước mã hóa, dựng dữ liệu chung và chấm điểm. Chưa thể diễn giải thành thời gian làm việc của kiểm duyệt viên.

## 4. Khi có nhãn độc lập

[Hướng dẫn gói gán nhãn và chứng cứ](BPIC2017_EVIDENCE_WORKFLOW.md) mô tả các tệp cần giữ. Xác nhận ánh xạ và giới hạn quan sát bằng chứng từ nghiệp vụ. Dùng lệnh sau với gói mới đã duyệt và ứng viên tương ứng. Kiểm tra này đọc nhãn để tính số đơn vị có thể chấm. Không dùng nó để thăm dò tập kín trước khi mở đánh giá.

```powershell
$packet = "results/loan/reviewed_packet_v2"
$candidate = "results/loan/reviewed_run_v2/expert.jsonl"
& $py scripts/run_pipeline.py preflight --strict --require-legal --labels "$packet/labels.csv" --candidate $candidate
```

Cần có nhãn tham chiếu quyết định được trong thành phần đủ điều kiện. Nếu thiếu, lệnh trả mã 1. Không thay thế bằng nhãn D1, D2, điểm tín dụng hay thời điểm chấp nhận offer. Đối với quyền rút, khi thiếu tài liệu và ghi nhận sau giao kết, chuyển yêu cầu xác minh cho người duyệt. Không suy ra việc rút hay từ bỏ quyền từ khoảng trống của log.

## 5. Tái lập trên máy mới

Dùng bản nguồn v2 và Python 3.11.9. Giữ nguyên thư mục v1 nếu cần đối chiếu. Các lệnh dưới đây dành cho máy chưa có thư mục v2. Nguồn công khai và mô hình được tải một lần. Chuẩn bị riêng Parquet tại `~/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet` hoặc truyền `--events` khi kiểm tra. Tránh sửa tệp khóa để vượt lỗi xác minh.

```powershell
& $py -m pip install -r requirements-loan-neural.txt
& $py scripts/fetch_loan_benchmark.py
& $py scripts/fetch_loan_encoder.py
& $py scripts/run_pipeline.py benchmark prepare --out $bundle
& $py scripts/run_pipeline.py benchmark run --split dev --out $bundle
& $py scripts/run_pipeline.py preflight --strict --lock-sha256 $lock
```

Bản nguồn cho riêng BPIC2017 có tại `archive/bpic2017-workflow-v2.zip`. Nếu muốn chạy kiểm thử từ bản giải nén, cài thêm `pytest==9.2.0` rồi chạy `python -m pytest -q tests qa/test_loan_preflight.py` sau khi chuẩn bị dev. Không cần cài các nhánh nghiên cứu khác. Gói mã nguồn không chứa môi trường, tệp bí mật, log gốc, trọng số mô hình hay kết quả riêng của người duyệt.

Mã nguồn v1 đã lưu riêng trong `archive/bpic2017-workflow-v1.zip` với SHA-256 `17d66d9d6e431cd7c70f2e72c2cfad5f1c8473c7f0d447cf8f5013751fe5c270`. Đã kiểm tra được lệnh xác minh benchmark v1. Nếu cần nhập lại PDF từ bản giải nén v1, bổ sung `src/preprocessing/extract_process_schema.py` từ bản v2 vào đúng đường dẫn trong thư mục tạm. Bản lưu v1 giữ nguyên để bảo toàn mã băm.
