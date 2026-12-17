# BPIC2017 v3.2 · Sổ tay chạy và kiểm chứng

[Bản thiết kế](BPIC2017_V32_DESIGN_REVIEW.md) · [Báo cáo lỗi gốc](BPIC2017_V31_POSTLOCK_QA.md) · [Giao thức](../configs/loan_v32_protocol.json) · [Khóa](../configs/loan_v32_lock.json) · [CLI](../scripts/run_loan_v32.py)

Bản này kiểm tra offer được nhận, thứ tự sự kiện và dấu điểm, rồi hỗ trợ xác định chứng cứ còn thiếu. KG giữ liên kết và phản chứng. Bộ suy luận ký hiệu kiểm theo dữ kiện nhìn thấy. Neural chỉ xếp hạng ứng viên. Điểm 0, thiếu bằng chứng và trạng thái mâu thuẫn đều cần diễn giải nghiệp vụ riêng. Không có quyết định vi phạm pháp luật tự động.

## Kiểm tra tại máy dự án

Dùng PowerShell từ thư mục gốc với Python 3.11 và môi trường dự án đã cài các gói trong `requirements-dev.txt`, `requirements-loan.txt` và `requirements-loan-neural.txt`. Bản ZIP chỉ chứa mã, cấu hình, kiểm thử và tài liệu. Dev và mô hình cục bộ được quản lý riêng theo [sổ tay v3.1](BPIC2017_WORKFLOW_V31.md).

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v32.py"
$root = "results/loan/workflow_v32"
$lock = "7cca07ed47650a9d856dfac0b0c23d57fe92a011b5ac6df2ea18271234faf612"
& $py -X utf8 $cli limits --lock-sha256 $lock
& $py -X utf8 $cli preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
```

`limits` chỉ cần mã và thư viện. `preflight` kiểm chuỗi khóa, môi trường, dữ liệu phát triển, mô hình, phép so ghép cặp với v3.1 và các nhóm giả lập. Lệnh này không nhận lựa chọn tập chính thức. `saved_results_verified=true` xác nhận đã tái tạo và đối chiếu kết quả lưu.

| Tệp dưới `results/loan/workflow_v32` | Cách dùng |
|---|---|
| `sample/review/index.html` | Hàng đợi đầy đủ dành cho vận hành. Hiển thị EventID, trạng thái xác nhận chủ, dấu điểm, nhất quán và phần thiếu. Không phát cho người tham gia nghiên cứu. |
| `sample/review/queue.jsonl` | Nguồn đã kiểm tra cho `human-prepare` và `recheck`. |
| `dev/inputs/queries/*.json` | Mỗi hồ sơ đủ điều kiện có một truy vấn qua bộ lọc, đã che chủ tại mốc và mọi điểm. |
| `dev/results/metrics.json` | Bảng tổng hợp, so sánh lịch sử chính sách, các ca tổng hợp và giới hạn thông tin. |
| `dev/results/predictions.jsonl` | Kết quả có thể tiết lộ chủ và điểm. Chỉ cấp cho người phân tích. |
| `demo_forms/` | Ví dụ trống với danh tính giả định để xem phiếu. Không dùng các tên mẫu cho thí nghiệm. |

Tạo lần chạy mới trong thư mục trống. Hệ thống từ chối ghi đè. Khi OneDrive tạm giữ thư mục sau khi ghi, v3.2 thử đổi tên lại có giới hạn trước khi báo lỗi.

```powershell
$new = "results/loan/replay_v32"
foreach ($verb in "prepare","run","verify","preflight") {
    & $py -X utf8 $cli $verb --root $new --lock-sha256 $lock
    if ($LASTEXITCODE -ne 0) { throw "Dừng do lỗi kiểm tra" }
}
& $py -X utf8 $cli workflow --events results/loan/qa_v2_dev/dev.parquet --out "$new/sample" --lock-sha256 $lock
```

## Đọc kết quả

**Mẫu thật dev.** 125 hồ sơ, 168 offer, 4.800 sự kiện. Có 61 hồ sơ không có mốc hoàn tất đủ điều kiện. 64 hồ sơ còn lại có cùng truy vấn đã che và đáp án kỹ thuật như v3.1, gồm 50 điểm dương và 14 điểm 0. Cả 1.008 đơn vị offer–nghĩa vụ vẫn cần kiểm duyệt. Phạm vi mô hình hóa gồm 5(1), 6(1), 8(1), 8(2), 11(1), 14(1). Không lấy độ đúng dấu điểm thay cho độ chính xác tuân thủ.

- `natural` chấm chủ, trạng thái và dòng chứng minh. `ranking` chấm xếp hạng tối đa 3 ứng viên. Nhánh nhìn điểm chỉ là đối chứng hồi cứu. B5 và B6 có thể khác thứ hạng, không được thay đổi chứng minh khi chỉ thêm xếp hạng neural.
- `simulated_opening` dùng 2 lượt cho mỗi chính sách. Tính cả lượt không tìm thấy. Trên dev, lịch cố định theo dòng tạo cuối giải 60/64. Bốn cách còn lại giải 64/64 với 128 lượt mỗi cách. Xem `policy_contrasts` để biết có bao nhiêu hồ sơ chọn hành động khác nhau. Bộ chấm chạy lại toàn bộ từ nguồn và bảng xếp hạng. Chi phí dư chỉ so với đường giải biết trước trên kho nhỏ.
- `synthetic` tách 40 cặp gốc, 40 cặp thay đổi thứ tự và 16 cặp đổi EventID. B5, B6 và SQL đúng cả hai vế về chủ, trạng thái và dòng chứng minh ở cả ba nhóm. Quy tắc theo vị trí đúng cả cặp lần lượt 40, 0 và 0. Không cộng các biến thể liên quan thành quan sát độc lập.
- `information_limits` chỉ đo các kho giả lập hữu hạn có trọng số đều, với một lượt mỗi lần hỏi. Quy hoạch động tối ưu số ca hoàn tất có chứng cứ rồi tối thiểu hóa lượt tra. Các kho có cùng phản hồi quan sát được phải chọn cùng hành động. Cận biết trước được phép thấy kho kín, chỉ dùng để phân tích.

| Trên 256 cấu hình giả lập | Hai lượt | Ba lượt | Bốn lượt |
|---|---:|---:|---:|
| Không có đường chứng minh dù mở mọi tài liệu | 176 | 176 | 176 |
| Có đường giải nhưng vượt ngân sách dù biết trước | 16 | 0 | 0 |
| Chênh lệch do chưa biết nguồn nào có tài liệu | 0 | 16 | 0 |
| Chênh lệch giữa chính sách v3.2 và tối ưu khả kiến về số ca | 0 | 0 | 0 |
| Số ca v3.2 hoàn tất | 64 | 64 | 80 |
| Lượt tra v3.1 | 384 | 576 | 608 |
| Lượt tra v3.2 và checklist mạnh, tính riêng mỗi phương pháp | 384 | 384 | 608 |

Bốn nguyên nhân mất khả năng giải quyết được phân rã ở **mức tổng thể**. Không suy ra một hồ sơ thực cụ thể chịu thiệt do thông tin ẩn nếu không có mô hình phân bố và đối chứng phù hợp. Tại ngân sách ba lượt, khi biên nhận vắng thì chỉ còn hai lượt cho ba tài liệu cần thiết. Dừng sớm tiết kiệm 192 lượt trong mô phỏng. Checklist có nhánh cũng đạt kết quả này. Chưa có bằng chứng về ưu thế riêng của KG hay neural, thời gian người thật tiết kiệm được hoặc hiệu lực pháp lý.

## Tra cứu từng bước

```powershell
$q = (Get-ChildItem -LiteralPath "$root/dev/inputs/queries" -Filter "*.json" | Select-Object -First 1).FullName
& $py -X utf8 $cli review-step --query $q --budget 2 --lock-sha256 $lock
```

Đọc `next`, `available`, `remaining_budget`, `minimum_planned_cost` và `stop_reason`. Mỗi lần tiếp theo dùng thêm `--answers <file.json>` chứa đúng UID và toàn bộ phản hồi đã mở, theo thứ tự. Dùng `null` cho tài liệu không tìm thấy. Thay các mã ví dụ bằng mã của cùng truy vấn.

```json
{"uid":"uid-truy-van","answers":[
  {"request":"acceptance_record","document":{"event_id":"a","offer_id":"x","time":"2016-01-07T00:00:00Z"}},
  {"request":"creation/x","document":{"event_id":"x","score":"700","time":"2016-01-01T00:00:00Z"}}
]}
```

- `creation/<EventID>` dùng mã bản ghi tạo, có thể khác OfferID. `--costs <file.json>` nhận giá nguyên dương theo hành động, ví dụ `{"creation":2,"acceptance_record":1}`. Mặc định mỗi lượt giá 1.
- `--alternatives` cho phép dùng `transaction_bridge` và `signed_offer` khi thiếu liên kết. Bản nối có `event_id`, `transaction_id` và tùy chọn `time`. Bản ký có `transaction_id` và `offer_id`. Cả hai phải có mã giao dịch dạng chuỗi hợp lệ, trùng nhau. Hai nguồn này do người kiểm tra cung cấp cho tình huống có căn cứ, không được tự tạo thêm vào log thật.
- `--require-crosscheck` đòi cả biên nhận và hai nguồn nêu trên. Khi còn thiếu điểm, thường cần ít nhất bốn lượt đơn giá 1. `observed_signal` chỉ phản ánh phần đã mở. Xem thêm `scope_complete`, `unchecked_sources`, `unavailable_sources` và `document_witnesses`. Không dùng một tín hiệu cục bộ để tuyên bố tất cả nguồn nhất quán. Mã băm không xác thực nội dung chứng từ.
- `minimal_requests` mô tả nhu cầu bằng chứng. Đường hỏi khả thi dùng dữ liệu đã thấy. Bộ liệt kê tập nhỏ nhất có toàn bộ kho chỉ dùng hậu kiểm. Lệnh `recheck` tiếp nhận bản xác nhận và mã băm theo [quy trình v3.0](BPIC2017_WORKFLOW_V3.md).

## Thử nghiệm người duyệt

Đây là phép đo giao diện trên cùng dữ kiện lịch sử, tách khỏi mô phỏng mở tài liệu. Phiếu chỉ hiển thị đến lần chấp nhận đầu tiên đủ điều kiện trong mỗi hồ sơ. Nếu không có mốc có giờ, phiếu giới hạn vào chính mốc cần xác minh. Quan sát thiếu giờ ngoài mốc và phần log đến sau bị loại khỏi phiếu. Không thể xác minh thời điểm thực sự cập nhật điểm khi nguồn thiếu lịch sử phiên bản.

```powershell
$study = "results/loan/study_v32"
& $py -X utf8 $cli human-prepare --queue "$root/sample/review/queue.jsonl" --out $study --reviewers R1 R2 --references G1 G2 --adjudicator J1 --baseline raw --budget-seconds 1800 --lock-sha256 $lock
```

1. Dùng mã người thật khác nhau theo vai trò, số người duyệt phải chẵn. Lưu SHA thiết kế riêng. Chỉ chuyển từng thư mục `reference_1`, `reference_2` cho người lập tham chiếu tương ứng. Dùng `evidence.html` và `answers.csv`. Các nhãn `positive`, `zero`, `uncertain`, `conflict` phải có căn cứ và mã lý do theo phiếu. Ví dụ, `verified_creation` dùng cho điểm xác định. Liệt kê chỉ số dòng cách nhau bằng khoảng trắng, các tập chứng cứ thay thế trên phiếu tham chiếu phân cách bằng `|`.
2. Chạy `human-adjudicate --study $study --design-sha256 <SHA>`. Xử lý câu hỏi tại `adjudication`, bao gồm đồng thuận thiếu căn cứ. Sau đó chạy `human-seal` với cùng tham số và lưu SHA gold. Giữ kín gold.
3. Cấp riêng thư mục từng người và từng kỳ sau khi khóa. Nhánh raw và nhánh hỗ trợ lấy cùng tiền tố. Mỗi người chỉ thấy một biến thể mỗi hồ sơ. Điền giây tự ghi bằng số dương tối đa ba chữ số thập phân. Nếu hết giờ giữa chừng, để trống câu trả lời dở, ghi thời gian còn lại cho câu đó và bỏ trống các câu sau.
4. Dùng `human-score --study $study --design-sha256 <SHA> --gold-sha256 <SHA-gold> --out <report.json>`. Nếu có trích dẫn hợp lệ chưa liệt kê trong gold, xem thư mục `<report.json>.pending` để phân xử mù riêng. Kết quả chính không tự sửa gold. Các trích dẫn tương đương chỉ được gộp khi có đủ căn cứ cùng bản ghi, phiên bản và giá trị.
5. Đọc `resolved_per_allocated_hour` trên toàn bộ thời gian được cấp, `claiming_fraction`, `unsafe_per_assigned`, `unsafe_per_claiming_application`, `missed_resolvable`, `pending_evidence_reviews` và kịch bản bất lợi cho các ca đang chờ. Không có khẳng định thì tỷ lệ trên người đã khẳng định là `null`. Kết quả là pilot tự ghi thời gian. Chốt quy trình phân công, ngưỡng an toàn và cách phân tích theo hồ sơ, người duyệt và kỳ trước khi thu dữ liệu.

## Tập dành riêng

Chỉ chạy khi người nghiên cứu đã chốt kế hoạch. Đây là các lệnh dành cho **lần chạy chính thức**, không nằm trong kiểm thử dev. Dùng khóa bên ngoài, kết quả dev đã kiểm và cả hai giao thức loại trừ. Mục tiêu là 512 hồ sơ sau khi khử trùng và loại chồng lấp. Các nhóm mô phỏng chỉ chạy trên dev.

```powershell
$log = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
$pilot = "results/loan/art8_pilot_v1/packet/protocol.json"
$independent = "results/loan/art8_holdout_v1/packet/protocol.json"
$opts = @("--root",$root,"--split","heldout_test","--events",$log,"--exclude-protocol",$pilot,"--exclude-protocol",$independent,"--lock-sha256",$lock)
foreach ($verb in "prepare","run","verify") {
    & $py -X utf8 $cli $verb @opts
    if ($LASTEXITCODE -ne 0) { throw "Dừng để kiểm tra lỗi" }
}
```

## Đóng gói lại

Ở checkout gốc có kho Git và ZIP v3.1, dùng `python qa/package_loan_v32.py --lock-sha256 $lock`. Công cụ so các tệp nền với ZIP v3.1, kiểm tra bản khóa, in các tệp có nội dung khác vùng stage, đóng gói theo danh mục và xác minh từng tệp. Dùng thêm `--require-staged` để buộc khớp hoàn toàn trước khi phát hành từ Git. Tệp đã xuất khác nội dung sẽ không bị ghi đè.
