# Kiểm tra độc lập v10.1 ngày 24/12/2026

Phiên ĐL01 kiểm tra bản làm việc trên nhánh `development/law-module`, HEAD `7eeaa3a`, dấu mã `ed3e916907141e194069ad2158dd4c14cacb0c2b9b90dc395cfa647305a64baa`. Dấu này bao gồm mã và JSON ở thư mục gốc `v10`. Kết quả chỉ áp dụng cho bản đã kiểm.

**Chưa nghiệm thu G01.** Bảy mục kỹ thuật đã xác nhận trong phạm vi của [bảng nghiệm thu](../NGHIEM_THU_V10.md). Mở lại V03, V07, V10 và G01. Đã xác nhận riêng E10K. E08 và E10H còn thiếu thực nghiệm thật.

## Chạy lại độc lập

Từ gốc repo, dùng môi trường Python của dự án và dữ liệu dev như [G01](G01.md). Hai tệp kiểm tra bổ sung nằm tại thư mục bàn giao và được gọi riêng.

```powershell
python -X utf8 -B -m pytest -q --tb=short -rs -p no:cacheprovider
python -X utf8 -B research/iciit2027/handoff/bang-chung/go_sua.py
python -X utf8 -B research/iciit2027/handoff/bang-chung/sau_sua.py
python -X utf8 -B -m pytest -q -p no:cacheprovider research/iciit2027/handoff/bang-chung/kiem_doc_lap.py
python -X utf8 -B research/iciit2027/handoff/bang-chung/dev_doc_lap.py
```

- Bộ kiểm thử dự án đạt **839/839** trong 273,15 giây, không bỏ qua. Đã đọc và kiểm tra các thay đổi P1–P8. Lần lượt gỡ mỗi bản sửa trong thư mục tạm làm trượt 3, 1, 1, 3, 1, 1, 1, 1 ca tương ứng. Khôi phục mã thì các ca đó đều đạt.
- [Mười ca kiểm tra bổ sung](kiem_doc_lap.py) có **2 ca đối chứng đạt và 8 ca trượt**. Tám ca trượt chia thành bốn nhóm mới bên dưới. Chúng khác tám lỗi P1–P8. Tệp này cần được gọi tường minh cho tới khi đưa các ca vào bộ kiểm thử thường lệ.
- [Kiểm tra trên dev](dev_doc_lap.py) dùng 125 hồ sơ, chỉ thay đổi giả định trong bộ nhớ. Phiếu duyệt, câu trả lời chính sách và thay đổi mức hỗ trợ đều được mô phỏng. Không dùng API, người thật hay chạy lại lượt 3.000 hồ sơ.

## Những mục phải sửa

### ĐL01-A · V03 · Ưu tiên cao · 2 ca trượt

Kênh thực sự dùng chỉ có bằng chứng một phần (`partial`). Kênh khác có bằng chứng đủ (`direct`). Thử cả hai chiều giữa gửi online và gửi qua thư kèm online. Qua lệnh soạn, duyệt giả lập và `next --rule R07`, hệ thống báo hết việc cả hai lần. Đối chứng hai kênh cùng đủ và trường hợp kênh online chưa rõ đều cho phản hồi như kỳ vọng.

[proofs.py](../../../../v10/proofs.py#L56) chấp nhận danh sách phần chưa thấy rỗng khi có một liên kết đủ. [study.py](../../../../v10/study.py#L100) gộp các kênh, chấp nhận cả `direct` và `partial` rồi có thể xóa yêu cầu tài liệu. [lawcheck.py](../../../../v10/lawcheck.py#L300) vì thế không yêu cầu chứng từ.

Trong nhóm 10 hồ sơ dev cần Q1, giả định Q1 được đồng ý, chỉ kênh online chứng minh một phần, kênh còn lại chứng minh đủ. **10/10 không còn được yêu cầu tài liệu** dưới giả định này. Bản nháp gốc vẫn yêu cầu đúng 10/10. Đây là thử độ nhạy khi thay ánh xạ, không phải 10 vi phạm pháp lý được tìm thấy.

Để đóng mục này, giữ mức hỗ trợ theo từng mệnh đề và kênh gắn với đúng offer, kiểm đúng sự kiện đã khớp. Nếu không biết mệnh đề nào còn thiếu, yêu cầu xác minh hoặc trả bản soạn để làm rõ. Kiểm cả kênh đủ, kênh thiếu và trường hợp có nhiều offer.

### ĐL01-B · V07 · Ưu tiên cao · 2 ca trượt

Duyệt thử ngoại lệ Art2(2)(c) rồi cho số tiền của offer bằng 90.000 hoặc để trống. Trước `--have R07`, có cảnh báo về phạm vi ở cả hai ca. Sau khi ghi nhận đã xem tài liệu, cả hai ca đều báo hết việc. [desk.py](../../../../v10/desk.py#L115) gắn việc xét phạm vi với việc còn yêu cầu tài liệu. [Phần ghi chú](../../../../v10/desk.py#L152) cũng phụ thuộc các bước còn mở.

Để đóng mục này, tách trạng thái đã xem tài liệu khỏi trạng thái đã xử lý ngoại lệ. Kiểm cả hỏi riêng và hỏi chung, gồm đối chứng số tiền 9.000. Cảnh báo chưa giải quyết phải còn cho tới khi có căn cứ hoặc quyết định xử lý phạm vi.

### ĐL01-C và ĐL01-D · V10 · 4 ca trượt

- **C**. [Hàm đọc phiếu](../../../../v10/usertest.py#L124) đưa cả `-1`, `NaN` và `inf` vào trung vị thời gian ở ba ca riêng. Từ chối số âm và số không hữu hạn trước khi gộp thống kê.
- **D**. [Hàm chấm](../../../../v10/usertest.py#L134) cho phép cùng một bí danh ở X và Y khi trả lời hai việc khác nhau. P8 đã chặn trùng cặp người và việc. Cần kiểm tra thêm mỗi người chỉ thuộc một nhóm theo [quy trình](QUY_TRINH_NGUOI_DUYET.md), kể cả khi bỏ dở một số việc.

**Kiểm lại đáp án trước khi phát phiếu.** [Hàm xác định yêu cầu có ích](../../../../v10/usertest.py#L55) kiểm tra SQL sau khi khôi phục. Trong 12 việc diễn tập có 6 việc mở. Ở 3/6 việc, SQL trên toàn bộ log hỏng đã đúng ngay từ đầu. Trong 11 loại bản ghi được chấm có ích tính theo từng việc, 5 đã hiện và giống hệt bản sạch, thuộc 3 việc. Việc trùng đáp án SQL sau thao tác chưa chứng minh người duyệt nhận thêm thông tin. Cần đo thay đổi trước và sau theo phần người đó được xem, phân biệt xin thêm bằng chứng, xác nhận độc lập và chuyển người có quyền. Rà lại các đáp án này trước E10H.

## Các xác nhận có giới hạn

| Mục | Phạm vi đã kiểm |
|---|---|
| V01 | R07 với bản nháp hiện có trên 125 hồ sơ dev. 61 hết việc, 54 xin tài liệu, 10 hỏi Q1. Đồng ý thì xin tài liệu 10/10, đã xem thì dừng, từ chối thì đối chiếu 10/10. Trường hợp đổi mức hỗ trợ được tách ở V03. |
| V02, V05 | Kiểm lựa chọn, bác, để trống, thay nguồn, thay phiên bản, rút duyệt và hiệu lực của trả lời cũ qua kiểm thử. Duyệt giả lập. |
| V04 | 15 tình huống đối tượng và thời gian của R07, 45 kiểm thử đạt. Chưa suy rộng sang các quy tắc khác. |
| V06 | Trong top 5, BM25 và BM25 kèm KG tìm đủ đáp án 24/32 câu dùng tiêu đề. Khi thêm đoạn đầu lần lượt là 18/32 và 21/32. Tách riêng 15 câu không có đáp án. |
| V08 | Diễn tập ngoại tuyến 47 câu, 2 cấu hình, 5 phương pháp, 188 lượt giả. E08 chưa có kết quả gọi thật. |
| V09 | Art8(1), ánh xạ CreditScore viết tay với quyết định duyệt giả lập. 61 chưa kích hoạt, 50 xin tài liệu, 14 đối chiếu. |
| E10K | Chạy lại truy xuất và ngoại lệ. KG cho kết quả bằng bảng có cùng quan hệ. Phần ngoại lệ tìm chữ 12/34, bảng và KG cùng 34/34. Dữ liệu đã có, chưa chứng minh ưu thế riêng của cách lưu đồ thị. |

## Giới hạn của kết quả nghiên cứu

Đối chiếu dấu mã, kết quả dev và tệp kết quả cũ. Dev v10.1 không đạt N1, N2 và đạt N3, N4. Lượt 3.000 hồ sơ thuộc `7eeaa3a`, không đạt N1, N4. Không gán lượt đó cho mã đang kiểm. Phép đo [khôi phục bản ghi](../../../../v10/trial.py#L258) không đo toàn bộ luồng truy xuất luật, duyệt ngoại lệ và ra hành động. [chain.py](../../../../v10/chain.py#L144) báo kết quả các bước riêng.

Sau khi sửa, chạy lại cả hai bộ kiểm thử và kiểm lại các mục bị ảnh hưởng trên dấu mã mới. Cập nhật G01 và lưu số liệu bất lợi. Giữ E08 và E10H riêng cho người phụ trách.
