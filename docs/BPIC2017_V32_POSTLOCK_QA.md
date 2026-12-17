# Kiểm thử độc lập sau khi khóa BPIC2017 v3.2

**17/12/2026 · Bản chạy tại máy · Git HEAD `95e377c`**

**Khuyến nghị giữ v3.2 làm mốc tái lập, tạm hoãn đánh giá chính thức về chất lượng xếp hạng và hiệu quả người duyệt.** Có thể tiếp tục dùng bản này để kiểm tra kỹ thuật trên dev. Rủi ro lớn nhất là người duyệt làm theo một gợi ý có dòng chứng minh nhưng bị bộ chấm tính là khẳng định thiếu căn cứ. Phép so chính sách tra cứu cũng phụ thuộc mạnh vào phân bố nguồn.

Ba agent kiểm tra độc lập suy luận và chứng từ, phương pháp thực nghiệm và quy trình người duyệt. Các phát hiện chính đã được chạy lại trong [bộ chẩn đoán bổ sung](../qa/audit_loan_v32_postlock.py). Chỉ dùng mẫu phát triển và ca tổng hợp cho các phép đo mới. Chưa chạy hay chấm tập chính thức v3.2, chưa thu phiếu người thật. Giữ nguyên mã nguồn hệ thống, khóa và gói phát hành.

## Kết quả thực chạy

| Phép kiểm | Quan sát |
|---|---|
| Bộ hiện có `tests` và `qa/test_loan_preflight.py` | 336 đạt, không bỏ qua. Một cảnh báo trình đọc XES của pm4py |
| `preflight` có SHA-256 ngoài | PASS. Đã kiểm kết quả lưu, 64 hồ sơ ghép được với v3.1. Tái lập 40 cặp gốc, 40 cặp xen kẽ, 16 cặp đổi EventID và 256 cấu hình |
| So gói ZIP với máy | Đúng SHA-256 và 138/138 tệp sau chuẩn hóa xuống dòng. 32 tệp chưa có trong index, 12 tệp có nội dung khác. Git hiện tại chưa đủ để tái lập gói bằng phần đã stage |
| Bộ chẩn đoán mới | **21 ca, 8 đạt, 13 chưa đạt**. Tất cả ca chưa đạt đều dừng ở phép kiểm tiêu chí, không có lỗi khởi tạo. Ruff đạt |
| So KG, SQL và khả năng chứng minh khi không được mở tài liệu | 3.330 cấu hình một nguồn. Không lệch trạng thái KG–SQL, không lệch khả năng giải với bộ tính chi phí tối thiểu. Khác tập dòng giải thích ở 27 cấu hình |
| Hàng đợi dev | 125 hồ sơ. Không có sự kiện thiếu giờ, EventID lặp trong hồ sơ hay nhiều dòng tạo cùng offer. 64 tiền tố đủ điều kiện không có cặp cùng hoạt động và mốc giờ |

**13 ca chưa đạt** gồm 5 về nguồn, phiếu và gold, 2 về dừng truy xuất, 3 về thiết kế hoặc báo cáo thí nghiệm, 3 về khử trùng, bằng chứng và API chấm. Đây là số ca kiểm tra. Một số ca chia sẻ nguyên nhân hoặc thể hiện giới hạn thiết kế. Chưa có bằng chứng các lỗi giả lập làm thay đổi 64 kết quả dev đã lưu.

## P1 · Sự nhất quán giữa bộ gợi ý, gold và nguồn

### Hai ca chạy xuyên suốt từ Parquet đến điểm người duyệt

Mỗi biến thể có hai hồ sơ giả lập. Chạy tạo hàng đợi, tạo phiếu, hai tham chiếu, phân xử, khóa gold và chấm. Trong từng cặp, người trả lời đưa ra cùng câu trả lời và cùng tập dòng trích dẫn. Mọi mốc đều hoàn tất và có giờ.

| Dữ liệu | Kết quả |
|---|---|
| Hai bản sao cùng EventID, điểm 700, giờ và OfferID x | 2/2 được tính giải quyết, tỷ lệ khẳng định thiếu căn cứ 0% |
| Một bản sao mất OfferID, bản còn lại nguyên vẹn | KG vẫn trả `POSITIVE`. Hai hồ sơ bị buộc phân xử. Bộ kiểm từ chối cả người phân xử chọn dương, cho khóa `uncertain` theo lý do mơ hồ định danh. Người trích bản đầy đủ bị tính 0/2 và tỷ lệ thiếu căn cứ 100% |
| Hai dòng cùng offer và EventID mang điểm 700 và 0 | Nhãn `uncertain` chỉ trích dòng 700 và mốc bị yêu cầu phân xử. Sau khi chọn `conflict`, 2/2 được tính chuyển duyệt đúng |
| Chỉ đổi EventID dòng 0 thành mã khác, vẫn cùng offer | KG trả `CONFLICT`. Hai tham chiếu cùng chọn `uncertain`, chỉ trích dòng 700 và mốc, được khóa với 0 tranh chấp. Người chỉ ra cả hai dòng bị tính 0/2 chuyển duyệt đúng |

[KG](../src/loan_v32/evidence.py#L72) dùng khóa bản ghi để nối bản sao. [Bộ kiểm gold](../src/loan_v32/study.py#L50) có quy tắc riêng cho dòng khuyết chủ và điểm khác nhau. [Phép kiểm lý do](../src/loan_v32/study.py#L160) chỉ đòi giao với tập dòng mơ hồ. Nếu sự mơ hồ do một cặp tạo ra, phải trích đủ cặp.

**Điều kiện sửa** là thống nhất định nghĩa bản sao, các quan sát riêng và quan hệ thay thế theo nguồn, phiên bản, thời hiệu. Một offer có thể có nhiều lần đánh giá, cần chốt lúc nào là mâu thuẫn và lúc nào chưa xác định được lần có hiệu lực. Dùng hai bộ kiểm độc lập theo cùng đặc tả. Không lấy dự đoán của KG làm gold.

### Định danh đa nguồn và dòng thiếu giờ

- Hai nguồn dùng cùng EventID e cho x và y. Truyền trực tiếp cho KG trả `POSITIVE` cho x. Qua Parquet và [hàng đợi](../src/loan_v3/queue.py#L123), cột nguồn và phiên bản không còn, kết quả đổi thành `CONFLICT`. Nếu đưa nguồn trực tiếp vào phiếu, bộ kiểm gold vẫn có chỗ nối theo EventID trần. Cần giữ nguồn xuyên suốt hoặc từ chối rõ dữ liệu đa nguồn khi chưa hỗ trợ.
- Có bản ghi x điểm 700 trước mốc và bản sao điểm 0 thiếu giờ. Hàng đợi cho `CONFLICT`, [phiếu theo mốc](../src/loan_v32/human.py#L53) loại dòng thiếu giờ và cho `POSITIVE`. Việc lọc này đúng theo phạm vi phiếu đã công bố. Cần theo dõi hồ sơ bị mất phản chứng ở báo cáo của điều phối viên, không tiết lộ dữ kiện bị che trong phiếu mù. Không so hai kết quả như cùng phạm vi.

## P1 · Dừng sớm khi vẫn có bước hữu ích

| Tình huống | Chạy tự động | Đối chứng |
|---|---|---|
| Mốc nhận chưa có giờ, x có điểm 700. Một dòng tạo khác của x, thiếu điểm, thực chất sau mốc | Báo cần tối thiểu 2 lượt, ngân sách 1 nên dừng với 0 lượt đã tra | Mở biên nhận xác lập mốc, dòng sau mốc bị loại. Một lượt đủ để trả `POSITIVE`, bộ tính tối thiểu cũng trả 1 |
| Xác minh chéo bắt buộc, chỉ x có dòng tạo, biên nhận nói y và bản ký nói x | Dừng `refer` sau 1/3 lượt dù còn đề xuất hai chứng từ | Mở đủ 3 tài liệu phát hiện `CONFLICT`. Đổi biên nhận thành x và bản ký thành y, tự động phát hiện mâu thuẫn |

[Thuật toán dự trù lượt tra](../src/loan_v32/acquisition.py#L182) có thể tính thừa một tài liệu trước khi biết mốc, hoặc loại bỏ đường phát hiện mâu thuẫn vì không có cách chứng minh dấu điểm. Cần tính lại phạm vi sau biên nhận và phân biệt mục tiêu hoàn tất dấu điểm với mục tiêu kiểm tra chéo danh tính. Ca thứ hai bỏ lỡ phản chứng, hệ thống vẫn chuyển người duyệt.

## P1 · Những kết luận nghiên cứu cần giới hạn

### Cơ hội xếp hạng trên dev

| Phương pháp | Số truy vấn có ít nhất một ứng viên trên 64 |
|---|---:|
| B1, B5, B6, lần trả cuối, lần tạo cuối | 64 mỗi phương pháp |
| `one_returned` | 59 |
| B2, B3, B4, `exact_name`, `sql_guard` | 0 mỗi phương pháp |

[Bộ chấm](../src/loan_v32/benchmark.py#L291) tính top-1 và recall bằng 0 cho cả năm cách không trả ứng viên. Điểm này có thể dùng cho tỷ lệ thành công trên toàn bộ truy vấn nếu quy ước bỏ trống là thất bại. Nó không ước lượng độ chính xác khi thực sự có xếp hạng. Cần báo độ phủ, số lượt từ chối và độ chính xác có điều kiện, trả `null` khi mẫu số bằng 0. Chỉ dùng đối chứng có khả năng đề xuất dưới cùng chế độ che để đánh giá tác động của neural.

B5, B6 và lần trả cuối cùng đứng đầu đúng 64/64. B5 và B6 khác danh sách ở một hồ sơ, không khác lựa chọn đầu. Sao chép trạng thái và dòng chứng minh từ gợi ý vào kiểm tra cấu trúc phiếu vượt qua 64/64, gồm 50 dương, 14 bằng 0. Đây là kiểm tra cấu trúc, chưa dùng gold người thật. Mẫu này chưa đo được khả năng người duyệt từ chối gợi ý sai. Muốn đo cần nhóm thử thách có căn cứ độc lập, gồm cả ca cần treo và có phản chứng, báo riêng khỏi dev tự nhiên.

### Độ nhạy với xác suất có chứng từ

Thử 9 phân bố, ngân sách 3 lượt cho mỗi hồ sơ. Hai dòng tạo luôn có tài liệu. Xác suất có biên nhận R và xác suất có từng tài liệu dự phòng B, S thay đổi độc lập. Mỗi phân bố dùng 128 lượt có trọng số từ 16 cấu hình khác nhau, hai chủ cân bằng. Đây là phân tích độ nhạy, không phải 128 hồ sơ thực độc lập. Chạy đối chứng qua phiên tra thật, mở B trước, nếu B vắng thì hỏi R, nếu B có thì hỏi S, sau đó tra đúng bản ghi tạo khi đã biết chủ. Cả hai chỉ thấy kết quả đã mở.

| Xác suất R | Xác suất mỗi B, S | v3.2 · ca đúng / lượt tra | B trước · ca đúng / lượt tra | Ca đúng tối ưu khả kiến |
|---:|---:|---:|---:|---:|
| 25% | 25% | 32 / 160 | 32 / 288 | 32 |
| 25% | 50% | 32 / 160 | 48 / 304 | 48 |
| 25% | 75% | 32 / 160 | 80 / 336 | 80 |
| 50% | 25% | 64 / 192 | 56 / 312 | 64 |
| 50% | 50% | 64 / 192 | 64 / 320 | 64 |
| 50% | 75% | 64 / 192 | 88 / 344 | 88 |
| 75% | 25% | 96 / 224 | 80 / 336 | 96 |
| 75% | 50% | 96 / 224 | 80 / 336 | 96 |
| 75% | 75% | 96 / 224 | 96 / 352 | 96 |

V3.2 giải ít hơn mức tối ưu ở 3/9 phân bố. Đối chứng mở B trước tốn nhiều lượt hơn ở cả chín phân bố. Không có cơ sở thay R bằng B cho mọi hồ sơ. Kết quả tiết kiệm 192/576 lượt trên 256 cấu hình ban đầu vẫn tái lập được. Cần chốt trước mục tiêu số ca hoàn tất dưới trần ngân sách hay hiệu quả mỗi lượt thực chi, sau đó ước lượng độ sẵn có của nguồn trên tập riêng.

Trong [nhóm tám tình huống có loại nguồn](../src/loan_v32/limits.py#L235), báo cáo xuất 8/8 với 24 lượt cho checklist biết loại nguồn. Chính sách v3.2 mặc định trả 4/8 với 12 lượt khi chạy riêng. Báo cáo hiện chỉ lưu nhánh `receipt_first` lấy từ checklist. Cần xuất tên và kết quả v3.2 riêng, nêu rõ khả năng truy cập thuộc tính loại nguồn của từng phương pháp.

## P2 · Ba điểm còn lại

| Phát hiện | Tác động và điều kiện sửa |
|---|---|
| [Khử trùng khi cùng giờ](../src/loan_v32/dataset.py#L81) | Hai dòng tạo cùng giờ, đổi tên ID nhất quán. Nếu thứ tự từ điển giữ nguyên, chọn 1 hồ sơ. Nếu thứ tự đảo, chọn 2 dù cấu trúc tương đương. Kiểm tra bất biến khi đổi tên, hoán vị dòng đồng thời và đối chiếu danh sách loại trừ trước lấy mẫu. Chưa thấy trường hợp này trong dev. |
| [Chấm trực tiếp khi thiếu ranks](../src/loan_v32/benchmark.py#L208) | Sửa duy nhất dự đoán B2 trống thành chủ đúng. API không cấp `ranks` chấp nhận và trả top-1 1/1 với `full_replay_verified=false`. Cấp bảng xếp hạng thì từ chối. CLI chính thức đã kiểm đầy đủ, bản lưu có cờ true. Nên chỉ xuất điểm xếp hạng đã xác minh cho đường báo cáo. |
| [KG](../src/loan_v32/evidence.py#L111) và [SQL](../src/loan_v32/sql.py#L106) | 27/3.330 cấu hình cùng trạng thái nhưng khác chứng cứ. Ví dụ với hai dòng tạo trùng mã x, một dòng khuyết chủ, một dòng ghi chủ y, mốc nhận x. KG dẫn hai dòng, SQL dẫn ba. Cần quy ước tập tối thiểu được chấp nhận hay tập đầy đủ, tránh chấm sai hai lời giải đều hợp lệ. |

## Tái hiện

Dùng môi trường và đầu ra dev theo [sổ tay v3.2](BPIC2017_WORKFLOW_V32.md). Chương trình kiểm thử riêng trả mã khác 0 khi phản ví dụ còn tồn tại. Không gộp số ca với bộ mặc định.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lock = "7cca07ed47650a9d856dfac0b0c23d57fe92a011b5ac6df2ea18271234faf612"
& $py -X utf8 scripts/run_loan_v32.py preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
& $py -X utf8 -m pytest qa/audit_loan_v32_postlock.py -q -s --tb=short --show-capture=no
```

**Thứ tự ưu tiên** là thống nhất cách xác minh và chấm gold, xử lý dừng sớm, kiểm tra trùng hồ sơ, khóa cách tính điểm và phân bố thí nghiệm, sau đó thử lại trên một phiên bản riêng. Giữ v3.2 để so sánh. Hai tệp QA mới nằm ngoài gói đã khóa.
