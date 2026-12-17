# BPIC2017 v3.3 · Sổ tay vận hành và thực nghiệm

[CLI](../scripts/run_loan_v33.py) · [Giao thức](../configs/loan_v33_protocol.json) · [Khóa nguồn](../configs/loan_v33_lock.json) · [Kiểm thử tích hợp](../tests/test_v33_integration.py) · [Cơ sở nghiên cứu](BPIC2017_V33_RESEARCH.md)

## Phạm vi

V3.3 dùng đồ thị hồ sơ và bộ quy tắc chuyên gia, không gọi LLM trong lệnh `workflow`. Sáu nghĩa vụ được phân rã ở bản nền vẫn sinh các thành phần và yêu cầu rà soát. Bộ kiểm bổ sung của v3.3 xác minh chủ offer, mốc và dấu điểm tín dụng. B6 có thể xếp hạng ứng viên, không quyết định tín hiệu. Đồ thị và SQL có các phép nối riêng, dùng chung quy ước chuẩn hóa và lựa chọn lần đánh giá. Bộ kiểm gold đọc các dòng nguồn độc lập.

Trên mẫu dev 125 hồ sơ, 168 offer và 4.800 sự kiện, có 64 hồ sơ đủ điều kiện, 50 dấu dương, 14 bằng 0. 61 hồ sơ không có mốc chấp nhận hoàn tất có giờ. **Cả 1.008 thành phần pháp lý vẫn cần REVIEW.** Điểm 0 không tự chứng minh vi phạm. Thiếu log ngoài kỳ theo dõi vẫn cần chuyển yêu cầu cho con người. Giữ riêng ba báo cáo về tính đúng kỹ thuật, thời gian và độ an toàn của người duyệt, kết luận pháp lý.

## Kiểm tra bản tại máy

Dùng PowerShell từ thư mục gốc, môi trường Python 3.11 của dự án và các thư viện trong [requirements-v33.txt](../requirements-v33.txt). Các dữ liệu ghim, mô hình, đầu ra và phiếu người đọc nằm ngoài gói mã nguồn. Cần môi trường và dữ liệu nền theo [v3.2](BPIC2017_WORKFLOW_V32.md) để chạy dev đầy đủ.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v33.py"
$root = "results/loan/workflow_v33"
$lock = "452f44c56b8c2310697440ba22bbe69d6f82a74a798292679d409391279b55d4"
& $py -X utf8 $cli preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
```

Khóa v3.3 kiểm tra cả khóa v3.2. Đã chạy kiểm thử trên dev tại máy. Không cần tạo lại thư mục dưới đây. Lệnh `prepare` và `run` từ chối ghi đè đầu ra.

| Đường dẫn tương đối dưới `$root` | Nội dung |
|---|---|
| `sample/review/index.html` | Màn hình điều phối, dữ liệu gốc, cảnh báo dòng thiếu giờ, so sánh chứng cứ KG và SQL khi có đúng một mốc |
| `sample/review/queue.jsonl` | Hàng đợi có dấu vết nguồn, cần giữ riêng với phiếu mù |
| `dev/inputs/queries` | 64 truy vấn đã che, phân biệt với dữ liệu đáp án |
| `dev/results/metrics.json` | Độ phủ, điểm có điều kiện, đối chiếu theo từng hồ sơ, chi phí và mô phỏng |
| `dev/results/predictions.jsonl` | Chi tiết dự đoán và lịch sử mở tài liệu, chỉ dành cho phân tích |
| `demo_forms` | Phiếu trống dùng tên giả để xem cách bố trí, chưa có gold và chưa có người tham gia |

Để tái tạo dev ở **thư mục mới**, dùng lần lượt các lệnh sau. Dừng nếu có lệnh trả về mã khác 0.

```powershell
$copy = "results/loan/replay_v33"
foreach ($cmd in 'prepare','run','verify') {
    & $py -X utf8 $cli $cmd --split dev --root $copy --lock-sha256 $lock
    if ($LASTEXITCODE -ne 0) { throw "Dev $cmd failed" }
}
& $py -X utf8 $cli preflight --root $copy --lock-sha256 $lock
```

## Kiểm tra trên hồ sơ và chứng từ

Dùng `workflow --events <file.parquet> --out <thư_mục_mới>`. Lệnh `queue` với một lần chạy expert đã có cũng cần `--events` để xác minh tệp gốc. Nguồn và phiên bản được gắn lại theo vị trí và mã lần xuất hiện từ Parquet có cùng SHA-256, không ghép theo EventID trần. Nếu cung cấp, `source` và `version` phải là chuỗi không rỗng. Phiên bản cần có nguồn. Khi cả hai vắng mặt, giả định một nguồn BPIC. OfferID có phạm vi trong hồ sơ. Dữ liệu nhiều hệ thống cần ánh xạ OfferID về cùng quy ước trước khi nhập. Việc phục hồi nguồn áp dụng cho hàng đợi và các phép kiểm v3.3, không sửa lại các phép tính của bản expert v2 đã khóa.

Hai điểm khác nhau trong cùng bản ghi hoặc cùng nguồn, phiên bản và mốc của một offer được coi là mâu thuẫn. Khi khác lần đánh giá và chưa xác định được lần áp dụng, yêu cầu lịch sử đánh giá. Không tự chọn bản mới nhất. `certificate_check` lưu kết luận chung, lý do riêng và kết quả bỏ từng dòng. Kiểm tra bỏ một dòng chỉ đánh giá dư thừa cục bộ. `coordinator` lưu khác biệt phạm vi do sự kiện không xác định được thời gian. Không chuyển những trường này sang phiếu mù.

```powershell
$query = (Get-ChildItem "$root/dev/inputs/queries" -Filter *.json | Sort-Object Name | Select-Object -First 1).FullName
& $py -X utf8 $cli review-step --query $query --budget 2 --lock-sha256 $lock
& $py -X utf8 $cli limits --lock-sha256 $lock
```

Lặp lại `review-step` kèm `--answers <file.json>` chứa `uid` và mảng `answers` theo thứ tự, mỗi phần tử có `request` và `document`. Dùng `null` cho tài liệu không có và tính cả lượt hụt. Trường `next` là gợi ý tiếp theo. Nếu chưa có giờ chấp nhận thì menu chưa hiện các bản ghi tạo. Thêm `--require-crosscheck --budget 3` để yêu cầu biên nhận, cầu nối giao dịch và bản ký. Ba lượt chỉ đủ kiểm tra danh tính khi chưa có điểm, khi đó có thể cần thêm ngân sách để lấy điểm.

**Minimax là chế độ thử nghiệm theo mô hình**. Với truy vấn hai offer phù hợp, thêm `--alternatives --budget 3 --model independent --allocation-seed study1`. Chọn `symmetric` nếu xác suất có cầu nối và bản ký bằng nhau. Giữ nguyên seed, mô hình và ngân sách trong mọi lượt. Phân bổ theo truy vấn và seed, lưu xác suất chọn đầu tiên. Phải tuân theo thứ tự đã phân bổ. Mặc định luôn là bộ tra thích ứng. Không suy diễn chứng từ từ xác suất. Kết quả cận chỉ đúng trong mô hình hai bản tạo luôn có, các tài liệu nhất quán và mỗi lượt giá 1.

Trong `information_limits.alternative_sources`, từng kịch bản có tổng trọng số 128 từ 16 cấu hình, không dùng trọng số làm cỡ mẫu. Trên 27 kịch bản, mức hụt kỳ vọng lớn nhất của phối hợp đều là 16/128, mặc định 48/128. So sánh thêm lượt tra trong `expected` và `branches_R_B_S`. Kết quả thực nghiệm trên dev cho B5, B6 và lần trả cuối cùng đúng 64/64. Chưa chứng minh được lợi thế neural. Đối chứng không tạo được ứng viên có độ chính xác có điều kiện bằng `null`.

## Nghiên cứu người duyệt hai lượt

Đặt bộ thí điểm tự nhiên và bộ thử thách vào hai thư mục riêng, dùng `--cohort natural` hoặc `--cohort challenge`. Cờ này chỉ gắn nhãn bộ hồ sơ do người nghiên cứu chuẩn bị. Không tự tạo gợi ý sai hoặc nhãn thật. Phải giữ riêng danh tính, phân công, kết quả tham chiếu, hàng đợi và phiếu người đọc. Phần mềm không thể xác minh người tham gia thực sự độc lập.

1. Chạy `human-prepare` với `--queue`, `--out`, `--reviewers` gồm số người chẵn, hai `--references`, một `--adjudicator`, `--seed` và `--budget-seconds`. Tổng giây cho mỗi người ở mỗi nhánh chia đôi giữa lần đầu và xem lại. Lưu SHA-256 của thiết kế.
2. Hai người lập tham chiếu chỉ xem `reference_1` và `reference_2`, điền `answers.csv`. Các nhóm căn cứ thay thế được ngăn bằng dấu |. Trích cả cặp khi phản chứng hoặc mơ hồ phát sinh từ hai dòng. Chạy `human-adjudicate`, phân xử các câu hỏi, rồi `human-seal`. Cả hai dùng `--study` và `--design-sha256`. Lưu SHA-256 của gold.
3. Từng người đọc điền đúng thư mục `reader_N/period_M` trong lượt đầu và khai thời gian. Chạy `human-reveal` với hai tham số trên và `--gold-sha256`. Lệnh kiểm tra lượt đầu trước khi tạo `second`. Lưu SHA-256 phân bổ. Không chỉnh sửa lại phiếu đầu.
4. Gửi riêng đúng phiếu tương ứng trong `second` cho từng người theo kế hoạch nghiên cứu. Nhóm baseline được xem lại dữ liệu thô, nhóm hỗ trợ có thêm gợi ý. Sau khi điền xong, dùng `human-score` với các tham số như `human-reveal`, thêm `--allocation-sha256` và `--out <kết_quả.json>`. Kiểm tra thư mục phân xử phụ nếu có căn cứ chưa liệt kê.
5. Báo hồ sơ giải đúng trên giờ được cấp, hai mẫu số cho phát biểu thiếu căn cứ, chuyển duyệt đúng và `label_reliance`. Các tỷ lệ tin cậy chỉ xét cơ hội có bất đồng và ghi `null` khi mẫu số bằng 0. Thời gian do người đọc tự ghi. Kết quả có cờ `pilot_only`, cần xác định cỡ mẫu và ngưỡng an toàn riêng trước khi kết luận.

## Tập dành riêng cho thực nghiệm

Chưa chạy trong quá trình tích hợp. Chỉ chạy khi đã chốt thiết kế. Đặt biến như phần đầu, tiếp đó dùng hai giao thức loại trừ và log gốc được ghim sẵn. Lệnh kiểm tra lại dev trước khi mở tập này.

```powershell
$log = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
$pilot = "results/loan/art8_pilot_v1/packet/protocol.json"
$independent = "results/loan/art8_holdout_v1/packet/protocol.json"
$opts = @("--root",$root,"--split","heldout_test","--events",$log,"--exclude-protocol",$pilot,"--exclude-protocol",$independent,"--lock-sha256",$lock)
foreach ($cmd in 'prepare','run','verify') {
    & $py -X utf8 $cli $cmd @opts
    if ($LASTEXITCODE -ne 0) { throw "Held-out $cmd failed" }
}
```

D4 dùng dữ liệu một nguồn. Khử trùng theo đẳng cấu của đồ thị đã che, giữ giờ tuyệt đối và số lần xuất hiện. Không gộp hai quy trình chỉ vì giống mẫu. So sánh ghép cặp giữa các phiên bản cần đối chiếu lại danh sách hồ sơ nếu quy tắc khử trùng làm thay đổi tập được chọn.
