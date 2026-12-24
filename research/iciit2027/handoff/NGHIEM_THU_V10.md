# Nghiệm thu v10 qua từng phiên làm việc

**24/12/2026** · [Biên bản kiểm tra độc lập ĐL01](bang-chung/KIEM_DOC_LAP.md) ghi cách chạy lại 10 ca bổ sung. V03, V07, V10 và G01 mở lại sau kiểm tra.

**Mục tiêu** · Từ câu hỏi nghiệp vụ tới hành động người duyệt được phép thực hiện, có thể truy ngược căn cứ. Mốc so sánh [7eeaa3a](../RA_SOAT_V10_7EEAA3A.md) đã có 708 test đạt nhưng vẫn bỏ sót yêu cầu tài liệu ở R07. [Phần B và C](README.md#L63) mô tả phương án gốc. Các ví dụ mã cũ có thể cần đổi cách gọi khi API thay đổi. Giữ nguyên hành vi cần kiểm.

## Giao cho agent đang triển khai

1. Đầu phiên, đọc bảng, xem `git status --short` và chạy lệnh kiểm bảng bên dưới. Đối chiếu cả thay đổi chưa commit. Nếu đã có cách sửa, hãy kiểm lại trước khi viết thêm.
2. Làm lần lượt từng ID. Với lỗi, ghi ca tái hiện trước sửa rồi chạy lại sau sửa kèm ca đối chứng. Với chức năng mới, kiểm cả đường gọi từ lệnh thực tế. Cập nhật ngay dòng tương ứng sau từng việc, kể cả khi bị chặn. Tiếp tục mục độc lập khác.
3. Người làm điền `READY`. Người hoặc phiên kiểm tra độc lập chạy lại, đối chiếu tiêu chí rồi mới điền `VERIFIED`. Nếu còn lỗi, trả về `DOING` và ghi ca lỗi. Khi mã liên quan đổi, kiểm lại các mục bị ảnh hưởng, đặc biệt G01.
4. Cuối phiên, báo các ID đã kiểm lại, ID chờ kiểm, ID bị chặn kèm lý do và việc làm tiếp. Ghi giới hạn của từng kết luận. Không thay đổi tiêu chí chỉ vì kết quả bất lợi.
5. Giữ nguyên kết quả cũ. Trong đợt rà soát dùng dữ liệu giả lập và dev. Giữ lượt chính 3.000 hồ sơ cho người phụ trách. Không tự phê duyệt hồ sơ thật, dùng khóa API hay thay người tham gia bằng dữ liệu giả rồi báo là thực nghiệm thật.

## Kiểm bảng từ thư mục gốc

```powershell
python -X utf8 research/iciit2027/handoff/check_v10.py
python -X utf8 research/iciit2027/handoff/check_v10.py --scope all
```

Lệnh đầu kiểm 10 đầu việc kỹ thuật và G01. Lệnh sau tính thêm ba phép đo riêng. Mã thoát 0 khi đủ hồ sơ xác nhận trong phạm vi đã chọn, 1 khi còn việc, 2 khi bảng lỗi. Công cụ chỉ kiểm danh sách và sự hiện diện của bằng chứng. Người kiểm tra phải đọc bằng chứng và chạy lại. Kết quả nghiên cứu âm vẫn là phép đo hợp lệ.

## Bảng trạng thái dùng chung

`OPEN` chỉ có nghĩa là chưa ghi xác nhận trong bảng. Dùng `DOING` khi đang xử lý, `BLOCKED` khi thiếu điều kiện và ghi lý do vào cột kết quả. Với `READY` và `VERIFIED`, điền phiên bản mã đã chạy (commit hoặc dấu kiểm), đường dẫn tới một tệp bằng chứng từ gốc repo, lệnh tái hiện và kết quả cụ thể. Cột cuối ghi bí danh người hoặc phiên kiểm tra và ngày. Dùng đường dẫn thuần, không dùng dấu gạch đứng bên trong ô. Không lưu dữ liệu hồ sơ, danh tính hoặc khóa API.

| ID | Trạng thái | Phiên bản | Tệp bằng chứng | Lệnh tái hiện | Kết quả hoặc vướng mắc | Kiểm lại |
|---|---|---|---|---|---|---|
| V01 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V01.md | python -X utf8 -B research/iciit2027/handoff/bang-chung/sau_sua.py | Dev 61 hết việc, 54 xin tài liệu, 10 hỏi Q1. Trả lời "có" thì xin tài liệu 10/10 (trước sửa 0/10), "không" thì đối chiếu 10/10. Mẫu số không đổi. Đã sửa thêm P1, P3. ĐL01 đã xác nhận ở ed3e91690714. Mã liên quan đã đổi, kết quả chạy lại giữ nguyên, chờ kiểm lại | - |
| V02 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V02.md | python -X utf8 -B -m pytest -q -p no:cacheprovider v10/tests/test_lawcheck.py v10/tests/test_second_look.py | Duyệt, bác và để trống cho ba kết quả khác nhau trên ca phân biệt, ca đối chứng giữ nguyên. Rút duyệt làm câu trả lời hết hiệu lực. Đã sửa thêm P1, P5, P6. ĐL01 đã xác nhận ở ed3e91690714. Mã liên quan đã đổi, kết quả chạy lại giữ nguyên, chờ kiểm lại | - |
| V03 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V03.md | python -X utf8 -B -m pytest -q -p no:cacheprovider v10/tests/test_third_look.py research/iciit2027/handoff/bang-chung/kiem_doc_lap.py | ĐL01-A đã sửa. Mức hỗ trợ theo từng hoạt động và đúng offer. Hai ca độc lập đạt. Dev với kênh online một phần: xin tài liệu 10/10, trước sửa 0/10. Mô hình là phát lại, chưa có bản soạn mới bằng mô hình thật | - |
| V04 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V04.md | python -X utf8 -B -m pytest -q -p no:cacheprovider v10/tests/test_objects_and_time.py | 15 ca có đáp án viết tay, 45 kiểm thử đạt. Trước sửa có 15 kiểm thử trượt. Chỉ kiểm trên R07. Đã sửa thêm P2. ĐL01 đã xác nhận ở ed3e91690714. Mã liên quan đã đổi, kết quả chạy lại giữ nguyên, chờ kiểm lại | - |
| V05 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V05.md | python -X utf8 -B -m pytest -q -p no:cacheprovider v10/tests/test_flow.py | Sửa câu chữ, bác quy tắc cha, đổi nguồn, đổi phiên bản, rút duyệt đều không kích hoạt được. Phiếu không đổi vẫn dùng được. Không chứng minh ai duyệt. ĐL01 đã xác nhận ở ed3e91690714. Mã liên quan đã đổi, kết quả chạy lại giữ nguyên, chờ kiểm lại | - |
| V06 | VERIFIED | v10.1, dấu mã ed3e91690714 | research/iciit2027/handoff/bang-chung/V06.md | python -X utf8 -B -m v10.correlation measure | Tiêu đề: 24/32 câu đủ mọi đáp án cho cả BM25 và BM25 kèm KG, khớp 7eeaa3a. Thêm đoạn đầu: 18/32 và 21/32. Bịa ở 15/15 câu trống. README được ghim bằng kiểm thử | ĐL01 24/12/2026 |
| V07 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V07.md | python -X utf8 -B -m pytest -q -p no:cacheprovider v10/tests/test_third_look.py research/iciit2027/handoff/bang-chung/kiem_doc_lap.py | ĐL01-B đã sửa. Đã xem tài liệu không còn làm mất cảnh báo phạm vi, hỏi riêng và hỏi cả hồ sơ. Đóng bằng quyết định --scope. Đối chứng 9.000 không cảnh báo. Hồ sơ giả lập, mô hình phát lại | - |
| V08 | VERIFIED | v10.1, dấu mã ed3e91690714 | research/iciit2027/handoff/bang-chung/V08.md | python -X utf8 -B -m v10.bench try | Diễn tập đủ 5 cách, 2 cấu hình, 47 câu, 188 lượt giả. Ghi phiên bản, dấu câu lệnh, nguồn đáp án, lỗi và chi phí. Chưa có số đo mô hình thật | ĐL01 24/12/2026 |
| V09 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V09.md | python -X utf8 -B -m v10 chain | Art8(1) kiểm giá trị CreditScore. Dev với duyệt giả lập: 61 chưa ký, 50 xin tài liệu, 14 điểm 0 phải đối chiếu. Liên kết viết tay, không tính là tự sinh. ĐL01 đã xác nhận ở ed3e91690714. Mã liên quan đã đổi, kết quả chạy lại giữ nguyên, chờ kiểm lại | - |
| V10 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/V10.md | python -X utf8 -B research/iciit2027/handoff/bang-chung/dev_doc_lap.py | ĐL01-C và ĐL01-D đã sửa. Đáp án có ích nay so trước và sau theo phần được xem: loại đã hiện và không đổi từ 5 còn 0. Người trả lời diễn tập là giả | - |
| G01 | READY | v10.1, dấu mã 8fe272c1f961 | research/iciit2027/handoff/bang-chung/G01.md | python -X utf8 -B research/iciit2027/handoff/bang-chung/go_sua.py | 870 kiểm thử đạt, 0 bỏ qua, và 10/10 ca độc lập. Kiểm thử cũ giữ nguyên. Dev không đạt N1, N2. Lượt 3.000 cũ không đạt N1, N4 và không chạy lại. Tóm tắt sửa ở mục Sửa sau ĐL01 | - |
| E08 | BLOCKED | - | - | python -X utf8 -B -m v10.bench run --confirm-external | Cần người phụ trách chạy bằng khóa API của mình, 188 lượt, khoảng 40 phút. Phần chuẩn bị ở V08 | - |
| E10K | VERIFIED | v10.1, dấu mã ed3e91690714 | research/iciit2027/handoff/bang-chung/E10K.md | python -X utf8 -B -m v10.kg_control | KG bằng hệt bảng cùng quan hệ ở mọi nhóm. So với tìm chữ: F1 kém 0,049 khi câu hỏi là tiêu đề, hơn 0,089 khi thêm đoạn đầu. Đáp án có sẵn được chấm lại, không phải dữ liệu mới | ĐL01 24/12/2026 |
| E10H | BLOCKED | - | - | python -X utf8 -B -m v10.usertest make --tasks 12 | Cần ít nhất 6 người tham gia thật theo QUY_TRINH_NGUOI_DUYET.md. Chưa có ai | - |

## Điều kiện nghiệm thu kỹ thuật

### P0

- **V01 · Tài liệu R07.** Gửi A online rồi nhận A. Trước khi chốt kênh, hỏi chính sách. Nếu đồng ý và còn thiếu tài liệu, xin tài liệu. Đã có thì không xin lại. Nếu từ chối, đề nghị đối chiếu. Thử lại nhóm 10 ca dev của báo cáo theo cùng giả định, báo số ca bị bỏ sót và mọi thay đổi mẫu số. Kiểm cả giao diện cuối, tránh báo hết việc sớm.
- **V02 · Cách hiểu đã duyệt.** Duyệt và từ chối cùng một biến thể trên hai bản sao phiếu. Trên ca phân biệt, chứng minh lựa chọn đã duyệt tác động đúng tới câu hỏi hoặc hành động. Trên ca đối chứng kết quả giữ nguyên. Rút duyệt hoặc đổi căn cứ phải vô hiệu hóa quyết định cũ. Kiểm cả khi Q1–Q6 có sẵn.
- **V03 · Ánh xạ luật với log.** Theo dấu từng mệnh đề qua bản soạn, bộ kiểm và hành động. Thử đủ bằng chứng, một phần, chưa rõ, ngoài khả năng quan sát. Thay đổi mức hỗ trợ phải làm thay đổi yêu cầu đúng chỗ. Không dùng dấu vết gửi để xác nhận nội dung.
- **V04 · Đối tượng và thời gian.** Kiểm thiếu ID một hoặc hai phía, ID trùng, lẫn A/B, gửi trước tạo, mốc bằng nhau, thiếu thời gian và lifecycle chưa hoàn tất. Khi không đủ cơ sở phải chỉ ra việc cần xác minh. Giữ một ca hợp lệ. Dùng đáp án kỳ vọng độc lập với SQL.
- **V05 · Phiếu duyệt.** Sửa nội dung hiển thị nhưng giữ dấu cũ, loại quy tắc cha, đổi nguồn, đổi phiên bản và thu hồi. Không kích hoạt mục phụ thuộc mất căn cứ. Phiếu hợp lệ không đổi vẫn dùng được.
- **V06 · Đo truy xuất.** Tách trúng ít nhất một, đủ mọi đáp án, recall theo tổng đáp án và chỉ số chia cho min(k, số đáp án). Chạy lại 32 câu có đáp án và 15 câu trống. So mốc 24/32 câu tiêu đề tìm đủ cho mỗi phương pháp tại 7eeaa3a. Báo cả cấu hình thêm đoạn đầu. Câu bịa trên tập trống phải hiện trong lỗi riêng và trong precision toàn bộ nếu báo chỉ số đó. Mã, bảng số và README khớp.
- **V07 · Luồng tích hợp và ngoại lệ.** Từ truy vấn không chứa số điều tới trích dẫn, tham chiếu, quy tắc, duyệt, hồ sơ, hành động. Có ca ngoại lệ áp dụng, không áp dụng và chưa rõ. Kiểm chung cả hồ sơ và hỏi riêng từng quy tắc. Đổi dữ kiện ẩn nhưng giữ phần được xem phải giữ phản hồi phù hợp quyền. Phân biệt ca giả lập, phát lại câu trả lời có sẵn và gọi mô hình thật.

### P1

- **V08 · Chuẩn bị đối chứng LLM.** Có lệnh tái lập trên cùng dữ liệu và ngân sách, cùng tiêu chí cho có và không có đề xuất LLM. Ghi phiên bản, prompt, nguồn nhãn, lỗi và chi phí. Chạy thử ngoại tuyến bằng dữ liệu kiểm thử. Phép đo mô hình thật ghi riêng tại E08.
- **V09 · Quy tắc thứ hai.** Thêm một nghĩa vụ có kiểu bằng chứng khác R07, ưu tiên R17 nếu có căn cứ phù hợp. Nêu rõ nguồn và thao tác thủ công. Chứng minh chạy được qua luồng duyệt, có ca dương, âm, ngoài phạm vi và thiếu bằng chứng. Không tính quy tắc chép từ danh mục cũ vào số tự sinh.
- **V10 · Chuẩn bị đối chứng KG và đánh giá người dùng.** Tách lợi ích truy xuất khỏi xử lý ngoại lệ. So với tra bảng cùng quan hệ và tìm toàn văn. Chuẩn bị quy trình ghi số yêu cầu thừa, lần bỏ sót, câu trả lời vượt căn cứ, thời gian và quyền. Chạy thử phiếu ẩn danh. Ghi hai kết quả thật riêng tại E10K và E10H.

### Kiểm tra cuối

- **G01 · Chạy lại trên bản bàn giao.** Kiểm tra toàn bộ test và số ca bỏ qua. Thử CLI cả khi chưa có chính sách và với chính sách thử hợp lệ. Ghi hướng dẫn khởi tạo, đường dẫn tệp cần có và cách chạy từ đầu. Đối chiếu mã với kết quả dev tương ứng, tách biệt bản cũ. Giữ nguyên ngưỡng N1–N4 của mốc cũ, công bố cả tiêu chí không đạt. Báo rõ thí nghiệm nào chỉ đo khôi phục bản ghi và thí nghiệm nào kiểm toàn luồng. Nếu có lỗi mới, ghi mã phụ trong kết quả của dòng liên quan và giữ dòng đó mở đến khi kiểm lại.

## Bằng chứng nghiên cứu tách riêng

- **E08 · LLM.** So sánh thật trên câu hỏi và đáp án đã chốt. Báo nguồn nhãn, độ bất định, số lần không trả lời, chi phí và sai căn cứ. Phân biệt dữ liệu mới với kết quả cũ được chấm lại.
- **E10K · KG.** Báo số đo và đối chứng trên cùng đầu vào, tách câu có tham chiếu chéo hoặc ngoại lệ. Nếu không thấy lợi ích thì ghi nhận kết quả đó.
- **E10H · Người duyệt.** Có số liệu thực từ người tham gia theo quy trình đã thống nhất. Báo thời gian, lỗi, số lần bỏ sót và giới hạn cỡ mẫu. Chỉ lưu hoặc dẫn tới báo cáo tổng hợp đã loại thông tin cá nhân.

Bảng này không tự cấp phép chạy thực nghiệm chính. Việc nghiệm thu một phép đo xác nhận quy trình và kết quả đã được kiểm lại, không yêu cầu giả thuyết phải thắng.
