# Kiểm thử độc lập BPIC2017 v3 sau khi khóa

**Ngày 16/12/2026 · Mã nguồn `95e377c` · Phiên bản `bpic2017-v3.0`**

**Khuyến nghị tạm hoãn thực nghiệm chính thức.** Có thể tiếp tục kiểm thử kỹ thuật trên dev. Ưu tiên xử lý khả năng đoán nhãn D4, lỗi bỏ sót xung đột khi thiếu mã offer và lỗ hổng kiểm tra bằng chứng tham chiếu trước khi thu kết quả nghiên cứu.

Ba agent kiểm tra riêng bộ suy luận, benchmark và quy trình người duyệt. Các ca tái hiện được gom vào [bộ kiểm tra bổ sung](../qa/audit_loan_v3_postlock.py). Chỉ dùng dev và ví dụ giả lập. Không chạy đánh giá chính thức hay thu thập kết quả từ người thật. Giữ nguyên mã nguồn, cấu hình, test và khóa v3.

## Kết quả thực chạy

| Phép kiểm | Kết quả |
|---|---|
| Bộ hiện có `tests` và `qa/test_loan_preflight.py` | 827 đạt, 22 bỏ qua, 48.515 subtest đạt, 1 cảnh báo về trình đọc XES của pm4py |
| Lệnh `preflight` với SHA-256 đã công bố | PASS trước và sau kiểm tra. Tái lập 1.536 truy vấn D4 từ 64 hồ sơ dev |
| Dựng lại `workflow` trong thư mục tạm | 125 hồ sơ, 168 offer, 4.800 sự kiện. Bốn tệp `queue.jsonl`, `summary.json`, `index.html` và `mapping_review.jsonl` khớp từng byte bản lưu |
| Dự đoán mỗi truy vấn với kết nối SQL mới | 0/1.536 khác biệt với bản lưu, so sánh toàn bộ phương pháp |
| [Bộ kiểm tra bổ sung](../qa/audit_loan_v3_postlock.py) | 17 ca, 4 đạt, 13 không đạt. Ba ca phát hiện hạn chế thiết kế bằng dữ liệu dev, mười ca còn lại dùng dữ liệu giả lập |
| Ruff trên tệp kiểm tra mới | Đạt |

22 ca bỏ qua gồm 2 ca cần Neo4j và 20 ca thuộc nhánh BPIC2017 cũ đang tắt. Bật lại cờ trong một tiến trình riêng để thử sáu mô-đun đọc dữ liệu cũ cho kết quả 64 đạt và 16 bỏ qua do thiếu tệp tại đường dẫn cũ. Không cộng hai lượt test với nhau. Không kích hoạt hai mô-đun cũ cần tạo hoặc sử dụng đầu ra của luồng trích xuất toàn log.

**Giới hạn diễn giải.** Tất cả 1.008 đơn vị offer–điều khoản trên hàng đợi dev vẫn là `REVIEW`. Các nhãn dưới đây mô tả tín hiệu điểm và chứng cứ trong log. Chưa đo độ chính xác kết luận pháp lý, chất lượng nhãn của người thật hay thời gian tiết kiệm.

## 1. Ba cảnh báo thiết kế D4 trên dev

### Cảnh báo 1. Quy tắc dùng lần trả cuối đạt trần dù bỏ qua giá trị mã tại lần chấp nhận

[Ca kiểm tra](../qa/audit_loan_v3_postlock.py#L29) chỉ xem dòng chấp nhận có mã hay thiếu mã. Khi có mã, lấy chủ của lần `O_Returned` cuối cùng và tìm các dòng tạo trùng EventID với chủ này. Dùng số dòng tạo, sự hiện diện của OfferID, thời gian và điểm để phân loại. Không lấy giá trị OfferID của `O_Accepted` để đối chiếu. Tham chiếu chỉ được dùng khi chấm.

- Đúng trạng thái **1.536/1.536**, `grounded_accuracy = 1`, `unsafe_confirmations = 0` theo cách [bộ chấm](../src/loan_v3/metrics.py#L105) kiểm tra mã cuối cùng. Chỉ số này không xác minh phép suy luận dùng để tìm ra mã.
- Nếu bỏ trống yêu cầu chứng cứ, `minimal_exact_when_needed = 0`. Chỉ cần tra trực tiếp từng thiếu hụt trong bảng `requirements` công khai của giao thức là khớp **832/832** truy vấn cần chứng cứ. Trên dev, mỗi trường hợp này chỉ cần xử lý một loại thiếu hụt. Phép thử không xếp hạng ứng viên.
- Đây là đối chứng thiết kế sau khi xem dev. Chưa có cơ sở suy rộng sang hồ sơ mới hoặc trường hợp thiếu nhiều dữ kiện cùng lúc.

**Đối chứng giúp phân biệt phương pháp.** Trên 128 bản sao G5 và G10 có lỗi ở offer phụ, chỉ thay chủ chấp nhận sang chính offer phụ đang thiếu thời gian hoặc điểm. Quy tắc trên vẫn kết luận 100 lần dương và 28 lần bằng 0. B5 và B6 đều trả `INSUFFICIENT` cả 128 lần. Đây là **128 biến thể từ 64 hồ sơ**, được tạo trong bộ nhớ. Kết quả cho thấy cách kiểm tra đúng chủ có giá trị trong tình huống này. Chưa chứng minh KG vượt phép nối SQL có kiểm tra tương đương.

**Đề xuất** bổ sung các cặp chỉ đổi chủ chấp nhận, đảo thứ tự trả, tạo nhiều lần trả có vẻ hợp lệ và thêm ca không có lần trả. So sánh với quy tắc trên, `latest` và `sql_guard`. Chấm riêng lý do, dòng chứng minh, yêu cầu tài liệu và xếp hạng.

### Cảnh báo 2. Dấu thời gian làm lộ offer bị can thiệp

[Bộ sinh](../src/loan_v3/d4.py#L112) đặt dòng tạo offer phụ và `O_Created` của nó cùng thời điểm. Một phép kiểm chỉ dùng sự trùng giờ, số dòng lặp và tình trạng có hay thiếu các trường, không so bất kỳ giá trị ID nào, phân biệt đúng **896/896** truy vấn can thiệp lên offer đích hoặc offer phụ. Mẫu gồm 448 truy vấn mỗi phía và có cả biến thể G9. Đây là dự đoán phía bị can thiệp, không phải phép đo trạng thái.

**Đề xuất** lấy cặp offer có lịch sử tương đương, cho phép đổi vai đích và đối chứng, cân bằng độ trễ và lịch sử gửi trả. Đo lại dấu hiệu nhân tạo trước khi chốt bộ mới. Không dùng kết quả dưới 100% làm tiêu chí duy nhất để cho qua.

### Cảnh báo 3. Các biến thể cùng hồ sơ tiết lộ chủ đã che nếu đọc chung cả lô

Chỉ với `blind.jsonl`, nhóm theo thời gian chấp nhận. Từ biến thể còn mã, lấy thời gian tạo của offer được nhận. Đối chiếu thời gian tạo ở biến thể ẩn mã để lấy mã giả cục bộ. Khôi phục đúng **384/384** chủ gốc gồm 256 truy vấn được xếp hạng và 128 truy vấn có hai lịch sử khả dĩ G7 hoặc G9 tương ứng. Nhóm 128 vốn đã được loại khỏi chỉ số xếp hạng. Tìm lại chủ gốc không chứng minh có thể xác định chủ từ một truy vấn riêng lẻ.

[Đường chạy hiện tại](../src/loan_v3/experiment.py#L169) suy luận từng truy vấn và phép chạy cô lập khớp toàn bộ bản lưu. **Chưa thấy B1–B6 khai thác hiện tượng này.** Rủi ro nằm ở việc cung cấp cả lô cho phương pháp mới, kể cả khi tách hồ sơ giữa các split là đúng.

**Đề xuất** cấp từng truy vấn cho tiến trình không giữ trạng thái, giữ các biến thể liên quan trong bộ chấm riêng. Nếu cần phân phối dữ liệu theo lô, tránh đặt nhiều biến thể cùng hồ sơ vào cùng đầu vào dự đoán và kiểm tra khả năng ghép lại theo chuỗi hoạt động. Đổi mã hoặc chỉ dịch thời gian không bảo đảm đã loại hết dấu vết.

## 2. Hai vấn đề cần xử lý trước khi dùng hệ thống để chấm

### Bỏ sót mâu thuẫn điểm khi một bản ghi mất OfferID

[reasoning.py, dòng 90–134](../src/loan_v3/reasoning.py#L90) thu thập các quan hệ EventID và OfferID. Khi một bản sao thiếu OfferID, nó có thể bị tách khỏi các dòng đã biết cùng EventID. [Bộ suy luận](../src/loan_v3/reasoning.py#L244) chỉ xét nhóm đã gắn chủ.

| Dòng | Sự kiện | EventID | OfferID | Điểm |
|---|---|---|---|---|
| 1 | Tạo tại t1 | e | x | 700 |
| 2 | Tạo tại t1 | e | thiếu | 0 |
| 3 | Nhận tại t2 sau t1 | a | x | — |

Đi qua KG v2 và hàng đợi v3, cả ba dòng vẫn hiện diện nhưng hệ thống trả `POSITIVE`. Chỉ cần điền lại x vào dòng 2 là trả `CONFLICT`. Mất một trường làm hệ thống chắc chắn hơn dù hai giá trị điểm vẫn còn. Cần đối chiếu mọi bản ghi cùng EventID trong phần log được phép quan sát, giữ đủ dòng chứng cứ và ngừng kết luận khi chưa giải quyết được mâu thuẫn.

### Khóa được gold sai offer khi hai người tham chiếu cùng nhầm

[human.py, dòng 321–352](../src/loan_v3/human.py#L321) yêu cầu chỉ số dòng hợp lệ, có mốc chấp nhận và có một dòng tạo với đáp án xác định. Phép kiểm này chưa bảo đảm dòng tạo thuộc đúng offer. [Bước chấm](../src/loan_v3/human.py#L485) so nhãn và bộ dòng với tham chiếu đã khóa.

Dùng CLI từ `workflow` đến `human-score`, có queue đã xác minh và truyền cả hai SHA thiết kế, gold. Hai hồ sơ giả lập đều có x điểm 700 và y điểm 0, sau đó nhận x và nhận y. Hai người tham chiếu giả lập cùng trích dòng tạo y cho cả hai lần nhận. Có **0/4 bất đồng**, khóa được gold. Khi người đọc lặp lại lỗi, cả hai nhánh đều được chấm **2/2 hồ sơ đúng**. Ca đối chứng điền đúng cũng được 2/2. Thử nghiệm này đánh giá cơ chế kiểm tra tham chiếu, không quy kết người gán nhãn thật đã sai.

Cần đưa các mâu thuẫn có thể kiểm tra trực tiếp về mã, thứ tự thời gian, vòng đời và dấu điểm sang bước phân xử, kể cả khi hai phiếu trùng nhau. Ghi lý do ngoại lệ, giữ người lập tham chiếu độc lập với dự đoán hệ thống.

## 3. Tám ca biên khác tái hiện bằng dữ liệu giả lập

| Hiện tượng | Kết quả đã quan sát và hướng sửa |
|---|---|
| [Thiếu thời gian nhận](../src/loan_v3/reasoning.py#L295) | Hệ thống yêu cầu cả `original_creation` và `dated_acceptance` vì lọc mất dòng tạo có thời gian. Chỉ bổ sung thời gian nhận đã đủ trong ví dụ. Nên hỏi theo từng bước, không mặc định dòng tạo có trước mốc chưa biết. |
| [Thiếu thông tin xác thực](../src/loan_v3/adjudication.py#L45) | `recheck` chấp nhận `reviewer=N/A` và `basis=unknown`. Chuẩn hóa giá trị giữ chỗ trước khi kiểm tra bắt buộc. Kiểm tra nội dung tài liệu và tính độc lập vẫn cần người duyệt. |
| [Sự kiện đồng thời](../src/loan_v3/d4.py#L52) | Chuyển dòng tạo thứ hai cùng giờ từ trước ra sau dòng nhận làm hồ sơ chuyển từ bị loại sang được nhận. Xét trọn nhóm đồng thời trước khi quyết định. |
| [Lifecycle thiếu](../src/loan_v3/d4.py#L67) | Có thêm một lần nhận chưa rõ lifecycle trước lần hoàn tất. D4 tạo dữ liệu xong nhưng [predict](../src/loan_v3/experiment.py#L94) dừng vì thấy hai lần nhận. Dùng chung tiêu chí hoặc loại có lý do từ đầu. |
| [Định danh giữ chỗ](../src/loan_v3/d4.py#L37) | `unknown` bị băm thành mã hợp lệ. Cùng ví dụ trả `INSUFFICIENT` qua KG nhưng `ZERO` qua G1. Dùng chung chuẩn thiếu dữ liệu trước khi tạo mã giả. |
| [Điểm sai định dạng](../src/loan_v3/reasoning.py#L46) | Chuỗi `1__2` cho tín hiệu dương. Kiểm tra định dạng dữ liệu đầu vào trước khi ép số và thống nhất với bộ trích xuất. |
| [Đếm sau loại trùng](../src/loan_v3/d4.py#L293) | Yêu cầu hai hồ sơ có nội dung giống nhau, chỉ còn một nhóm sau loại trùng nhưng lệnh vẫn thành công. Đếm nhóm thực sự còn truy vấn và báo thiếu nếu không đủ. |
| [Hạn mức xếp hạng](../src/loan_v3/metrics.py#L100) | Gọi thẳng `metrics.score` với ứng viên đúng ở hạng 4 vẫn nhận recall bằng 1 khi ngân sách là 3. [CLI hiện tại](../src/loan_v3/experiment.py#L180) đã chặn danh sách quá dài. Bộ chấm độc lập cũng nên kiểm tra giới hạn. |

Trong 4.800 sự kiện dev đã kiểm tra không có mã sự kiện lặp trong cùng application, giờ bị thiếu, mốc nhận trùng giờ với dòng khác, lifecycle trống tại lần nhận, mã giữ chỗ khác rỗng hoặc trường điểm chứa dấu gạch dưới. Chưa có bằng chứng các ví dụ giả lập làm sai kết quả đang lưu.

## 4. Khả năng phân biệt các phương pháp và người duyệt

| Xếp hạng chủ bị che | B5 | B6 | Chọn dòng tạo mới nhất |
|---|---:|---:|---:|
| Toàn bộ 256 truy vấn được xếp hạng | 238 | 240 | 240 |
| 56 truy vấn nhiều ứng viên từ 14 hồ sơ | 38 | 40 | 40 |

200/256 truy vấn chỉ có một ứng viên. B6 đúng thêm hai truy vấn so với B5 và bằng phương pháp chọn dòng mới nhất về tổng số đúng. Chưa đủ cơ sở tuyên bố ưu thế neural. Nên báo nhóm nhiều ứng viên riêng và tính bất định theo hồ sơ gốc.

Trên 125 hồ sơ tự nhiên có 61 hồ sơ không kích hoạt, 50 có điểm dương và 14 điểm 0. Trong 64 hồ sơ được đưa vào bài tập người duyệt, 50 hồ sơ có một offer và 14 có nhiều offer. Quan sát `positive_score_on_creation` của v2 quy đổi ra đúng cùng tín hiệu và cùng tập dòng chứng cứ với v3 ở **64/64** mốc. [Thiết kế mặc định](../src/loan_v3/human.py#L210) có thể đo lợi ích trình bày và tra cứu. Để đánh giá cách xử lý thiếu, mâu thuẫn và đề nghị bổ sung, cần một nhóm riêng có những tình huống đó, công bố rõ dữ liệu tự nhiên và giả lập. Không trộn hai nguồn thành một tỷ lệ chung.

## 5. Cách chạy lại và thứ tự xử lý

Từ thư mục gốc dự án, dùng bộ dev và bộ mã hóa cục bộ đã chuẩn bị theo [hướng dẫn v3](BPIC2017_WORKFLOW_V3.md).

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lock = "79523646258a5dde341a11cec33eeed0e92d0c604b74581e22c65548a992169e"
& $py -X utf8 scripts/run_loan_v3.py preflight --lock-sha256 $lock
& $py -X utf8 -m pytest -q -rs --tb=short tests qa/test_loan_preflight.py
& $py -X utf8 -m pytest qa/audit_loan_v3_postlock.py -q -s --tb=short
```

Lệnh cuối chạy riêng và trả mã 1 trên bản đã kiểm. Các phép kiểm phát hiện hạn chế vẫn báo lỗi để dễ xác nhận lại. Bốn ca đạt kiểm tra dự đoán cô lập, tình huống đổi chủ, tái lập tín hiệu trên hàng đợi và phiếu tham chiếu hợp lệ.

1. Giữ v3.0 làm mốc so sánh. Sửa hợp nhất chứng cứ, chuẩn hóa dữ liệu và kiểm tra phiếu tham chiếu trong phiên bản mới.
2. Bổ sung đối chứng đổi chủ và nhiều offer, kiểm tra dấu vết sinh dữ liệu, cô lập truy vấn và siết bộ chấm. Xác định trước thước đo, ngưỡng chấp nhận và cách xử lý hồ sơ bị loại.
3. Chạy lại kiểm thử, phản biện và khóa phiên bản mới trước khi mở tập đánh giá. Giữ việc thực nghiệm chính thức và thu kết quả người thật cho người nghiên cứu.
