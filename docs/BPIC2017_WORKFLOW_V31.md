# BPIC2017 v3.1 · Kiểm tra và bổ sung bằng chứng

[Sổ tay v3.0](BPIC2017_WORKFLOW_V3.md) · [Thiết kế và phản biện](BPIC2017_V31_DESIGN_REVIEW.md) · [Giao thức](../configs/loan_v31_protocol.json) · [Khóa mã](../configs/loan_v31_lock.json) · [Kiểm thử v3.1](../tests/test_v31.py)

Bản này kế thừa bộ Expert xây KG và các thành phần kiểm tra sáu nghĩa vụ của v2. V3.0 tiếp tục là đối chứng độc lập. V3.1 xác minh mã offer, thời điểm, nhất quán của dòng tạo và dấu điểm. Mọi yêu cầu bổ sung và kết quả kiểm tra lại chỉ có giá trị kỹ thuật. Để xác lập vi phạm cần xác minh phạm vi áp dụng, ánh xạ nghiệp vụ và chứng cứ pháp lý. Không gán một điểm 0 thành vi phạm.

## Kiểm tra trên máy dự án

Chạy từ thư mục gốc bằng PowerShell, Python 3.11.9. Khi dựng lại môi trường, dùng `requirements-dev.txt` và `requirements-loan-neural.txt`. MiniLM chạy cục bộ cho benchmark. Lệnh hàng đợi dùng chuyên gia, không gọi LLM.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v31.py"
$lock = "0405f96cd116ef9e640fcf9cdfed7c65b7511001a66dbec946444b7857a04405"
$root = "results/loan/workflow_v31"
& $py -X utf8 $cli preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
```

`preflight` xác minh khóa v2 và v3.0, môi trường, dev v3.0, v3.1 và các ca tổng hợp. Khi đã có kết quả v3.1, chương trình dựng lại để so dự đoán, bảng xếp hạng và chỉ số. `saved_results_verified` cho biết đã so với bản lưu hay mới kiểm tra trong bộ nhớ. Tệp `qa/audit_loan_v3_postlock.py` chỉ nhắm đến bản v3.0 cũ, giữ nguyên để tái hiện 13 vấn đề. V3.1 có kiểm thử riêng.

**Kết quả cục bộ đã tạo** nằm dưới `results/loan/workflow_v31`.

| Tệp | Mục đích |
|---|---|
| `sample/review/index.html` | Mở tại máy để xem hồ sơ, trạng thái và yêu cầu |
| `sample/review/queue.jsonl` | Hàng đợi có nguồn, quan sát v2 và hỗ trợ v3.1 |
| `sample/review/summary.json` | Tổng số hồ sơ, trạng thái và công việc |
| `dev/inputs/queries/*.json` | Mỗi hồ sơ đúng một truy vấn đã ẩn chủ chấp nhận và toàn bộ điểm |
| `dev/results/metrics.json` | Đo trên dữ liệu tự nhiên, xếp hạng, mô phỏng mở chứng cứ và cặp tổng hợp |
| `dev/results/predictions.jsonl` | Kết quả riêng của bên chấm, có thể tiết lộ chủ và điểm |

Không cung cấp thư mục kết quả hoặc log gốc cho phương pháp dự đoán bên ngoài. Chỉ cấp một truy vấn từ `inputs/queries`. Các hàm tích hợp nhận một truy vấn tại một thời điểm với cơ sở dữ liệu SQL riêng, không có sandbox hệ điều hành cho mã bên ngoài. Phiên bản này chỉ chạy các phương pháp tích hợp. Mã băm phát hiện thay đổi so với bản đã biết, không chứng thực nội dung một tài liệu.

### Muốn dựng lại ở thư mục trống

Cần có dev v3.0, encoder và tệp dev gốc `results/loan/qa_v2_dev/dev.parquet`. Nếu chuyển máy, khôi phục v3.0 trước theo sổ tay. Có thể dùng bản dev 125 application lấy bằng lệnh `prepare` v3.0 từ log chính thức, sao chép đúng tệp `dev/dev.parquet` vào vị trí dev gốc khi vị trí đó chưa tồn tại. V3.1 đối chiếu SHA trước khi đọc. Gói nguồn không chứa dữ liệu, mô hình hoặc nhãn riêng.

```powershell
$new = "results/loan/replay_v31"
foreach ($cmd in "prepare","run","verify","preflight") {
    & $py -X utf8 $cli $cmd --root $new --lock-sha256 $lock
    if ($LASTEXITCODE -ne 0) { throw "Dừng khi kiểm tra thất bại" }
}
& $py -X utf8 $cli workflow --events results/loan/qa_v2_dev/dev.parquet --out "$new/sample" --lock-sha256 $lock
```

Không ghi đè lần chạy đã có. Lệnh `queue --run <thư mục expert v2> --out <thư mục mới>` dựng hàng đợi từ một lần chạy đã xác minh.

## Diễn giải các phép đo

- **Tự nhiên.** Dev có 125 hồ sơ, 168 offer, 4.800 sự kiện. 61 hồ sơ không có mốc chấp nhận hoàn tất có giờ. 64 hồ sơ đủ điều kiện, trong đó 50 điểm dương và 14 điểm 0. Toàn bộ 1.008 đơn vị offer–khoản vẫn cần người duyệt. Sáu khoản có thành phần quan sát được gồm 5(1), 6(1), 8(1), 8(2), 11(1) và 14(1).
- **Xếp hạng.** Trường `ranking` chứa số lượt trúng, chia cho `n` để ra tỷ lệ. Cùng một hồ sơ chỉ đóng góp một lượt vào mỗi phương pháp. Ẩn tất cả điểm trước xếp hạng. `positive_only_with_scores` là đối chứng hồi cứu được xem điểm, báo riêng. Tín hiệu xếp hạng không xác minh chủ. Với 14 hồ sơ nhiều ứng viên, B5 và B6 cùng trúng 14, chọn dòng tạo mới nhất trúng 10. Không so trực tiếp với mẫu 56 biến thể v3.0.
- **Mở chứng cứ.** Ở `simulated_opening`, mỗi nhánh được hai lần mở. `fixed` đặt trước biên nhận và dòng tạo mới nhất, giải 60/64. `fixed_return` dùng lần trả cuối, `checklist` rẽ nhánh theo chủ, `adaptive` kiểm tra lại trên KG và `adaptive_sql` dùng SQL để kiểm trạng thái. Bốn nhánh sau cùng giải 64/64. Tất cả dùng 128 lượt. Số lượt không phải thời gian thật. `excess_on_solved` so với cận dưới của kho nhỏ chỉ chứa biên nhận và dòng tạo.
- **Tổng hợp.** Có 40 cặp, gồm bốn cấu hình dấu, hai thứ tự trả và năm tình huống gồm đầy đủ, thiếu điểm, thiếu giờ, thiếu cả hai, xung đột. Mỗi cặp chỉ đổi chủ ở mốc nhận. Cả hai offer được gửi trước lần trả đầu. Kiểm tra cả hai vế cùng đúng về chủ và trạng thái. SQL có kiểm tra điều kiện, B5 và B6 cùng đúng 40/40 cặp. Quy tắc lần trả cuối đúng 0/40. B5 và B6 khớp 80/80 tập dòng và 32/32 tập yêu cầu cần bổ sung. Dữ liệu tổng hợp dùng để kiểm tra cơ chế. Chưa chứng minh ưu thế riêng của KG hoặc Neural.

## Tra từng bước

```powershell
$q = (Get-ChildItem "$root/dev/inputs/queries" -Filter *.json | Select-Object -First 1).FullName
& $py -X utf8 $cli review-step --query $q --budget 2
```

Lần đầu đọc `next` và `available`. Mỗi lượt sau truyền `--answers <tệp JSON>` gồm đúng `uid` của truy vấn và toàn bộ danh sách phản hồi theo thứ tự. Ví dụ minh họa dưới đây dùng mã giả. Từng tài liệu phải khớp event của truy vấn. Giá trị `null` ở trường document biểu thị không tìm thấy tài liệu.

```json
{"uid":"ma-truy-van","answers":[
  {"request":"acceptance_record","document":{"event_id":"a","offer_id":"x","time":"2016-01-07T00:00:00Z"}},
  {"request":"creation/x","document":{"event_id":"x","score":"700","time":"2016-01-01T00:00:00Z"}}
]}
```

Khi có nguồn bổ sung, dùng `--alternatives --budget 4`. Nếu không tìm được biên nhận, có thể mở `transaction_bridge` chứa `event_id`, `transaction_id` và tùy chọn `time`, sau đó mở `signed_offer` chứa `transaction_id` và `offer_id`. Hai chứng từ phải khớp giao dịch. Không tự ghi đè thông tin trái ngược. Nhật ký trả mã băm từng phản hồi, trạng thái, thiếu hụt và lý do dừng. Đây là mô phỏng, không thay thế quy trình xác thực tài liệu.

## Duyệt thật và lập tham chiếu

Dùng [hướng dẫn phiếu duyệt](BPIC2017_V3_HUMAN.md) với `scripts/run_loan_v31.py`, queue v3.1 đã đóng dấu và thư mục mới. V3.1 từ chối JSONL rời cho nghiên cứu người duyệt. Hai người tham chiếu đọc hồ sơ gốc, bên thứ ba phân xử cả bất đồng lẫn lỗi cấu trúc khi đồng thuận. Mỗi tập dòng thay thế phải đúng chủ, dấu và thứ tự. Rà cả dòng phản chứng có thể đã bị bỏ sót. Dòng tạo cùng bản ghi điểm khác nhau cần xử lý mâu thuẫn dù cùng dấu. Chỉ đóng dấu sau khi giải quyết phiếu bị đánh dấu.

```powershell
$study = "results/loan/review_study_31"
& $py $cli human-prepare --queue "$root/sample/review/queue.jsonl" --out $study --reviewers R1 R2 --references G1 G2 --adjudicator J1 --budget-seconds 1800 --baseline v2 --lock-sha256 $lock
```

Ghi lại SHA thiết kế ở nơi riêng. Sau khi có hai phiếu, chạy `human-adjudicate`, hoàn tất phân xử rồi `human-seal`. Chỉ phân phối phiếu cho người thử sau khi đã lưu SHA gold. Truyền `--study`, `--design-sha256` ở các bước này và thêm `--gold-sha256`, `--out` khi `human-score`. Dùng `resolved_per_allocated_hour` để đo số hồ sơ thật sự giải quyết đúng đủ mỗi giờ được cấp. `correct_applications` kế thừa từ v3.0 bao gồm cả chuyển duyệt đúng. Báo riêng `correct_referrals`, `missed_resolvable`, `unsafe_per_assigned` và `unsafe_per_claiming_application`. Mẫu số bằng 0 trả null.

Thử nghiệm phiếu này đo giao diện. Mô phỏng mở chứng cứ là phép đo kỹ thuật riêng. Chưa có bằng chứng người thật nhanh hơn hoặc giảm sai sót. Chốt trần rủi ro, cách lấy mẫu, phân công và cách phân tích trước khi thu dữ liệu. Lệnh `recheck` dùng cùng cấu trúc tài liệu đã duyệt ở [v3.0](BPIC2017_WORKFLOW_V3.md), kiểm tra nguồn và dữ liệu giữ chỗ rồi dựng lại tín hiệu v3.1, không thay đổi trạng thái pháp lý.

## Tập dành riêng

Chỉ người nghiên cứu chủ động chạy sau khi chốt giao thức. Không dùng tập này để sửa quy tắc hay tinh chỉnh. V3.1 yêu cầu khóa ngoài, dev đã kiểm chứng và cả hai tệp giao thức loại trừ gốc ở mọi lệnh. Mỗi bước tái dựng tham chiếu từ nguồn đã ghim, kiểm tra không trùng truy vấn dev và kiểm số nhóm sau loại trùng. Tập dành riêng mục tiêu 512 hồ sơ, chưa chạy trong lần phát triển này.

```powershell
$log = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
$pilot = "results/loan/art8_pilot_v1/packet/protocol.json"
$independent = "results/loan/art8_holdout_v1/packet/protocol.json"
$opts = @("--root",$root,"--split","heldout_test","--events",$log,"--exclude-protocol",$pilot,"--exclude-protocol",$independent,"--lock-sha256",$lock)
foreach ($cmd in "prepare","run","verify") {
    & $py -X utf8 $cli $cmd @opts
    if ($LASTEXITCODE -ne 0) { throw "Dừng và kiểm tra nguyên nhân trước khi tiếp tục" }
}
```
