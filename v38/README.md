# BPIC2017 v3.8 · Bằng chứng theo từng offer

[Giao thức](protocol.json) · [Khóa nguồn](lock.json) · [Hợp đồng quy tắc](../v37/contracts.json) · [Bản nền v3.7](../v37/README.md)

## Đọc đúng kết quả

V3.8 bổ sung kiểm theo đối tượng cho sáu quy tắc có quan hệ offer rõ ràng. Luồng 22 quy tắc và D4 của v3.7 vẫn ở nguyên vị trí cũ. Đầu vào là log và các hợp đồng đã kiểm với KG quy tắc. Mỗi hồ sơ tạo một đồ thị sự kiện trong bộ nhớ. Bộ kiểm symbolic tìm mốc kích hoạt, lần theo liên kết offer và kiểm thứ tự thời gian. Không dùng UML hay gọi LLM. MiniLM cục bộ chỉ sắp xếp tài liệu gợi ý khi mất OfferID.

Một cặp hồ sơ × quy tắc có thể chứa nhiều mốc. Mỗi mốc đều cần bằng chứng. `SATISFIED` là đạt trên vết, `VIOLATION` là có phản ví dụ theo quy ước log đóng, `UNKNOWN` là thiếu dữ kiện, `CONFLICT` là có mâu thuẫn, `INACTIVE` là không có mốc. Khi nhiều mốc cho kết quả khác nhau, ưu tiên lần lượt mâu thuẫn, phản ví dụ, chưa rõ rồi mới đạt. Luôn giữ kết quả từng mốc. Trên hồ sơ thiếu sự kiện, cần xác minh độ đầy đủ trước khi sử dụng kết luận. `legal_verdict` luôn để trống. Không suy ra vi phạm hay tuân thủ pháp luật từ quy tắc kỹ thuật.

| Mã | Điều kiện trên cùng offer |
|---|---|
| R04 | Ngay trước O_Created là O_Create Offer trong toàn bộ chuỗi hồ sơ |
| R05 | Sau mỗi O_Created có lần gửi |
| R07 | Trước mỗi O_Accepted có lần gửi |
| R09 | Sau mỗi O_Create Offer có lần gửi |
| R16 | Trước mỗi O_Cancelled có lần gửi cách tối đa 30 ngày, tính cả mốc đúng 30 ngày |
| R18 | Trước mỗi lần gửi có O_Create Offer với NumberOfTerms > 0 |

Mã sự kiện tạo offer phải khớp OfferID của sự kiện con trong cùng hồ sơ và nguồn. Mốc hoàn tất có thời gian UTC phân biệt. Bản sao giống nhau trên các trường quan sát được gộp, các dòng khác nội dung cùng EventID cần xác minh. R05 và R09 có thể cùng phản ánh một lần thiếu bằng chứng. Kênh chính chỉ dùng `O_Sent (mail and online)`. Kênh nhạy cảm `either` nhận thêm `O_Sent (online only)`. Không cộng số hồ sơ của hai kênh.

## Dùng trên log mới

Từ thư mục gốc, dùng Python 3.11 với `requirements-dev.txt` cho cả kiểm thử. Đặt tham số chung trước tên lệnh. Dấu khóa là SHA-256 sau khi chuẩn hóa LF. Dấu này bảo vệ tính tái lập, không thay quyền ghi tệp.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$pin = "93990ab7bb585a085e4d51626c4ade58ec5d0d07d5829486c5a56062895fe4c5"
$base = @("-X", "utf8", "-B", "-m", "v38", "--lock-sha256", $pin)
& $py @base check
$log = "results/loan/qa_v2_dev/dev.parquet"
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $log).Hash.ToLowerInvariant()
$screen = @("--log", $log, "--input-sha256", $hash, "--output", "results/loan/example_v38")
& $py @base screen @screen
& $py @base verify-screen @screen
```

`screen` nhận Parquet theo schema BPIC2017, với `case:concept:name`, `concept:name`, `time:timestamp` có múi giờ, `lifecycle:transition`, `EventID`, `OfferID`, `NumberOfTerms` và `CreditScore`. Dữ liệu thiếu được xử lý thận trọng. Tệp nguồn chính thức dành riêng cho lệnh thực nghiệm. Thêm `--neural` vào cả hai lệnh để dùng MiniLM đã ghim. Chế độ mặc định ưu tiên bản tạo gần nhất. Các ứng viên gợi ý không thay đổi kết luận.

- `cases.jsonl` chứa mã hồ sơ, từng kênh gửi, mốc, nhân chứng, dòng gốc và dấu dữ liệu. Chỉ số dòng Parquet bắt đầu từ 0.
- `queue.jsonl` nhóm yêu cầu lấy bằng chứng theo hồ sơ, kênh, offer hoặc dòng chưa định danh. Một yêu cầu có thể phục vụ nhiều quy tắc.
- `summary.json` thống kê riêng số hồ sơ, yêu cầu và trạng thái. Dữ liệu dẫn chứng thuộc hồ sơ nội bộ, cần kiểm soát truy cập.
- `manifest.json` lưu dấu từng tệp. Lệnh kiểm lại dựng lại đầu ra và đối chiếu. Mọi lệnh tạo kết quả cần thư mục mới.

## Tái lập trên dev

B1 sử dụng [bộ phân loại gốc của kienquang](https://github.com/kienquang/neuron_symbolic_MDE/tree/1310a415d62762b0df2e1bc46ebd0692ad97dd23) với AST tham chiếu, cho qua bước xét văn bản. Phép so sánh giới hạn ở bước kiểm log. Không tính chi phí sinh AST hay gọi dịch vụ. Bốn tệp có dấu riêng trong giao thức. Bản sao cục bộ tại `scratch/compare_1310a41_v37/upstream` đã có trên máy phát triển. Khi chuyển máy, lấy đúng commit vào thư mục mới và truyền `--upstream` trước tên lệnh.

```powershell
git clone --no-checkout https://github.com/kienquang/neuron_symbolic_MDE.git scratch/upstream-v38
git -C scratch/upstream-v38 checkout --detach 1310a415d62762b0df2e1bc46ebd0692ad97dd23
$other = @("--upstream", "scratch/upstream-v38")
```

ZIP chứa mã nguồn, quy tắc, kiểm thử và tài liệu. Log, mô hình, đầu ra cũ và bản sao GitHub nằm ngoài gói. Cần phục hồi `results/loan/qa_v2_dev/dev.parquet`, `results/loan/encoder` và các đầu ra dev cũ để chạy toàn bộ preflight. Xem [tái lập v3.7](../v37/README.md). Lệnh sau dùng bản sao GitHub mặc định. Nếu dùng bản clone mới thì chèn `@other` sau `@base`.

```powershell
& $py -X utf8 -B -m pytest -p no:cacheprovider -q v38/tests
& $py @base package
& $py @base preflight
```

Khi cần tạo kết quả mới ở vị trí khác, dùng các lệnh sau.

```powershell
$run = @("--root", "results/loan/replay_v38", "--profile", "dev")
& $py @base @run workflow
& $py @base @run benchmark
& $py @base @run preflight
& $py @base @run speed
```

`workflow` tạo hồ sơ và hàng đợi, đồng thời đối chiếu nhân chứng với bộ tham chiếu trên dev. `verify-workflow` và `verify` lần lượt dựng lại workflow và benchmark. `preflight` kiểm lại chuỗi cũ và cả hai đầu ra. `speed` chạy nóng, xoay thứ tự qua 7 vòng, đo riêng bộ nhớ Python bằng tracemalloc. Thời gian không gồm đọc Parquet, nạp mô hình, tính trước ma trận tương đồng hay dựng báo cáo. Bộ nhớ chưa gồm toàn bộ cấp phát native. Không so thời gian giữa hai máy.

## Đối chứng và nhiễu

| Phương pháp | Phạm vi |
|---|---|
| B1 | Bộ kiểm GitHub trên AST chuẩn |
| B2 | SQL cấp hồ sơ |
| B3 | Symbolic trên danh sách sự kiện |
| B4 | SQL ghép đúng offer, chính sách xử lý thiếu và xung đột riêng |
| B5 | KG cấp hồ sơ của v3.7 |
| B6 | KG theo offer, symbolic và thứ tự tìm tài liệu theo thời gian |
| B7 | Cùng bằng chứng với B6, xếp tài liệu bằng độ tương đồng tên hoạt động MiniLM |

B6 và B7 phải trả cùng chứng minh. Lợi ích của xếp hạng đo bằng tài liệu tìm được trong ngân sách, số lần mở và top-1, riêng với E03. Mỗi lần mở giả lập một tài liệu tạo offer và kiểm mã thật đã che. Không xem đó là thời gian người thật. Đối chiếu B4 để tách tác dụng của ngữ nghĩa đúng offer khỏi lựa chọn công nghệ KG.

- `smoke` có 21 kịch bản. `dev` có 101 kịch bản gồm một mốc sạch và 20 tổ hợp lỗi với cơ chế lấy mẫu × 5 mức 5%, 10%, 20%, 30%, 50%, seed 381. `full` có 301 kịch bản với thêm 382 và 383. Tỷ lệ tính trên sự kiện đủ điều kiện, làm tròn gần nhất. Các mức trong cùng seed, lỗi và cơ chế dùng tập lồng nhau.
- E01 ẩn kỳ hạn, E02 bỏ hẳn sự kiện, E03 ẩn OfferID, E07 ẩn thời gian. MCAR lấy ngẫu nhiên đều. MAR ưu tiên hồ sơ có nhiều sự kiện ngoài phạm vi gây lỗi. MNAR ưu tiên theo giá trị ẩn, loại sự kiện, nhóm định danh offer hoặc buổi trong ngày. Đây là mô phỏng có kiểm soát.
- E04 liên kết không tồn tại, E05 bản sao trùng, E06 cùng mã khác lifecycle, E08 trùng giờ với nguồn, E09 đảo thời gian, E10 xung đột điểm tín dụng, E11 thay hoàn tất bằng lập lịch, E12 liên kết sang offer khác có thật. E12 có thể không phân biệt được bằng log còn lại.
- Bộ tham chiếu trong `oracle.py` tính riêng từ log gốc. Các phương pháp chỉ nhận log đã biến đổi, đã đánh lại chỉ số dòng. Không dùng nhãn vi phạm pháp lý hay nhãn từ chính dự đoán. Dữ liệu gốc cũng có thể thiếu hoạt động ngoài log.

`dev/dev/metrics.json` có `all` cho cả mẫu và `affected` cho hồ sơ bị tác động. `ledger.jsonl` gắn từng biến thể với trạng thái và kịch bản để kiểm toán. Độ phủ là số kết luận trên cặp kích hoạt gốc. `overall_accuracy` chia số đúng cho toàn bộ cặp kích hoạt, `conditional_accuracy` chỉ xét các cặp có kết luận. `unsafe_per_claim` là số sai trên số kết luận. `unverified_pass_rate` tính cả trường hợp đoán đúng nhưng không còn đủ bằng chứng khẳng định. `avoidable_fraction` là cận dưới số từ chối có thể tránh trong các lần từ chối, chỉ tính khi mọi mốc dương gốc vẫn có chứng cứ đúng đối tượng. Không biến mẫu số 0 thành 0%.

Đối chiếu bằng chứng sạch chấp nhận bất kỳ nhân chứng đúng nào cho một mốc, tính exact match trên cặp có bằng chứng dương dự đoán hoặc tham chiếu. So sánh B5 với B6 bằng kiểm định nhị thức ghép cặp hai phía trên hồ sơ có ít nhất một xác nhận sai. So sánh thu hồi B7 trừ B6 ở E03 MCAR 20% bằng bootstrap 2.000 lần theo hồ sơ, lấy trung bình các seed có yêu cầu trong hồ sơ trước. Mọi kết quả dev chỉ phục vụ kiểm tra kỹ thuật.

## Tập chính thức do người nghiên cứu chạy

`heldout-test` kiểm lại dev trước, dùng hai giao thức lấy mẫu đã ghim, loại hồ sơ dev và các tập tham chiếu cũ. Chọn tối đa theo thiết kế 512 hồ sơ bằng thứ tự hash cố định, ghi rõ số loại do không thể xây tham chiếu sạch hoặc trùng vết sau đổi ID, không bù hồ sơ. Kiểm trên giao các quy tắc khi log đủ điều kiện, cần công bố cả số bị loại. Mẫu này không đại diện cho tình trạng thiếu tự nhiên của toàn bộ dữ liệu. Tệp Parquet chính thức theo đường dẫn v2, kiểm SHA-256. Chỉ chạy sau khi chốt thiết kế và giữ nguyên kết quả.

```powershell
$protocols = @("--review-protocols", "results/loan/art8_pilot_v1/packet/protocol.json", "results/loan/art8_holdout_v1/packet/protocol.json")
& $py @base heldout-test @protocols
& $py @base verify-heldout @protocols
```

## Pilot với người duyệt

Chỉ chuẩn bị gói thật sau khi có mã giao thức, người tham gia tự nguyện, phân quyền giữ dữ liệu và quy trình phù hợp với đơn vị nghiên cứu. Mỗi người có một bí danh riêng. Nhóm nghiên cứu giữ `design.json`, chỉ phát riêng từng tệp HTML. Mỗi người tự mở tệp trên máy, xem hướng dẫn, trả lời rồi tải JSON. Dòng trong biểu mẫu bắt đầu từ 1. Không gửi log ra ngoài qua ứng dụng. Các tệp là dữ liệu giả danh, vẫn cần bảo mật.

- Tối thiểu một bộ ba người tham gia, cộng hai người lập tham chiếu và một người xử lý bất đồng. Bộ ba là đơn vị cân bằng, không phải cỡ mẫu đã tính công suất. Mỗi người xem cùng bộ hồ sơ một lần. Mỗi câu xuất hiện một lần ở A, B và C trong một bộ ba. A xem log, B thêm trạng thái và lý do GitHub, C thêm kết quả cùng các dòng giải thích theo offer. Kết quả đo chung tác động của nội dung và cách giải thích.
- Số câu chia hết cho 6, mặc định 18, chia đều theo quy tắc. Kích hoạt lấy theo tên sự kiện trước khi biết đáp án. Hai người tham chiếu chỉ xem log. Người thứ ba xử lý câu bất đồng hoặc quá hạn. Câu chưa phân xử được không vào mẫu số chính xác, thời gian vẫn được tính.
- Tạo và khóa đáp án trước khi mở câu trả lời của nhóm tham gia. Giữ hai SHA-256 riêng bên ngoài thư mục. Phần mềm kiểm cấu trúc, giới hạn thời gian, mã câu và dấu tệp. Không xác thực danh tính, tính độc lập hay tính trung thực của đồng hồ trình duyệt. Số lần mở chi tiết là chỉ báo thao tác, khác với ngân sách mở tài liệu giả lập trong E03.
- Giới hạn 300 giây mỗi câu. Kết quả ghi ở `report/summary.json` theo điều kiện, gồm số đúng trên giờ báo cáo, số quá hạn, độ phủ, độ chính xác, tỷ lệ xác nhận nhầm và số lần mở. Giữ nguyên phiếu gốc để phân tích ghép theo cả người và hồ sơ. Đây là pilot, chưa có kết luận về lợi ích thực tế hay kích thước hiệu ứng.

Ví dụ PowerShell dưới đây dùng mã và bí danh minh họa. Thay bằng mã nghiên cứu và phân công thật. Chạy từng giai đoạn riêng.

```powershell
$pilot = "results/loan/pilot_v38"
& $py @base human-prepare --study $pilot --protocol-id PILOT01 --reviewers P001 P002 P003 --references P004 P005 P006 --size 18
# Giao riêng forms/P004.html và P005.html. Thu P004.json và P005.json vào references.
$design = Read-Host "SHA-256 design nhận lúc chuẩn bị"
$studyArgs = @("--study", $pilot, "--design-sha256", $design)
& $py @base human-adjudicate @studyArgs
# Nếu có bất đồng, giao adjudication/P006.html và thu references/P006.json.
& $py @base human-seal @studyArgs
# Giao riêng forms/P001.html đến P003.html rồi thu ba tệp JSON vào participants.
$gold = Read-Host "SHA-256 gold nhận lúc niêm phong"
& $py @base human-score @studyArgs --gold-sha256 $gold
```
