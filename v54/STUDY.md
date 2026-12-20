# BPIC54 · Thí điểm tìm bằng chứng trên dev

**Chưa có kết quả người dùng khi chỉ tạo phiếu.** Thí điểm đo mức khớp với người đọc độc lập trong thời gian cho phép. Thử nghiệm không kiểm tra thứ tự ưu tiên của hàng chờ, hiệu quả thu hồi tài liệu thực tế hay kết luận pháp lý.

## Trước khi phát phiếu

Điều phối viên xác nhận quyền sử dụng dữ liệu, phê duyệt đạo đức theo quy định của đơn vị, cách liên hệ, thời hạn lưu và quy trình rút dữ liệu. Tuyển sáu người riêng biệt chưa biết mẫu hoặc đáp án, giải thích trước và xin đồng thuận tự nguyện. Bốc thăm ba mã P001–P003 cho ba người tham gia. P004 và P005 đọc độc lập. P006 chỉ phân xử khi cần. Dùng cùng hướng dẫn, thiết bị tương đương, một lần làm độc lập, không xem mã nguồn, không trao đổi đáp án hay truy cập hàng chờ. Có thể nghỉ giữa câu hoặc dừng bất cứ lúc nào.

Phiếu HTML chạy ngoại tuyến, thay mã hồ sơ và offer bằng mã cục bộ, dùng thời gian tương đối. Thuộc tính và chuỗi sự kiện vẫn có thể nhận diện gián tiếp. Không công khai phiếu hoặc phản hồi. Chỉ chuyển riêng tệp HTML đúng mã, giữ bảng liên hệ tách biệt và giới hạn quyền truy cập thư mục kết quả, kể cả bản đồng bộ. Khi rút lui, dừng sử dụng và loại dữ liệu theo thỏa thuận. Nếu thiếu phiếu, ghi nhận pilot chưa hoàn tất, không tự điền, thay người sau khi xem kết quả hay chấm thiếu nhánh.

## Các bước trên bản dev đã kiểm tra

Dùng `./Run-V54.ps1 -Mode Study` rồi thay giá trị `-Mode` theo từng bước. Đường dẫn dưới đây tính từ thư mục BPIC54. Từng bước xuất thư mục mới, không ghi đè.

1. **Study** tạo `P004.html` và `P005.html`. Đưa riêng cho hai người đọc. Họ chọn một nguồn cần kiểm tra trước và 1–3 dòng căn cứ. Lưu nguyên tệp `BPIC54-P004.json`, `BPIC54-P005.json` vào `references/`.
2. **Adjudicate** so sánh nguồn và tập dòng. Nếu khác bất kỳ phần nào hoặc hết giờ, gửi riêng `adjudication/P006.html` cho trọng tài. Trọng tài không thấy kết quả hai người trước. Đặt `BPIC54-P006.json` vào `references/`. Bỏ qua phiếu này nếu không có tranh chấp.
3. **Seal** khóa tham chiếu, ghi lại `gold_sha256` độc lập trước khi phát phiếu. Chỉ gửi từng tệp `sealed/P001.html` đến `sealed/P003.html` cho đúng người. Giữ kín `sealed/gold.json`. Thu ba tệp JSON đúng tên vào `participants/`.
4. **Score** chạy với `-GoldSha256` kèm giá trị đã lưu. Đọc `report/scores.json`. Trình chấm kiểm tra lại mẫu, biểu mẫu, nguồn tham chiếu, thứ tự câu, kiểu dữ liệu và giới hạn thời gian. Mã băm không xác thực danh tính hoặc phát hiện mọi chỉnh sửa hợp lệ trong phiếu tự báo cáo.

## Thiết kế và cách đọc số liệu

- Lấy 18 hồ sơ khác nhau từ các cặp có ngữ cảnh (tier 0) trên dev, loại hai mẫu pilot401 và BPIC52, luân phiên theo quy tắc với thứ tự hồ sơ cố định bằng hàm băm. Không dùng phản hồi cũ. Mỗi người làm mỗi hồ sơ một lần. Sáu khối ba câu xoay vòng hồ sơ và hoán vị nhánh để mỗi người có sáu câu mỗi nhánh, mỗi câu xuất hiện đúng một lần ở từng nhánh.
- Cả ba nhánh có cùng câu hỏi, nhật ký và lựa chọn. **unassisted** chỉ có nhật ký, **trace** đánh dấu dòng mốc, **context** thêm gợi ý ngữ cảnh, có thể trên chính dòng mốc. Người đọc tham chiếu và trọng tài chỉ có nhật ký. Phiếu không nêu nguồn hệ thống đề xuất, nhãn quyết định hay đáp án của người khác.
- Mỗi câu tối đa 90 giây từ khi hiện nhật ký. Hết hạn tính đủ 90 giây, không giữ lựa chọn dở dang. Đồng hồ vẫn chạy khi đổi thẻ, ghi nhận cờ `hidden`. Thời gian đo gồm đọc và thao tác, không đo được mức tập trung. Thời gian nghỉ giữa các câu không tính. Không loại hậu nghiệm các câu chậm hay chuyển thẻ.
- Kết quả chính mô tả là `exact_rate`, tỷ lệ trùng cả nguồn và tập dòng trong hạn trên các câu có tham chiếu. Người tham gia hết giờ tính là không khớp. Trọng tài hết giờ khiến câu đó chưa phân giải ở cả ba nhánh. Báo cả số câu chưa phân giải, số bất đồng, số hết giờ, trung vị thời gian, số khớp riêng nguồn và `exact_per_hour` tính trên tổng thời gian mọi câu kể cả câu chưa phân giải. Nếu không có tham chiếu, tỷ lệ và năng suất để trống.
- Mỗi cặp so sánh theo câu đến từ ba người khác nhau. Kỹ năng, học qua các câu, nhớ gợi ý, vai trò nổi bật của dòng tô và thiên lệch chọn mẫu đều có thể ảnh hưởng kết quả. Tên quy tắc có thể gợi nguồn, mẫu có nhiều câu liên quan gửi đề nghị, và nhiều tập dòng có thể cùng hợp lý. Đối chiếu tuyệt đối dễ bỏ sót các phương án khác. Ba người không đủ để suy rộng hay khẳng định quan hệ nhân quả.
