# BPIC2017 v3.6 · Kiểm tra theo mức bằng chứng

[Điểm vào](../scripts/run_loan_v36.py) · [Giao thức](../configs/loan_v36_protocol.json) · [Khóa nguồn](../configs/loan_v36_lock.json) · [Đối chứng v3.5](BPIC2017_WORKFLOW_V35.md)

## Phạm vi và cách đọc

`workflow` tạo hai bộ đầu ra trên cùng tệp Parquet. Thư mục `technical/` giữ bộ kiểm ký hiệu trên KG cho sáu nghĩa vụ và giao diện kiểm duyệt v3.5. Mở `technical/review/index.html` để xem các hồ sơ. Thư mục `screen/` chứa 22 phép kiểm trên từng application ở hai cấu hình kênh gửi, kèm danh sách yêu cầu xác minh cuộc gọi. Không cộng số application, offer và cặp application–quy tắc vào cùng một mẫu số. Không gọi LLM trong luồng này.

| Tệp trong screen | Dùng để |
|---|---|
| `r12_review.jsonl` | Tra từng application kích hoạt R12, việc cần làm tiếp và dòng bằng chứng |
| `workflow.jsonl` | Xem từng quy tắc, trạng thái trên log, kết luận open-world và các biến thể của R12 |
| `coverage.json` | Đối chiếu số hồ sơ kích hoạt, không kích hoạt, thiếu căn cứ và độ nhạy với lifecycle |
| `components.json` | Kiểm số trích dẫn component và các cạnh MENTIONS của KG pháp lý |
| `manifest.json` | Kiểm nguồn, giao thức, log và mã băm từng tệp |

Các chỉ số dòng tính từ 0 trong từng application, giữ thứ tự gốc của log. `VIOLATION` trong `reason` mô tả điều kiện không thỏa trên vết quan sát. `open_world` xét thêm khả năng log bị thiếu. `NOT_ACTIVATED` được báo riêng. Không suy diễn vi phạm pháp luật từ một sự kiện thiếu, điểm bằng 0 hay một lần hệ thống từ chối kết luận.

### R12 và giới hạn của bằng chứng

Trước từng `A_Validating`, phép kiểm chính tìm một `W_Call after offers` đã `complete`. Các đối chứng giữ mọi trạng thái, chỉ lịch gọi, hoặc nhóm `start/resume/complete`. Trạng thái chưa biết được xét cả hai khả năng. Nếu kết quả phụ thuộc vào cách hiểu đó thì chuyển người duyệt. `complete` tự nó không xác nhận khách hàng đã nhận được nội dung cần thiết.

| Yêu cầu | Cách xử lý |
|---|---|
| `obtain_contact_content` | Kiểm biên bản hoặc nội dung đã cung cấp |
| `obtain_completed_contact_record_and_content` | Kiểm thêm hồ sơ hoàn tất, thời điểm và nội dung liên hệ |
| `verify_call_time_and_lifecycle` | Xác minh thứ tự và trạng thái trước khi đánh giá nội dung |

Sự kiện đồng thời được xét theo các hoán vị có thể thay đổi phép kiểm. Nếu kết luận hoặc số lần vi phạm phụ thuộc thứ tự, hệ thống trả `TIME_TIE`. Trên 128 tổ hợp liên quan, hệ thống trả `TIME_TIE_LIMIT`. Các quy tắc không phụ thuộc thứ tự tiếp tục được kiểm.

Trên dev đã dùng khi thiết kế, 125 application và 4.800 sự kiện cho 2.750 cặp application–quy tắc. R12 có 91 hồ sơ kích hoạt và 34 hồ sơ không kích hoạt. Khi xét mọi trạng thái, cả 91 hồ sơ thỏa điều kiện quan sát. Khi yêu cầu hoàn tất, 6 hồ sơ thỏa và 85 hồ sơ đổi kết quả. Cả 91 hồ sơ vẫn cần kiểm thêm trong điều kiện lịch sử có thể thiếu. Đây là phân tích độ nhạy trên dev.

### Đối chứng D4

`predictions.jsonl` và `metrics.json → baseline_v35` giữ nguyên các dự đoán và thống kê v3.5. `return_controls.jsonl` và `metrics.json → return_controls` là đầu ra đối chứng mới. Chỉ xét nhóm trả hồ sơ hoàn tất mới nhất trước mốc chấp nhận. Nếu thời gian không rõ, OfferID thiếu, nhiều mã cùng dẫn đầu hoặc không có đúng một lần tạo ứng viên trước lúc trả, hệ thống từ chối gợi ý theo lần trả. Chính sách tra cứu chuyển sang `fixed` với cùng ngân sách. Không dùng mã đích đã che để chọn ứng viên.

Dev có 64 hồ sơ đủ điều kiện, trong đó 14 hồ sơ có nhiều offer cạnh tranh. Hai nhóm dùng mẫu số riêng. Dấu hiệu trả hồ sơ hiện đầy đủ nên thay đổi này không giúp phân biệt B5 với B6 trên dev. Phần kiểm biên phí `<=` dùng dữ liệu tổng hợp độc lập. Các chỉ số kỹ thuật, độ chính xác pháp lý và hiệu quả với người đánh giá cần được báo cáo riêng.

## Môi trường và chạy lại dev

Dùng Python 3.11.9. Khôi phục dữ liệu ngoài Git theo [hướng dẫn v3.2](BPIC2017_WORKFLOW_V32.md), gồm encoder cục bộ, log dev và các kết quả đối chứng đã niêm phong. ZIP nguồn không chứa log, thông tin xác thực, mô hình hoặc kết quả. `requirements.txt` kéo cả NetworkX, SciPy, ONNX Runtime và tokenizers. Cài `requirements-dev.txt` để chạy pytest.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v36.py"
$lock = "24c97758d3c806d26408950d2abe2a558b1a2ad9ade966589a8724d250f184f0"
$dev = "results/loan/qa_v2_dev/dev.parquet"
& $py -m pip install -r requirements-dev.txt
& $py -X utf8 $cli preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py qa/dev_loan_v35.py qa/dev_loan_v36.py -q
```

Kiểm tra lại bản dev mặc định đã lưu bằng `verify`. Khi cần dựng lại, dùng thư mục mới. Các lệnh bên dưới không ghi đè lần chạy trước.

```powershell
$run = Join-Path "results/loan" ("replica-v36-" + [guid]::NewGuid())
foreach ($cmd in "prepare","run","verify","preflight") {
    & $py -X utf8 $cli $cmd --root $run --lock-sha256 $lock
    if ($LASTEXITCODE -ne 0) { throw "Dừng tại $cmd" }
}
& $py -X utf8 $cli workflow --events $dev --out "$run/review" --lock-sha256 $lock
& $py -X utf8 $cli verify-screen --events $dev --out "$run/review/screen" --lock-sha256 $lock
```

Chỉ cần 22 phép kiểm thì dùng `screen` thay cho `workflow` và trỏ `verify-screen` trực tiếp vào thư mục đầu ra. `verify-screen` tính lại từng dòng, từng yêu cầu R12 và báo cáo tổng hợp. `preflight` luôn kiểm dữ liệu dev và so sánh với v3.5. Chỉ khi `saved_results_verified` bằng `true` mới có thể mở tập dành riêng bằng đường chạy D4.

## Kiểm soát thực nghiệm

Tập dành riêng dùng `prepare`, `run`, `verify` với cùng `--root` đã xác minh dev, `--split heldout_test`, log đã ghim và hai lần `--exclude-protocol` cho hai giao thức loại trừ độc lập theo [v3.5](BPIC2017_WORKFLOW_V35.md). Tất cả lệnh v3.6 yêu cầu `--lock-sha256` từ bản phát hành tin cậy. Không tự tính lại dấu khóa từ bản mã vừa sửa để xác nhận kết quả.

Bộ tạo truy vấn che nhãn và định dạng đầu vào dùng lại v3.5, nên manifest đầu vào ghi phiên bản định dạng cũ cùng dấu nguồn mới. Kết quả D4 dùng manifest v3.6. Các lệnh `human-*`, `queue`, `recheck`, `review-step`, `limits` dùng lại các bộ xử lý v3.5 sau khi xác minh khóa v3.6. Phiếu nghiên cứu giữ giao thức hai lượt cũ. Danh sách yêu cầu R12 được lưu riêng để không đưa thêm thông tin vào lượt đánh giá mù.

## Bảo toàn và đóng gói

Tag cục bộ `v3.5-frozen` trỏ tới `02577ab3c8b7ff6b5dfd48e9d20c8f034fffbe6b`. Việc kiểm lại v3.5 cần Git có commit này và ZIP gốc. Gói v3.6 dùng các tệp nguồn trong manifest cùng tài liệu. SHA-256 của ZIP còn bao gồm tài liệu và được ghi riêng trong `archive/`. Thay đổi mã nghiên cứu sau khi khóa cần một phiên bản giao thức mới.

```powershell
& $py -X utf8 qa/package_loan_v36.py --check-v35
& $py -X utf8 qa/package_loan_v36.py --lock-sha256 $lock
```

Để giữ nguyên lịch sử thực nghiệm, các module v2–v3.5 vẫn nằm trong kho. v3.6 dùng lại chúng cho các phép kiểm chung và bổ sung chính sách mới tại [src/loan_v36](../src/loan_v36). Kiểm tra KG thất bại nếu trích dẫn component không còn duy nhất hoặc tập cạnh MENTIONS khác kết quả xếp thuật ngữ theo chiều dài và thứ tự từ điển. Một số chú thích trong schema cũ còn nói MENTIONS là dự trữ. KG hiện có 218 cạnh thuộc loại này.
