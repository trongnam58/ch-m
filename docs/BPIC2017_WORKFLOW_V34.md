# BPIC2017 v3.4 · Sổ tay vận hành và thực nghiệm

[CLI](../scripts/run_loan_v34.py) · [Giao thức](../configs/loan_v34_protocol.json) · [Khóa nguồn](../configs/loan_v34_lock.json) · [Hồi quy](../tests/test_v34_regression.py) · [Kiểm tra dev](../qa/dev_loan_v34.py) · [Bản đối chứng v3.3](BPIC2017_WORKFLOW_V33.md)

## Phạm vi

V3.4 dùng đồ thị hồ sơ và bộ quy tắc chuyên gia, không gọi LLM trong lệnh `workflow`. Sáu nghĩa vụ được phân rã ở bản nền vẫn sinh các thành phần và yêu cầu rà soát. Bộ kiểm bổ sung của v3.4 xác minh chủ offer, mốc và dấu điểm tín dụng. B6 có thể xếp hạng ứng viên, không quyết định tín hiệu. Đồ thị và SQL có các phép nối riêng, dùng chung quy ước chuẩn hóa và lựa chọn lần đánh giá. Bộ kiểm tham chiếu đối chiếu trực tiếp các dòng nguồn. KG và SQL dùng chung bước giới hạn thời gian và xử lý dòng chưa hoàn tất. Sự đồng thuận giữa chúng chỉ là một phép kiểm nhất quán.

Trên mẫu dev 125 hồ sơ, 168 offer và 4.800 sự kiện, có 64 hồ sơ đủ điều kiện, 50 dấu dương, 14 bằng 0. 61 hồ sơ không có mốc chấp nhận hoàn tất có giờ. **Cả 1.008 thành phần pháp lý vẫn cần REVIEW.** Điểm 0 không tự chứng minh vi phạm. Thiếu log ngoài kỳ theo dõi vẫn cần chuyển yêu cầu cho con người. Giữ riêng ba báo cáo về tính đúng kỹ thuật, thời gian và độ an toàn của người duyệt, kết luận pháp lý.

## Nghiệm thu sau khi sửa

Các số thứ tự trong bảng đối chiếu với [14 nhóm phát hiện sau khóa v3.3](BPIC2017_V33_POSTLOCK_QA.md). Phiên bản cũ và bộ chẩn đoán cũ được giữ để tái hiện lỗi. Các ca hồi quy dùng lại đầu vào và đổi kỳ vọng theo giao thức v3.4 khi quy tắc đã thay đổi.

| Nhóm | Quy tắc v3.4 và kết quả kiểm thử |
|---|---|
| 1–4, 10 · Tra chứng từ | Ghi giá trước khi cập nhật phạm vi. Tính cả lượt hụt. Kiểm đường đủ để phát hiện mâu thuẫn ngay khi không còn đường xác nhận đầy đủ. Kiểm giờ trên bản nối khi đã đối chiếu được mã mốc. Tách yêu cầu theo nguồn, phiên bản và EventID. Thêm sự kiện tương lai giữ nguyên phân bổ Minimax, lịch sử và kết luận trong ca hồi quy. |
| 5–7 · Suy luận và căn cứ | Hai giá trị đã biết trái nhau của cùng bản ghi mới xác lập mâu thuẫn định danh. Dòng tạo chưa rõ trạng thái hoàn tất cần xác minh thêm. Giữ mâu thuẫn do các dòng đã hoàn tất tự chứng minh. Xét phản chứng trên toàn bộ phần log được phép và kiểm tính đủ riêng cho từng nhóm trích dẫn, kể cả dòng nối. |
| 8–9, 11–13 · Nghiên cứu người duyệt | Mã nghiên cứu, lượt và phiếu phân biệt các mẫu trả lời. Có quy trình phân xử bổ sung và kiểm thay đổi sau khi ghim. Loại mốc đầu đồng thời khỏi nghiên cứu, giữ trong hàng đợi. Gộp bản sao theo nguồn trước khi phân tầng. Báo riêng các lượt hết giờ. |
| 14 · Đối chứng | Khi đồng hạng, B1 giữ cả nhóm trong giới hạn top-3 và không nhận điểm top-1 nếu hạng đầu hòa. Các quy tắc chỉ chọn một ứng viên theo thời gian có quyền bỏ qua trường hợp mơ hồ. Kiểm đổi tên mã trên các dòng cùng giờ. |

Lưới giả lập gồm 10.440 cặp dòng tạo với một mốc chấp nhận. KG, SQL, phiếu và quy tắc tham chiếu thống nhất về trạng thái trên lưới này. Có 7.821 ca thiếu dữ kiện, 1.527 ca mâu thuẫn, 546 ca dương và 546 ca bằng 0. Số ca lệch giảm từ 687 xuống 0. Đây là phép thử logic trên một miền hữu hạn. Không dùng tỷ lệ này để ước lượng xác suất sai trên log thật.

Lần kiểm tra tại máy có 381 ca đạt, gồm 25 ca hồi quy v3.4. Có một cảnh báo về trình đọc XES của pm4py. Một ca kiểm tra dev riêng cũng đạt. Lệnh `verify` và `preflight` tái lập được dữ liệu đã ghi. Các bảng giả lập có 40 cặp gốc, 40 cặp xen kẽ và 16 cặp đổi mã. Các biến thể có chung kịch bản gốc nên giữ riêng kết quả.

## Đánh giá đóng góp neural

Trong `dev/results/metrics.json`, xem `neural_study`. Chỉ tiêu chính là chênh lệch top-1 của B6 so với B5 trên cùng các truy vấn đã che, mỗi hồ sơ một lần, có ít nhất hai bản tạo hoàn tất trong D4. Bộ lọc D4 một nguồn đã loại các mã dòng tạo trùng và ánh xạ không rõ. Mẫu số gồm cả khi phương pháp từ chối hoặc hòa ở hạng đầu. Có thêm độ phủ, độ chính xác có điều kiện và số ca thắng, thua, cùng đúng, cùng sai. Kiểm định nhị thức chính xác hai phía chỉ dùng các cặp một bên đúng. Không có cặp như vậy thì giá trị p để trống (`null`).

| Đầu vào trên cùng 14 hồ sơ dev | B1 | B5 | B6 | latest | last_return | B6 thắng / thua B5 |
|---|---:|---:|---:|---:|---:|---:|
| Truy vấn đã che theo D4 | 10 | 14 | 14 | 10 | 14 | 0 / 0 |
| Bỏ O_Returned | 10 | 10 | 8 | 10 | 0 đề xuất | 1 / 3 |
| Xóa OfferID, giữ EventID | 10 | 10 | 10 | 10 | 0 đề xuất | 0 / 0 |

Các ô đếm số hồ sơ đúng ở hạng đầu, trừ chỗ ghi số đề xuất. Không có bằng chứng về ưu thế của B6 trên dev. Đã xem dev khi thiết kế phép thử. Hai phép bỏ tín hiệu chỉ mô tả độ nhạy. Giữ nguyên tập chọn, ngân sách và trọng số. Không gộp các biến thể vào mẫu chính hoặc chọn biến thể thắng để báo kết quả. Tách đánh giá này khỏi kết luận symbolic và hiệu quả với người đọc.

Với ngân sách hai lượt tra trên mỗi truy vấn đã che, mô phỏng giải được 64/64 với chiến lược thích ứng, SQL thích ứng, checklist và fixed_return. Chiến lược fixed giải 60/64. Mỗi phương pháp dùng tổng cộng 128 lượt. Kho chứng từ mô phỏng được tạo từ dữ liệu đã biết, chưa đo khả năng lấy được chứng từ ngoài thực tế.

## Kiểm tra bản tại máy

Dùng PowerShell từ thư mục gốc, môi trường Python 3.11 của dự án và các thư viện trong [requirements-v33.txt](../requirements-v33.txt). Các dữ liệu ghim, mô hình, đầu ra và phiếu người đọc nằm ngoài gói mã nguồn. Cần môi trường và dữ liệu nền theo [v3.2](BPIC2017_WORKFLOW_V32.md) để chạy dev đầy đủ.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v34.py"
$root = "results/loan/workflow_v34"
$lock = "53874ad176126671be20fef75606af8ef30a85ecc83151a4d141c63aac2a0d03"
& $py -X utf8 $cli preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
& $py -X utf8 -m pytest qa/dev_loan_v34.py -q -s --tb=short
```

Khóa v3.4 kiểm tra cả chuỗi khóa qua v3.3 và ghim riêng mã, giao thức, kiểm thử và mã đóng gói mới. Lệnh kiểm tra dev riêng cần có cả `sample` và `dev/results` như bên dưới. Đã tạo sẵn các đầu ra này tại máy. `prepare`, `run` và `workflow` yêu cầu đích mới.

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
$copy = "results/loan/replay_v34"
& $py -X utf8 $cli workflow --events results/loan/qa_v2_dev/dev.parquet --out "$copy/sample" --lock-sha256 $lock
if ($LASTEXITCODE -ne 0) { throw "Workflow failed" }
foreach ($cmd in 'prepare','run','verify') {
    & $py -X utf8 $cli $cmd --split dev --root $copy --lock-sha256 $lock
    if ($LASTEXITCODE -ne 0) { throw "Dev $cmd failed" }
}
& $py -X utf8 $cli preflight --root $copy --lock-sha256 $lock
```

## Kiểm tra trên hồ sơ và chứng từ

Dùng `workflow --events <file.parquet> --out <thư_mục_mới>`. Lệnh `queue` với một lần chạy expert đã có cũng cần `--events` để xác minh tệp gốc. Nguồn và phiên bản được gắn lại theo vị trí và mã lần xuất hiện từ Parquet có cùng SHA-256, không ghép theo EventID trần. Nếu cung cấp, `source` và `version` phải là chuỗi không rỗng. Phiên bản cần có nguồn. Khi cả hai vắng mặt, giả định một nguồn BPIC. OfferID có phạm vi trong hồ sơ. Dữ liệu nhiều hệ thống cần ánh xạ OfferID về cùng quy ước trước khi nhập. Việc phục hồi nguồn áp dụng cho hàng đợi và các phép kiểm v3.4, không sửa lại các phép tính của bản expert v2 đã khóa.

Hai điểm khác nhau trong cùng bản ghi hoặc cùng nguồn, phiên bản và mốc của một offer được coi là mâu thuẫn. Khi khác lần đánh giá và chưa xác định được lần áp dụng, yêu cầu lịch sử đánh giá. Không tự chọn bản mới nhất. `certificate_check` lưu kết luận chung, lý do riêng và kết quả bỏ từng dòng. Kiểm tra bỏ một dòng chỉ đánh giá dư thừa cục bộ. `coordinator` lưu khác biệt phạm vi do sự kiện không xác định được thời gian. Không chuyển những trường này sang phiếu mù.

```powershell
$query = (Get-ChildItem "$root/dev/inputs/queries" -Filter *.json | Sort-Object Name | Select-Object -First 1).FullName
& $py -X utf8 $cli review-step --query $query --budget 2 --lock-sha256 $lock
& $py -X utf8 $cli limits --lock-sha256 $lock
```

Lặp lại `review-step` kèm `--answers <file.json>` chứa `uid` và mảng `answers` theo thứ tự, mỗi phần tử có `request` và `document`. Dùng `null` cho tài liệu không có và tính cả lượt hụt. Trường `next` là gợi ý tiếp theo. Nếu chưa có giờ chấp nhận thì menu chưa hiện các bản ghi tạo. Thêm `--require-crosscheck --budget 3` để yêu cầu biên nhận, cầu nối giao dịch và bản ký. Ba lượt chỉ đủ kiểm tra danh tính khi chưa có điểm, khi đó có thể cần thêm ngân sách để lấy điểm.

Nếu bản tạo có nguồn hoặc phiên bản, dùng đúng khóa `record/…` trong `record_scope` để gửi phản hồi. Không rút gọn khóa về EventID. Trong chế độ đối chiếu bắt buộc, một tài liệu đơn lẻ có thể đủ để bác dữ liệu sẵn có. Việc xác nhận đầy đủ vẫn cần các nguồn bắt buộc khớp nhau. Trong chế độ thông thường, khi đã biết cả giờ và chủ offer, chiến lược cố định bỏ qua việc xin lại biên nhận.

**Minimax là chế độ thử nghiệm theo mô hình**. Với truy vấn hai offer phù hợp, thêm `--alternatives --budget 3 --model independent --allocation-seed study1`. Chọn `symmetric` nếu xác suất có cầu nối và bản ký bằng nhau. Giữ nguyên seed, mô hình và ngân sách trong mọi lượt. Phân bổ theo truy vấn và seed, lưu xác suất chọn đầu tiên. Phải tuân theo thứ tự đã phân bổ. Mặc định luôn là bộ tra thích ứng. Không suy diễn chứng từ từ xác suất. Kết quả cận chỉ đúng trong mô hình hai bản tạo luôn có, các tài liệu nhất quán và mỗi lượt giá 1.

Trong `information_limits.alternative_sources`, từng kịch bản có tổng trọng số 128 từ 16 cấu hình, không dùng trọng số làm cỡ mẫu. Trên 27 kịch bản, mức hụt kỳ vọng lớn nhất của phối hợp đều là 16/128, mặc định 48/128. So sánh thêm lượt tra trong `expected` và `branches_R_B_S`.

## Nghiên cứu người duyệt hai lượt

Đặt bộ thí điểm tự nhiên và bộ thử thách vào hai thư mục riêng, dùng `--cohort natural` hoặc `--cohort challenge`. Cờ này chỉ gắn nhãn bộ hồ sơ do người nghiên cứu chuẩn bị. Không tự tạo gợi ý sai hoặc nhãn thật. Phải giữ riêng danh tính, phân công, kết quả tham chiếu, hàng đợi và phiếu người đọc. Phần mềm không thể xác minh người tham gia thực sự độc lập.

Mỗi hồ sơ có tối đa một nhiệm vụ tại mốc đầu có giờ. Nếu nhiều mốc cùng đứng đầu thì ghi vào `excluded_tied_first`. Với duy nhất một mốc không có giờ, phiếu chỉ hiện mốc đó. Số hồ sơ theo nhóm được ghi ở `stratum_sizes`. Mỗi phiếu trả lời phải giữ nguyên `study_id`, `phase` và `packet_id` khi các cột này xuất hiện. Hai lượt có thể chọn cùng đáp án trên đúng phiếu. Mã phiếu giúp phát hiện nhầm tệp, không chứng minh người đọc đã xem gợi ý.

1. Chạy `human-prepare` với `--queue`, `--out`, `--reviewers` gồm số người chẵn, hai `--references`, một `--adjudicator`, `--seed` và `--budget-seconds`. Tổng giây cho mỗi người ở mỗi nhánh chia đôi giữa lần đầu và xem lại. Lưu SHA-256 của thiết kế.
2. Hai người lập tham chiếu chỉ xem `reference_1` và `reference_2`, điền `answers.csv`. Các nhóm căn cứ thay thế được ngăn bằng dấu |. Trích cả cặp khi phản chứng hoặc mơ hồ phát sinh từ hai dòng. Chạy `human-adjudicate`, phân xử các câu hỏi, rồi `human-seal`. Cả hai dùng `--study` và `--design-sha256`. Lưu SHA-256 của gold.
3. Từng người đọc điền đúng thư mục `reader_N/period_M` trong lượt đầu và khai thời gian. Chạy `human-reveal` với hai tham số trên và `--gold-sha256`. Lệnh kiểm tra lượt đầu trước khi tạo `second`. Lưu SHA-256 phân bổ. Không chỉnh sửa lại phiếu đầu.
4. Gửi riêng đúng phiếu tương ứng trong `second` cho từng người theo kế hoạch nghiên cứu. Nhóm baseline được xem lại dữ liệu thô, nhóm hỗ trợ có thêm gợi ý. Sau khi điền xong, dùng `human-score` với các tham số như `human-reveal`, thêm `--allocation-sha256` và `--out <kết_quả.json>`. Kiểm tra thư mục phân xử phụ nếu có căn cứ chưa liệt kê.
5. Nếu báo cáo có `final=false`, gửi riêng gói `<kết_quả.json>.pending` cho người phân xử. Với từng `candidate`, điền đúng đáp án, lý do và nhóm dòng để chấp thuận. Nếu bác, ghi `reject` ở `answer`, giải thích ở `basis` và để trống `evidence_rows`. Ghim mã SHA-256 của tệp trả lời đã nhận. Gọi `human-finalize` như bên dưới. Lệnh đối chiếu lại báo cáo tạm, từng phiếu, căn cứ và quyết định, sau đó tạo tệp mới. Giữ nguyên báo cáo tạm và gold.
6. Báo hồ sơ giải đúng trên giờ được cấp, tỷ lệ phát biểu thiếu căn cứ trên toàn bộ hồ sơ và trên các hồ sơ có kết luận, số chuyển duyệt đúng và `label_reliance`. Báo cả tỷ lệ trên mọi cơ hội bất đồng đủ điều kiện lẫn trên những câu có trả lời lượt hai, cùng số lượt hết giờ. Tỷ lệ có mẫu số bằng 0 ghi `null`. Thời gian do người đọc tự ghi. Kết quả có cờ `pilot_only`, cần xác định cỡ mẫu và ngưỡng an toàn trước khi kết luận.

Ví dụ sau dùng các mã đã lưu riêng tại lúc khóa thiết kế, gold, phân bổ, báo cáo tạm và phiếu phân xử. Đổi đường dẫn theo nơi lưu nghiên cứu. Nếu `human-score` đã trả `final=true` thì bỏ qua lệnh này.

```powershell
$study = "results/loan/my_study_v34"
$report = "results/loan/my_scores_v34.json"
$opts = @("--study",$study,"--design-sha256",$designHash,"--gold-sha256",$goldHash,
          "--allocation-sha256",$allocationHash,"--provisional",$report,
          "--provisional-sha256",$reportHash,"--review-answers-sha256",$reviewHash,
          "--out","results/loan/my_final_v34.json","--lock-sha256",$lock)
& $py -X utf8 $cli human-finalize @opts
```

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
