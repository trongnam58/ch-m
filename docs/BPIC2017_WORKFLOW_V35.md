# BPIC2017 v3.5 · Sổ tay vận hành và thực nghiệm

[CLI](../scripts/run_loan_v35.py) · [Giao thức](../configs/loan_v35_protocol.json) · [Khóa nguồn](../configs/loan_v35_lock.json) · [Hồi quy](../tests/test_v35_regression.py) · [Kiểm tra dev](../qa/dev_loan_v35.py) · [Bản đối chứng v3.4](BPIC2017_WORKFLOW_V34.md)

## Phạm vi

Lệnh `workflow` dựng đồ thị hồ sơ và chạy các quy tắc chuyên gia trên sáu nghĩa vụ đã mô hình hóa. Không cần gọi LLM. Với mỗi mốc chấp nhận, bộ kiểm truy tìm offer, thời điểm và dấu điểm có căn cứ. B6 chỉ xếp hạng ứng viên. KG và SQL thực hiện các phép nối riêng và dùng chung một số quy tắc về thời gian, trạng thái hoàn tất và lựa chọn lần đánh giá. [Bộ kiểm tham chiếu](../src/loan_v35/reference.py) kiểm các dòng nguồn trực tiếp. Kiểm sự đồng thuận chỉ cho biết tính nhất quán trong phạm vi được thử.

Trên mẫu dev 125 hồ sơ, 168 offer và 4.800 sự kiện, có 64 hồ sơ đủ điều kiện, 50 dấu dương, 14 bằng 0. 61 hồ sơ không có mốc chấp nhận hoàn tất có giờ. **Cả 1.008 thành phần pháp lý vẫn cần REVIEW.** Điểm 0 không tự chứng minh vi phạm. Thiếu log ngoài kỳ theo dõi vẫn cần chuyển yêu cầu cho con người. Giữ riêng ba báo cáo về tính đúng kỹ thuật, thời gian và độ an toàn của người duyệt, kết luận pháp lý.

## Kết quả xử lý 14 nhóm sau kiểm thử v3.4

Đối chiếu với [báo cáo QA v3.4](BPIC2017_V34_POSTLOCK_QA.md). Giữ nguyên mã và bài thử v3.4 để tái hiện kết quả cũ. Bộ hồi quy v3.5 giữ các phản ví dụ và đối chứng trên cùng dữ liệu tổng hợp.

| Nhóm trong báo cáo v3.4 | Quy tắc đã kiểm tra trên v3.5 |
|---|---|
| 1–3, 8 · [Chứng cứ](../tests/test_v35_evidence.py) | Một dòng đã hoàn tất có thể chứng minh liên kết ngay cả khi điểm nằm trên bản sao khác. Dòng chưa rõ trạng thái hoàn tất không tự chứng minh xung đột. Yêu cầu đầy đủ bao gồm cả điểm gốc và lịch sử đánh giá nếu còn thiếu cả hai. |
| 4–5, 9–10 · [Tra tài liệu](../tests/test_v35_acquisition.py) | Khi đối chiếu bắt buộc, kiểm riêng biên nhận và bản nối để phát hiện phản chứng trong ngân sách còn lại. Trường khuyết không được tự coi là mâu thuẫn. Kiểm lại mã giá khi xác định được mốc. Minimax đòi hai chủ phân biệt. |
| 6, 11–12 · [Phiếu và phân xử](../tests/test_v35_human.py) | Ghim cả mẫu phân xử gold, loại phiếu khác nghiên cứu. Xét đề nghị bổ sung ở cả hai lượt. Gộp bản sao mốc đầu có định danh và trùng mọi trường đã chiếu. Báo riêng các mốc đồng thời khác nhau. |
| 7, 13–14 · [Xác minh lại và xếp hạng](../tests/test_v35_workflow.py) | Dùng ứng viên cùng phạm vi nguồn và phiên bản khi nhận chứng từ. Giữ kiểm tra mã băm và giao dịch. Thống nhất mốc thời gian của last_return và fixed_return. Tách hồ sơ có ít nhất hai ứng viên đủ điều kiện khỏi cách đếm mọi dòng tạo. |

Trạng thái từ KG, SQL và tham chiếu khớp ở cả 10.440 tổ hợp hai dòng CREATE và 288 tổ hợp ba dòng CREATE. Số bất đồng trên lưới thứ hai giảm từ 16 xuống 0. [Bộ thử bổ sung](../tests/test_v35_differential.py) so sánh 6.000 lượt lấy mẫu có ba dòng tạo và 12.000 lượt có bốn dòng, dùng hạt giống ngẫu nhiên 935 và 452. Lấy mẫu có lặp nên không diễn giải tổng số lượt như số hồ sơ độc lập. Ngoài lưới còn có bốn ca điểm trái nhau và giờ bị thiếu. Cùng bản ghi có thể có mâu thuẫn điểm. Hai lần đánh giá khác bản ghi mà chưa đủ dữ kiện xác lập cùng thời điểm cần bổ sung chứng cứ.

Đã chạy 457 ca chuẩn, trong đó có 76 ca v3.5. Hai ca dev được chạy riêng. Tất cả đạt. Có một cảnh báo từ pm4py về trình đọc XES. Độ phủ kết hợp câu lệnh và nhánh của `src/loan_v35` là 86% khi chạy 76 ca v3.5 và hai ca dev. Riêng `release.py` đạt 69% trong lần đo này. Các lệnh preflight thực hiện ngoài pytest và chưa chạy tập dành riêng. [Kiểm tra phát hành](../tests/test_v35_release.py) dùng dữ liệu tự tạo để thử sửa truy vấn, sửa kết quả, đổi phạm vi phiếu, xác nhận thiếu chứng từ và phân xử riêng lượt đầu. Hai lệnh `verify` và `preflight` tái lập được đầu ra dev. Đối chiếu từng dự đoán với v3.4 cho cùng 64 hồ sơ cho kết quả giống nhau.

## Đánh giá đóng góp neural

Trong `dev/results/metrics.json`, xem `neural_study`. Chỉ tiêu chính là chênh lệch top-1 của B6 so với B5 trên cùng các truy vấn đã che, mỗi hồ sơ một lần, có ít nhất hai offer phân biệt với dòng tạo hoàn tất trước giờ ACCEPT trong D4. Bộ lọc D4 một nguồn đã loại các mã dòng tạo trùng và ánh xạ không rõ. Mẫu số gồm cả khi phương pháp từ chối hoặc hòa ở hạng đầu. Có thêm độ phủ, độ chính xác có điều kiện và số ca thắng, thua, cùng đúng, cùng sai. Kiểm định nhị thức chính xác hai phía chỉ dùng các cặp một bên đúng. Không có cặp như vậy thì giá trị p để trống (`null`). Dùng `ranking.competing` cho tiêu chí mới. `ranking.multi` giữ cách đếm cũ để đối chiếu. `neural_study.excluded_non_competing` là số hồ sơ không vào mẫu chính. Cùng giờ với mốc chưa đủ để coi là xảy ra trước mốc.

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
$cli = "scripts/run_loan_v35.py"
$root = "results/loan/workflow_v35"
$lock = "d7b8ca7192991050ebfd06d625d5c7c48014972372edcf8666d135842f3a6cfa"
& $py -X utf8 $cli preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
& $py -X utf8 -m pytest qa/dev_loan_v35.py -q -s --tb=short
```

Khóa v3.5 kiểm tra chuỗi khóa qua v3.4 và ghim riêng mã, giao thức, kiểm thử và mã đóng gói mới. Lệnh kiểm tra dev riêng cần có cả `sample` và `dev/results` như bên dưới. Đã tạo sẵn các đầu ra này tại máy. `prepare`, `run` và `workflow` yêu cầu đích mới.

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
$copy = "results/loan/replay_v35"
& $py -X utf8 $cli workflow --events results/loan/qa_v2_dev/dev.parquet --out "$copy/sample" --lock-sha256 $lock
if ($LASTEXITCODE -ne 0) { throw "Workflow failed" }
foreach ($cmd in 'prepare','run','verify') {
    & $py -X utf8 $cli $cmd --split dev --root $copy --lock-sha256 $lock
    if ($LASTEXITCODE -ne 0) { throw "Dev $cmd failed" }
}
& $py -X utf8 $cli preflight --root $copy --lock-sha256 $lock
```

## Kiểm tra trên hồ sơ và chứng từ

Dùng `workflow --events <file.parquet> --out <thư_mục_mới>`. Lệnh `queue` với một lần chạy expert đã có cũng cần `--events` để xác minh tệp gốc. Nguồn và phiên bản được gắn lại theo vị trí và mã lần xuất hiện từ Parquet có cùng SHA-256, không ghép theo EventID trần. Nếu cung cấp, `source` và `version` phải là chuỗi không rỗng. Phiên bản cần có nguồn. Khi cả hai vắng mặt, giả định một nguồn BPIC. OfferID có phạm vi trong hồ sơ. Dữ liệu nhiều hệ thống cần ánh xạ OfferID về cùng quy ước trước khi nhập. Việc phục hồi nguồn áp dụng cho hàng đợi và các phép kiểm v3.5, không sửa lại các phép tính của bản expert v2 đã khóa.

Hai điểm khác nhau trong cùng bản ghi hoặc cùng nguồn, phiên bản và mốc của một offer được coi là mâu thuẫn. Khi khác lần đánh giá và chưa xác định được lần áp dụng, yêu cầu lịch sử đánh giá. Không tự chọn bản mới nhất. `certificate_check` lưu kết luận chung, lý do riêng và kết quả bỏ từng dòng. Kiểm tra bỏ một dòng chỉ đánh giá dư thừa cục bộ. `coordinator` lưu khác biệt phạm vi do sự kiện không xác định được thời gian. Không chuyển những trường này sang phiếu mù. Với hai giá trị điểm khác nhau và thời gian chưa đủ để xác lập đồng thời, chỉ khẳng định mâu thuẫn điểm khi đã chứng minh hai dòng là cùng bản ghi. Trường `requests` cho biết việc cần làm trước. `minimal_requests` liệt kê các phương án bổ sung cho những thiếu hụt đã nhận diện.

```powershell
$query = (Get-ChildItem "$root/dev/inputs/queries" -Filter *.json | Sort-Object Name | Select-Object -First 1).FullName
& $py -X utf8 $cli review-step --query $query --budget 2 --lock-sha256 $lock
& $py -X utf8 $cli limits --lock-sha256 $lock
```

Lặp lại `review-step` kèm `--answers <file.json>` chứa `uid` và mảng `answers` theo thứ tự, mỗi phần tử có `request` và `document`. Dùng `null` cho tài liệu không có và tính cả lượt hụt. Trường `next` là gợi ý tiếp theo. Nếu chưa có giờ chấp nhận thì menu chưa hiện các bản ghi tạo. Thêm `--require-crosscheck --budget 3` để yêu cầu biên nhận, cầu nối giao dịch và bản ký. Ba lượt chỉ đủ kiểm tra danh tính khi chưa có điểm, khi đó có thể cần thêm ngân sách để lấy điểm.

Nếu bản tạo có nguồn hoặc phiên bản, dùng đúng khóa `record/…` trong `record_scope` để gửi phản hồi. Không rút gọn khóa về EventID. Trong chế độ đối chiếu bắt buộc, một tài liệu đơn lẻ có thể đủ để bác dữ liệu sẵn có. Việc xác nhận đầy đủ vẫn cần các nguồn bắt buộc khớp nhau. Trong chế độ thông thường, khi đã biết cả giờ và chủ offer, chiến lược cố định bỏ qua việc xin lại biên nhận. Khi chưa biết giờ chấp nhận, mã giá riêng của bản tạo có thể chưa hiển thị. Sau khi biết giờ, hệ thống từ chối mã ngoài phạm vi chưa xuất hiện trong menu. Nếu không thể xác minh mốc thì tài liệu nhận thủ công được ghi `unverified_anchor`. Luôn tính chi phí tài liệu đã mở.

**Minimax là chế độ thử nghiệm theo mô hình**. Với truy vấn hai offer phù hợp, thêm `--alternatives --budget 3 --model independent --allocation-seed study1`. Chọn `symmetric` nếu xác suất có cầu nối và bản ký bằng nhau. Giữ nguyên seed, mô hình và ngân sách trong mọi lượt. Phân bổ theo truy vấn và seed, lưu xác suất chọn đầu tiên. Phải tuân theo thứ tự đã phân bổ. Mặc định luôn là bộ tra thích ứng. Không suy diễn chứng từ từ xác suất. Kết quả cận chỉ đúng trong mô hình hai bản tạo luôn có, các tài liệu nhất quán và mỗi lượt giá 1.

Trong `information_limits.alternative_sources`, từng kịch bản có tổng trọng số 128 từ 16 cấu hình, không dùng trọng số làm cỡ mẫu. Mô hình `independent` có 27 kịch bản: mức hụt kỳ vọng lớn nhất của phối hợp là 16/128, của mặc định 48/128. Mô hình `symmetric` có 9 kịch bản: tương ứng 12/128 và 48/128. So sánh thêm lượt tra trong `expected` và `branches_R_B_S`.

## Nghiên cứu người duyệt hai lượt

Đặt bộ thí điểm tự nhiên và bộ thử thách vào hai thư mục riêng, dùng `--cohort natural` hoặc `--cohort challenge`. Cờ này chỉ gắn nhãn bộ hồ sơ do người nghiên cứu chuẩn bị. Không tự tạo gợi ý sai hoặc nhãn thật. Phải giữ riêng danh tính, phân công, kết quả tham chiếu, hàng đợi và phiếu người đọc. Phần mềm không thể xác minh người tham gia thực sự độc lập.

Mỗi hồ sơ có tối đa một nhiệm vụ tại mốc đầu có giờ. Với các bản sao cùng định danh và trùng mọi trường nguồn trên phiếu, giữ một mốc trên phiếu và đếm số bản gộp ở `duplicate_anchors_collapsed`. Hàng đợi vận hành giữ đủ dòng. Nếu các mốc đầu khác nhau hoặc không đủ định danh để gộp, đếm hồ sơ bị loại tại `excluded_tied_first`. Với duy nhất một mốc không có giờ, phiếu chỉ hiện mốc đó. Xem phân tầng ở `stratum_sizes`. Giữ nguyên các cột `study_id`, `phase`, `packet_id`, `snapshot` và các cột chỉ đọc. Các mã giúp phát hiện dùng nhầm phiếu. Chúng không thể chứng minh người đọc đã xem gợi ý.

1. Chạy `human-prepare` với `--queue`, `--out`, `--reviewers` gồm số người chẵn, hai `--references`, một `--adjudicator`, `--seed` và `--budget-seconds`. Tổng giây cho mỗi người ở mỗi nhánh chia đôi giữa lần đầu và xem lại. Lưu SHA-256 của thiết kế.
2. Hai người lập tham chiếu chỉ xem `reference_1` và `reference_2`, điền `answers.csv`. Các nhóm căn cứ thay thế được ngăn bằng dấu |. Trích cả cặp khi phản chứng hoặc mơ hồ phát sinh từ hai dòng. Chạy `human-adjudicate`, phân xử các câu hỏi, rồi `human-seal`. Cả hai dùng `--study` và `--design-sha256`. Lưu SHA-256 của gold.
3. Từng người đọc điền đúng thư mục `reader_N/period_M` trong lượt đầu và khai thời gian. Chạy `human-reveal` với hai tham số trên và `--gold-sha256`. Lệnh kiểm tra lượt đầu trước khi tạo `second`. Lưu SHA-256 phân bổ. Không chỉnh sửa lại phiếu đầu.
4. Gửi riêng đúng phiếu tương ứng trong `second` cho từng người theo kế hoạch nghiên cứu. Nhóm baseline được xem lại dữ liệu thô, nhóm hỗ trợ có thêm gợi ý. Sau khi điền xong, dùng `human-score` với các tham số như `human-reveal`, thêm `--allocation-sha256` và `--out <kết_quả.json>`. Kiểm tra thư mục phân xử phụ nếu có căn cứ chưa liệt kê.
5. Nếu báo cáo có `final=false`, gửi riêng gói `<kết_quả.json>.pending` cho người phân xử. Với từng `candidate`, điền đúng đáp án, lý do và nhóm dòng để chấp thuận. Nếu bác, ghi `reject` ở `answer`, giải thích ở `basis` và để trống `evidence_rows`. Ghim mã SHA-256 của tệp trả lời đã nhận. Gọi `human-finalize` như bên dưới. Lệnh đối chiếu lại báo cáo tạm, từng phiếu, căn cứ và quyết định, sau đó tạo tệp mới. Giữ nguyên báo cáo tạm và gold. Một tổ hợp hồ sơ, mốc và căn cứ giống hệt nhau chỉ cần một quyết định. Kết quả áp dụng cho cả hai lượt tương ứng. Khi chỉ lượt đầu cần phân xử thì vẫn phải hoàn tất bước này.
6. Báo hồ sơ giải đúng trên giờ được cấp, tỷ lệ phát biểu thiếu căn cứ trên toàn bộ hồ sơ và trên các hồ sơ có kết luận, số chuyển duyệt đúng và `label_reliance`. Báo cả tỷ lệ trên mọi cơ hội bất đồng đủ điều kiện lẫn trên những câu có trả lời lượt hai, cùng số lượt hết giờ. Tỷ lệ có mẫu số bằng 0 ghi `null`. Thời gian do người đọc tự ghi. Kết quả có cờ `pilot_only`, cần xác định cỡ mẫu và ngưỡng an toàn trước khi kết luận. Xem `initial_timeouts_by_arm` để báo số câu hết giờ lượt đầu. Các hồ sơ này có thể được xem lại ở lượt hai nhưng không tạo cơ hội đo thay đổi ý kiến.

Ví dụ sau dùng các mã đã lưu riêng tại lúc khóa thiết kế, gold, phân bổ, báo cáo tạm và phiếu phân xử. Đổi đường dẫn theo nơi lưu nghiên cứu. Nếu `human-score` đã trả `final=true` thì bỏ qua lệnh này.

```powershell
$study = "results/loan/my_study_v35"
$report = "results/loan/my_scores_v35.json"
$opts = @("--study",$study,"--design-sha256",$designHash,"--gold-sha256",$goldHash,
          "--allocation-sha256",$allocationHash,"--provisional",$report,
          "--provisional-sha256",$reportHash,"--review-answers-sha256",$reviewHash,
          "--out","results/loan/my_final_v35.json","--lock-sha256",$lock)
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
