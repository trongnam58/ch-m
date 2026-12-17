# Kiểm thử độc lập sau khi khóa BPIC2017 v3.1

**16/12/2026 · Bản làm việc v3.1 · Git HEAD `95e377c`**

**Khuyến nghị tạm hoãn thực nghiệm chính thức** nếu mục tiêu là đo lợi ích của việc chọn chứng cứ thích ứng hoặc tác động lên người duyệt. Bản hiện tại tái lập được kết quả kỹ thuật. Phép so sánh trên dev chưa phân biệt được các phương pháp chính. Quy trình lập tham chiếu có thể chấm sai một câu trả lời có đủ căn cứ.

Ba agent kiểm tra độc lập thiết kế thí nghiệm, suy luận trên đồ thị và quy trình người duyệt. [Bộ kiểm thử bổ sung](../qa/audit_loan_v31_postlock.py) chỉ dùng dev, mẫu hàng đợi và dữ liệu giả lập. Giữ nguyên mã chạy, giao thức, bản khóa và gói phát hành. Chưa mở tập đánh giá chính thức hay thu phiếu người thật.

## Kết quả thực chạy

| Phép kiểm | Kết quả |
|---|---|
| Bộ hiện có trong `tests` và `qa/test_loan_preflight.py` | 244 đạt, 0 bỏ qua, 1 cảnh báo của pm4py về trình đọc XES |
| `preflight` với SHA-256 đã công bố | Đạt, `saved_results_verified=true`, 64 hồ sơ dev và 40 cặp tổng hợp |
| Tính lại trường `assistance` của hàng đợi mẫu | Khớp 125/125 hồ sơ, 168 offer, 4.800 sự kiện |
| Gói `archive/bpic2017-workflow-v3.1.zip` | 114/114 tệp khớp bản làm việc sau chuẩn hóa xuống dòng |
| Kiểm thử bổ sung | 22 ca, 5 đạt và 17 không đạt. Ruff đạt trên tệp kiểm thử mới |

**Cách đọc số liệu.** 17 ca không đạt gồm 2 tiêu chí thiết kế, 8 ca về chứng cứ và định danh, 2 ca về phép chấm và số học, 5 ca về phiếu và gold. Nhiều ca có cùng nguyên nhân. Năm ca đối chứng đạt gồm tái lập hàng đợi, đổi thứ tự sự kiện tổng hợp, hai kiểu đối chiếu mã giao dịch hợp lệ và chấm phiếu đúng.

Hàng đợi có 50 tín hiệu `POSITIVE`, 14 `ZERO` và 61 `NOT_ACTIVATED`. Toàn bộ 1.008 đơn vị offer–nghĩa vụ vẫn ở trạng thái `REVIEW`. Các số liệu giải quyết hồ sơ dưới đây chỉ đo việc xác minh offer được nhận và dấu điểm trên dòng tạo. Chưa đo độ chính xác pháp lý hay thời gian người thật tiết kiệm được.

## P0 · Phép đo lợi ích của việc chọn tài liệu

Đối chiếu từng trường của kết quả chính sách, gồm thứ tự yêu cầu, mã băm của phản hồi, trạng thái sau mỗi lượt, mã offer cuối cùng, lý do dừng và chi phí.

| Chính sách | Trùng toàn bộ kết quả với `adaptive` | Giải quyết đúng | Lượt mở | Chuyển duyệt |
|---|---:|---:|---:|---:|
| `adaptive` | 64/64 | 64 | 128 | 0 |
| `adaptive_sql` | 64/64 | 64 | 128 | 0 |
| `checklist` | 64/64 | 64 | 128 | 0 |
| `fixed_return` | 64/64 | 64 | 128 | 0 |
| `fixed` | 60/64 | 60 | 128 | 4 |

[Bộ chọn mẫu](../src/loan_v31/dataset.py#L38) yêu cầu biết mốc chấp nhận, chủ offer và dòng tạo hợp lệ có điểm. [Bước che](../src/loan_v31/dataset.py#L81) ẩn chủ tại mốc và toàn bộ điểm. [Kho tài liệu mô phỏng](../src/loan_v31/acquisition.py#L28) lấy lại các trường từ chính bản gốc. Trên dev, cả 64 lượt đều mở biên nhận rồi mở dòng tạo đúng offer. [Checklist](../src/loan_v31/acquisition.py#L197) cũng đọc kết quả biên nhận để chọn dòng tạo. Đối chứng theo lần trả cuối tình cờ chọn đúng cả 64. Bốn ca chênh với `fixed` chỉ chứng minh khác biệt so với quy tắc cố định đó trên dev.

Trên 14 hồ sơ nhiều offer, B5, B6 và quy tắc chọn lần trả cuối cùng đều đứng đầu đúng 14/14, chọn dòng tạo gần nhất đúng 10/14. Quy tắc nhìn điểm dương cũng đúng 14/14 nhưng có thêm dữ kiện. Cần báo riêng kết quả này.

**Trước khi khóa lại**, giữ dev tự nhiên để đo phạm vi và độ tin cậy. Tách thí nghiệm cơ chế có biên nhận vắng hoặc thiếu trường, nhiều đường tra, phản chứng, chi phí khác nhau và ca không thể giải quyết. Cho các phương pháp cùng tập thông tin ban đầu, cùng tài liệu có thể mở và cùng ngân sách. Đếm bao nhiêu hồ sơ có quyết định tra khác nhau trước khi so tỷ lệ giải quyết đúng, khẳng định thiếu căn cứ và chi phí theo hồ sơ. Báo kết quả hòa nếu các quyết định vẫn trùng nhau. Chốt trước cách lấy mẫu và không chọn ca theo phương pháp thắng.

## P1 · Những tình huống cần xử lý trước khi thu kết quả

### 1. Bộ tổng hợp có thể được giải bằng vị trí dòng

[Bộ sinh 40 cặp](../src/loan_v31/benchmark.py#L68) cố định thứ tự hai nhóm tạo và gửi. Một đối chứng đọc mã offer tại lần chấp nhận và `O_Created` đầu tiên, rồi chọn dòng tạo theo vị trí, có thể bỏ qua EventID của mọi dòng `O_Create Offer`. Thử lại sau khi xen kẽ thời điểm của hai offer, giữ quan hệ tạo trước gửi và gửi trước trả ở các mốc quan sát được. Chỉ đổi lịch các ca tổng hợp, giữ nguyên biến thể thiếu hoặc mâu thuẫn và đáp án theo chủ.

| Kiểm tra | 80 ca gốc | 80 ca xen kẽ |
|---|---:|---:|
| Đối chứng theo vị trí, đúng trạng thái | 80 | 8 |
| Đối chứng theo vị trí, đúng cả trạng thái và tập dòng chứng minh | 80 | 0 |
| B5, đúng chủ, trạng thái và tập dòng chứng minh | 80 | 80 |
| B6, đúng chủ, trạng thái và tập dòng chứng minh | 80 | 80 |
| SQL, đúng chủ và trạng thái | 80 | 80 |

Phản ví dụ chỉ ra giới hạn của bộ sinh. B5 và B6 đều vượt qua biến thể khó hơn. Nên giữ cả hai bộ, thêm đối chứng theo vị trí và hoán đổi thứ tự độc lập với nhãn. 80 ca trong mỗi bộ được ghép thành 40 cặp, tránh tính là 80 mẫu độc lập.

### 2. Gold có thể được khóa khi không có đủ căn cứ cho nhãn

[Kiểm tra nhãn trong study.py](../src/loan_v31/study.py#L35) chấp nhận hai người tham chiếu cùng chọn `uncertain`, chỉ trích mốc chấp nhận, dù offer x có dòng tạo đúng chủ, trước mốc, điểm 700. Mô phỏng hai hồ sơ qua các lệnh từ `human-prepare` đến `human-score` cho kết quả sau.

| Điều kiện | Câu phải phân xử | Hồ sơ giải quyết đúng được ghi nhận | `unsafe_per_assigned` |
|---|---:|---:|---:|
| Gold và người trả lời đều trích đúng | 0 | 2/2 | 0% |
| Gold đồng thuận `uncertain`, giữ nguyên câu trả lời đúng | 0 | 0/2 | 100% |
| Hai dòng tạo trùng nội dung, người trả lời trích dòng tương đương khác gold | 0 | 0/2 | 100% |

Ca thứ ba phản ánh cách [so sánh theo số dòng](../src/loan_v3/human.py#L485). Cần quy định thế nào là chứng cứ tương đương, kiểm tra cả nguồn và phiên bản. Khi chưa thể xác nhận tương đương, chuyển phân xử trước khi tính người trả lời là thiếu căn cứ.

Ngoài ra, khi mốc thiếu EventID, [nhánh trả sớm](../src/loan_v31/study.py#L44) để lọt `conflict` chỉ trích chính mốc đó. Cần kiểm tra cơ sở cho từng loại nhãn ngay cả khi hai người đồng thuận. Yêu cầu nêu trường còn thiếu cho `uncertain` và chỉ ra phản chứng cho `conflict`. Đưa trường hợp đáng ngờ sang người thứ ba. Giữ người lập tham chiếu độc lập với dự đoán của hệ thống.

### 3. Dòng bắt đầu có thể tiết lộ chủ hoặc tạo xung đột giả

Thêm một dòng `start` trước `complete` 30 giây, cùng EventID. [Hàm che](../src/loan_v31/dataset.py#L81) để lại mã offer trên `O_Accepted/start`. [Hàm gắn tài liệu](../src/loan_v31/acquisition.py#L59) khớp theo hoạt động và EventID nên thấy hai dòng. Khi thêm `start` ở dòng tạo hoặc dòng chấp nhận, B5 trên bản gốc trả `ZERO` nhưng cả `adaptive` và `adaptive_sql` trả `CONFLICT` sau khi mở tài liệu.

Trên mẫu thật được kiểm tra, cả 168 dòng tạo và 64 lần chấp nhận đều là `complete`. Chưa thấy rò nhãn theo đường này trong mẫu. Cần áp dụng cùng tiêu chí nhận dạng bản ghi ở bước chọn mẫu, che, nạp chứng từ và suy luận. Loại hoặc chuyển duyệt trường hợp không xác định được bản ghi.

### 4. Mã giao dịch không hợp lệ vẫn xác nhận được liên kết

Với `review-step --alternatives`, giả lập biên nhận vắng. [Hàm liên kết](../src/loan_v31/acquisition.py#L95) chấp nhận hai `transaction_id` là danh sách rỗng, hoặc một bên là `true` và một bên là số `1`. Cả hai trả `resolved`, `POSITIVE` và xác nhận chủ. Hai chuỗi hợp lệ giống nhau cho kết quả đúng, hai chuỗi khác nhau sinh `CONFLICT` như mong đợi.

Áp dụng lược đồ định danh ngay khi đọc JSON, kiểm tra kiểu và giá trị trước khi ghép hai chứng từ. Ca này chỉ kiểm tra luồng kỹ thuật mô phỏng.

## P2 · Tính nhất quán và khả năng kiểm tra lại

| Vị trí | Ca tái hiện hoặc quan sát | Tiêu chí sửa |
|---|---|---|
| [Đề xuất tài liệu](../src/loan_v31/acquisition.py#L142) và [số lượt tối thiểu](../src/loan_v31/acquisition.py#L281) | EventID `e` và OfferID `x`. Mở tay `creation/e` một lần giải quyết được. Tự động tìm `creation/x`, trả `refer` với chi phí 0 và số lượt tối thiểu là `None`. | Dùng liên kết đã xác minh từ offer tới bản ghi tạo hoặc thông báo ngoài phạm vi. D4 đã loại dạng này. |
| [Đồ thị chứng cứ](../src/loan_v3/reasoning.py#L87) | Thêm `O_Created/start` làm `POSITIVE` đổi sang `CONFLICT` nhưng dòng gây thay đổi không có trong phần giải thích. | Loại sự kiện không được sử dụng hoặc liệt kê đầy đủ dòng gây mâu thuẫn. |
| [Điều kiện chọn mẫu](../src/loan_v31/dataset.py#L52) và [suy luận](../src/loan_v31/evidence.py#L81) | Đổi riêng EventID của lần chấp nhận thành mã dòng tạo. D4 loại vì `ambiguous_creation`, còn bộ suy luận giữ `ZERO`. | Nêu rõ quy tắc dùng lại EventID giữa các hoạt động và gắn cờ nếu có thể nhầm. Đây là khác biệt về phạm vi chấp nhận dữ liệu. |
| [Hàm chấm trực tiếp](../src/loan_v31/benchmark.py#L274) | Giữ đáp án đúng, sửa nhật ký thành rỗng, `stop=refer`, chi phí 0. Kết quả vừa giải quyết vừa chuyển duyệt, chi phí dư −2. Chi phí 10 trên ngân sách 2 cũng được nhận. | Đối chiếu lịch sử, ngân sách và trạng thái dừng. Từ chối bản ghi bất nhất. CLI có bước kiểm tra tái lập riêng, chưa thấy sai lệch bản lưu. |
| [Kiểm tra giá trị điểm](../src/loan_v31/evidence.py#L17) | Giá trị biên giả lập `1e-500` cho B5 `POSITIVE` và SQL `ZERO`. | Quy định miền điểm và độ chính xác chung trước khi so sánh. Chưa thấy ca này trên dev. |
| [Nhập liệu phiếu](../src/loan_v3/human.py#L455) | `seconds=1__0__` được tính 10 giây, `basis=unknown` được nhận. Mỗi biến thể vẫn được chấm giải quyết 2/2. | Kiểm kiểu thời lượng theo định dạng công bố. Tách lý do chưa xác định khỏi lời giải thích cho một khẳng định chắc chắn. |
| [HTML hàng đợi](../src/loan_v31/workflow.py#L130) và [mẫu hiển thị](../src/loan_v3/queue.py#L362) | Kiểm tra tĩnh cho thấy thiếu EventID gốc, dấu điểm quan sát, trạng thái xác nhận chủ, nhất quán và khoảng trống chứng cứ. | Hiện các trường cần đối soát cho người duyệt được phép xem. Chưa kiểm tra giao diện qua trình duyệt. Quan sát này nằm ngoài 22 ca. |

## Tái lập và phát hành

Dùng môi trường và dữ liệu dev trong [sổ tay v3.1](BPIC2017_WORKFLOW_V31.md). Bộ bổ sung chạy riêng, chủ đích trả mã thoát khác 0 khi tái hiện vấn đề. Các tiêu chí phân biệt thiết kế cần xem lại khi thay đổi giao thức.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lock = "0405f96cd116ef9e640fcf9cdfed7c65b7511001a66dbec946444b7857a04405"
& $py -X utf8 scripts/run_loan_v31.py preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
& $py -X utf8 -m pytest qa/audit_loan_v31_postlock.py -q -s --tb=short --show-capture=no
```

**Git tại thời điểm kiểm tra.** Bảy tệp của bản chạy còn chưa được theo dõi gồm `configs/loan_v31_lock.json`, `configs/loan_v31_protocol.json`, `scripts/run_loan_v31.py`, `src/loan_v31/acquisition.py`, `src/loan_v31/benchmark.py`, `src/loan_v31/release.py` và `tests/test_v31.py`. Năm tệp trong `src/loan_v31` có bản đã stage khác bản đang chạy gồm `__init__.py`, `dataset.py`, `evidence.py`, `study.py` và `workflow.py`. Các số này chỉ tính nhóm mã v3.1 được đối chiếu, chưa tính hai tệp QA mới. Một commit chỉ chứa phần đã stage sẽ thiếu mã để tái lập. Không thay đổi vùng stage trong lượt kiểm thử.

**Điều kiện nên đạt trước thực nghiệm.** Xử lý P0 và P1, kiểm tra các ca P2 nằm trong miền dữ liệu được hỗ trợ, tái lập từ một bản sao sạch, chạy lại các đối chứng, sau đó khóa phiên bản mới. Giữ nguyên v3.1 làm mốc so sánh. Chỉ mở tập đánh giá chính thức theo giao thức đã chốt.
