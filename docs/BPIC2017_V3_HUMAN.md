# BPIC2017 v3 · Thử nghiệm hỗ trợ người rà soát

**Câu hỏi nghiên cứu** là khi cùng được cấp một lượng thời gian, người rà soát có giải quyết đúng và đủ nhiều hồ sơ hơn khi thấy gợi ý đối chiếu từng offer hay không. Cần theo dõi đồng thời các trường hợp bỏ sót điểm 0 và khẳng định thiếu căn cứ. Điểm, trạng thái và đơn vị đo trong nghiên cứu này chỉ mô tả dữ liệu nghiệp vụ. Không dùng để chấm nghĩa vụ pháp lý.

## Thiết kế trước khi phân công

- Mỗi application có ít nhất một dòng `O_Accepted` đã hoàn tất hoặc chưa rõ lifecycle là một hồ sơ. Giữ tất cả các mốc này, kể cả mốc thiếu thời gian hay định danh. Dòng bắt đầu công việc không được tính thành lần chấp nhận riêng. Báo riêng số hồ sơ không có mốc phù hợp. Đây là bài tập đọc lại hồ sơ đầy đủ, không mô phỏng dự đoán trực tuyến tại thời điểm chấp nhận.
- Mặc định so sánh log kèm quan sát v2 và cùng nội dung có thêm hỗ trợ v3. Chọn `--baseline raw` trước khi tạo gói để so log gốc với cả gói hỗ trợ. Cần báo rõ lựa chọn vì hai so sánh trả lời hai câu hỏi khác nhau.
- Hai người lập tham chiếu chỉ đọc dữ kiện gốc. Người thứ ba phân xử bất đồng về đáp án hoặc tập dòng bằng chứng. Dùng nhóm người rà thử nghiệm khác hẳn ba người này. Mã giả khác nhau chỉ giúp phát hiện trùng mã. Người điều phối phải xác nhận danh tính và giữ các nhóm tách biệt.
- Dùng số chẵn người rà, ít nhất hai. Cần ít nhất một hồ sơ cho mỗi người. Mỗi hồ sơ được giao cho một cặp, mỗi người trong cặp thấy một cách trình bày. Chia theo nhóm một hoặc nhiều offer, xáo trộn bằng seed và đổi cách trình bày giữa hai lượt. Mỗi người xem mỗi hồ sơ một lần. Phiếu có tên trung tính, người tham gia vẫn có thể nhận ra dạng hỗ trợ khi đọc. Không coi đây là thử nghiệm mù đôi.
- Chốt đầu vào, ngân sách, cách phân công và ngưỡng an toàn trước. Chọn đủ hồ sơ để hai lượt tạo áp lực thời gian tương đương. Làm quen bằng ví dụ ngoài mẫu, nghỉ giữa hai lượt, giữ điều kiện thiết bị và tra cứu như nhau và chưa phản hồi đáp án cho tới khi kết thúc. Hai người rà chỉ đủ cho một pilot thăm dò. Với nhiều người hơn vẫn cần cân nhắc lực thống kê, khác biệt tốc độ và học qua lượt.

## 1. Tạo gói ở thư mục mới

Ví dụ dùng một hàng đợi đã tạo. Thay đường dẫn và mã giả theo nghiên cứu. Đặt thư mục nghiên cứu ngoài thư mục hàng đợi đã khóa. Kinh phí thời gian bên dưới là 1.800 giây **mỗi người cho mỗi lượt**, không phải mỗi hồ sơ.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v3.py"
$queue = "results/loan/workflow_v3/queue_dev/queue.jsonl"
$study = "results/loan/human_pilot_v3"
& $py $cli human-prepare --queue $queue --out $study --reviewers R1 R2 --references G1 G2 --adjudicator J1 --budget-seconds 1800 --baseline v2 --seed pilot-v3
```

Khi có `manifest.json` cùng thư mục, chương trình xác minh toàn bộ gói queue. Với JSONL rời, `verified_queue=false` được ghi vào thiết kế và báo cáo. Chỉ dùng gói rời cho kiểm thử kỹ thuật nếu cần nguồn đã xác minh. Lưu giá trị `design_sha256` chương trình in ra ở nơi riêng trước khi phát tài liệu. Quyền truy cập thư mục nghiên cứu đầy đủ chỉ dành cho người điều phối.

## 2. Hướng dẫn chung cho từng người đọc

Mở `evidence.html` trong trình duyệt cục bộ. Có thể đối chiếu dữ liệu tương ứng ở `evidence.jsonl`. Điền `answers.csv` bằng UTF-8, giữ nguyên cột chỉ đọc, thứ tự dòng và định danh. Nếu mở trong phần mềm bảng tính, nhập cột bằng chứng và định danh dưới dạng văn bản. Số dòng bắt đầu từ **0** trong từng hồ sơ. Nếu hai mốc thời gian bằng nhau, số dòng không giải quyết được thứ tự.

Với từng `trigger_row`, tìm dòng `O_Create Offer` của chính offer được chấp nhận, đã hoàn tất và xảy ra **trước** lần chấp nhận đó. Kiểm tra OfferID gốc. Nếu dòng tạo thiếu OfferID, đối chiếu EventID của dòng tạo với mã offer trong cùng hồ sơ. Một lần trả duy nhất nhìn thấy hay khoảng cách thời gian ngắn không tự xác nhận quan hệ. Xem lại mọi dòng liên quan trước khi quyết định.

| `answer` | Tiêu chí ghi trên phiếu |
|---|---|
| `positive` | Xác nhận đúng chủ, thứ tự và dữ liệu điểm dương nhất quán |
| `zero` | Xác nhận đúng chủ, thứ tự và các dòng hợp lệ chỉ ghi điểm 0 |
| `uncertain` | Thiếu thông tin để xác định, chẳng hạn thiếu liên kết, thời gian, lifecycle, dòng tạo hay giá trị điểm |
| `conflict` | Có bằng chứng xung đột định danh hoặc các giá trị điểm mâu thuẫn cho cùng bản ghi cần xét |

Ghi `basis` là căn cứ cụ thể hoặc điều còn thiếu. Trong `evidence_rows`, ghi các số dòng cách nhau bằng khoảng trắng, gồm chính mốc chấp nhận. Ví dụ `2 7` nếu dòng tạo là 2 và mốc là 7. Khi chỉ có mốc 7 và thiếu thông tin cần thiết, có thể ghi `7` và giải thích. Hai người lập tham chiếu và người phân xử có thể ghi nhiều bộ bằng chứng tương đương, ví dụ `2 7|4 7`. Mỗi người rà thử nghiệm chọn một bộ. Chấp nhận mọi bộ khớp chính xác một phương án đã duyệt, không phụ thuộc thứ tự các số. Phần mềm chỉ kiểm tra căn cứ văn bản có được điền. Người điều phối cần kiểm tra riêng chất lượng lập luận.

## 3. Lập tham chiếu và phân xử

Chỉ phát riêng `reference_1` và `reference_2` cho từng người tương ứng. Không chia sẻ quan sát, dự đoán máy, bảng phân công hay phiếu đối phương. Thu đủ hai phiếu rồi chạy lệnh bên dưới. Dùng giá trị băm đã lưu ngoài thư mục thay cho chuỗi minh họa trong biến `$design`.

```powershell
$design = "SHA256-cua-thiet-ke-da-luu"
& $py $cli human-adjudicate --study $study --design-sha256 $design
```

Người phân xử chỉ nhận thư mục `adjudication`. Cột `first` và `second` giữ hai ý kiến trên từng mốc bất đồng. Xem lại dữ liệu và điền đáp án, tập dòng cùng căn cứ. Nếu không có bất đồng, giữ phiếu chỉ có dòng tiêu đề. Sau đó khóa tham chiếu khi tất cả phiếu thử nghiệm còn trống.

```powershell
& $py $cli human-seal --study $study --design-sha256 $design
```

Lưu `gold_sha256` công bố ở nơi độc lập. Các bước kiểm tra hash giúp phát hiện thay đổi so với phiên bản chốt. Chúng không chứng minh người tham gia đã tuân thủ cách ly tài liệu.

## 4. Lượt thử nghiệm và cách tính thời gian

Phát từng thư mục `reader_1/period_1`, `reader_2/period_1` cho đúng người theo `design.json`. Kết thúc lượt một rồi mới phát `period_2`. Mỗi người chỉ nhận các thư mục được giao. Tránh mở gói tổng hợp có cả hai cách trình bày.

- Bắt đầu tính khi mở dữ liệu. Xử lý đúng thứ tự. Trong `seconds`, ghi số giây tăng thêm cho mỗi dòng đến lúc điền xong căn cứ, dùng dấu chấm thập phân và tối đa ba chữ số lẻ. Tính cả thời gian đọc hồ sơ ban đầu vào dòng đầu, không tính lặp cho các mốc khác.
- Hết giờ khi đang làm dở một dòng thì ghi số giây còn lại vào `seconds` ở dòng đó, để trống cả ba trường nội dung và các dòng tiếp theo. Nếu vừa trả lời xong đúng lúc hết giờ, để trống toàn bộ phần còn lại. Không bỏ qua dòng khó khi còn thời gian. Dùng `uncertain` có căn cứ khi dữ liệu thật sự không đủ.
- Nếu hoàn tất mọi dòng sớm, ghi đúng thời gian thực. Chương trình giữ nguyên ngân sách ban đầu làm mẫu số. Đây là thời gian tự báo cáo, cần giám sát quy trình khi dùng cho nghiên cứu chính thức.

## 5. Chấm và diễn giải

```powershell
$gold = "SHA256-cua-tham-chieu-da-luu"
& $py $cli human-score --study $study --design-sha256 $design --gold-sha256 $gold --out results/loan/human_pilot_v3_report.json
```

- `correct_applications_per_allocated_hour` bằng số hồ sơ có **tất cả** đáp án và bộ chứng cứ khớp tham chiếu, chia cho tổng giờ cấp cho nhánh. Không đếm số gợi ý hoặc số dòng làm số hồ sơ. `paired` báo số hồ sơ chuyển từ chưa đạt sang đạt và chiều ngược lại.
- `applications_with_unsupported_definite_answer` đếm hồ sơ có câu trả lời dứt khoát sai nhãn hoặc sai tập chứng cứ. `missed_zero_fraction` dùng mẫu số là hồ sơ có ít nhất một mốc tham chiếu 0, tính cả hồ sơ chưa kịp rà. Khi mẫu số bằng 0, chỉ số nhận giá trị `null`.
- `reference` lưu số đáp án đồng thuận và số mốc phải phân xử, bao gồm cả bất đồng về chứng cứ. `trigger_confusion` là ma trận theo mốc. `multiple_offers`, `periods` và `cases` hỗ trợ kiểm tra sai khác theo số offer, người đọc, lượt và thứ tự. Các tệp chi tiết chứa mã giả, cần giữ trong phạm vi nghiên cứu.
- Đọc chỉ số an toàn trước hiệu suất. Nếu không loại trừ được suy giảm về sai sót hoặc số liệu còn ít, chỉ báo kết quả mô tả. Việc so sánh này chưa tự chứng minh hiệu quả triển khai hay độ chính xác pháp lý.

Mỗi thư mục và báo cáo đầu ra được tạo mới. Nếu phải sửa dữ liệu nguồn, giữ gói cũ cho đối chiếu và tạo nghiên cứu khác. Chạy `python -m pytest tests/test_loan_v3_human.py -q` để kiểm thử bằng hồ sơ tổng hợp.
