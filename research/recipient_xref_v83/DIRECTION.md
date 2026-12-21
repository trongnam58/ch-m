# Giải thích kết quả kiểm tra tuân thủ theo quyền người nhận

**Quyết định ngày 21-12-2026.** Trọng tâm nghiên cứu là tìm lời giải thích có đủ căn cứ trong giới hạn người nhận được phép biết. KG liên kết các điều khoản và bằng chứng nghiệp vụ. Bộ kiểm ký hiệu xác minh điều kiện áp dụng, bằng chứng và quyền công bố. Mô hình học máy có thể xếp hạng ứng viên. Quyết định tuân thủ và cấp quyền không phụ thuộc vào LLM.

**Câu hỏi chính** — Với cùng hồ sơ và chính sách truy cập, có thể tăng tỷ lệ trả lời đủ căn cứ mà vẫn bảo vệ cả những dữ kiện người nhận có thể suy ra từ câu trả lời hay không?

## Ví dụ định hướng

Trong [thử nghiệm R12](README.md), người nhận thấy các dòng sự kiện giống hệt nhau ở hai hồ sơ giả lập. Một hồ sơ có thêm cuộc gọi bị ẩn. Hai kết quả `SATISFIED` và `UNKNOWN` giúp người nhận phân biệt chúng.

- Nếu người nhận được biết trạng thái nhưng không được đọc chi tiết cuộc gọi, có thể trả trạng thái và căn cứ công khai.
- Nếu chính sách còn bảo vệ việc cuộc gọi có xảy ra hay không, hai phản hồi phải giống nhau về những gì người nhận quan sát được. Kiểm tra cả lý do từ chối, số bằng chứng và gợi ý bổ sung quyền.

## Phạm vi triển khai

1. **Xác định căn cứ.** Người đọc độc lập phân biệt tham chiếu cung cấp bối cảnh với điều kiện, ngoại lệ và phạm vi áp dụng. Ghi rõ khi nào điều khoản được dẫn chiếu làm thay đổi kết luận. Không biến mọi cạnh `REFERS_TO` thành nghĩa vụ.
2. **Kiểm tra nội bộ.** Tính kết quả trên hồ sơ đầy đủ trong phạm vi xử lý được cấp phép. Xác minh sự kiện thuộc đúng hồ sơ và offer. Lưu riêng kết quả nội bộ, các căn cứ cần thiết và những phương án chứng minh tương đương. Phân biệt thiếu dữ liệu nguồn với thiếu quyền xem.
3. **Xác định quyền tại thời điểm hỏi.** Tách quyền đọc trường hoặc sự kiện, quyền xem bằng chứng và quyền biết kết luận suy ra. Xét vai trò, mục đích, phân công, thu hồi và việc người hỏi đã tham gia xử lý hồ sơ. Dùng lịch sử nghiệp vụ để kiểm tra xung đột lợi ích khi có ánh xạ danh tính đáng tin cậy. BPIC 2017 thiếu lịch sử cấp quyền đầy đủ nên phải ghi rõ phần mô phỏng.
4. **Trả lời và ghi nhận.** Chọn tập bằng chứng nhỏ nhất thỏa cả tính đầy đủ và quyền công bố. Khi không thể công bố trọn vẹn, chỉ trả mức được phép hoặc chuyển người có thẩm quyền. Ghi riêng thời điểm, bí danh người hỏi, mục đích, phiên bản chính sách, quyết định truy cập và loại phản hồi. Giới hạn quyền đọc nhật ký này và tránh sao chép dữ liệu nhạy cảm vào nhật ký.

## Cách kiểm chứng

| Câu hỏi | Đối chứng | Chỉ số cần báo cáo |
|---|---|---|
| Tham chiếu chéo có giúp áp dụng đúng quy tắc? | Tra cứu phẳng, KG và SQL có cùng quan hệ. Dùng cặp hồ sơ khác nhau ở điều kiện áp dụng đã được người đọc xác nhận. | Tỷ lệ đúng đồng thời kết luận và tập nguồn. Tách câu một bước, nhiều bước và ngoại lệ. |
| Tìm lại bằng chứng có giảm từ chối không cần thiết? | Lọc log rồi kiểm, kiểm đầy đủ rồi che trường, chọn đường chứng minh theo quyền. | Tỷ lệ trả đủ căn cứ trên các yêu cầu có phương án hợp lệ theo đáp án độc lập, số từ chối có thể tránh, số sự kiện công bố. |
| Kiểm soát suy luận có bảo vệ được dữ kiện ẩn? | Cùng bộ chọn bằng chứng, lần lượt tắt và bật kiểm tra thông tin suy ra. Thử cả chuỗi câu hỏi liên tiếp. | Tỷ lệ cặp phải giữ kín nhưng phân biệt được qua phản hồi, số lần công bố trái quyền và tỷ lệ trả lời hữu ích. |

So sánh độ hữu ích ở cùng mức bảo vệ. Báo cáo riêng từng phản ví dụ tiết lộ trái quyền. Từ chối toàn bộ sẽ có tỷ lệ trả đủ căn cứ bằng không nếu có yêu cầu hợp lệ. Không suy rộng việc vượt qua một bộ thử hữu hạn thành bảo đảm riêng tư tuyệt đối.

## Ranh giới với thực nghiệm hiện có

[v8.3](../../V8.3.md) là mốc đối chứng cho 22 chỉ báo kỹ thuật. Giữ nguyên [giao thức BPIC83](../../BPIC83.md) và quyền mở D4 của chủ dự án. [Số liệu thăm dò](summary.json) dùng để thiết kế phép thử. Cần bộ đánh giá độc lập cho hướng mới, với đáp án về căn cứ và quyền công bố được duyệt trước khi chấm. Đo riêng lợi ích cho người thật nếu tổ chức nghiên cứu người duyệt.

**Bước triển khai đầu tiên** là đặc tả hai chính sách R12 ở trên và bộ kiểm thử cặp hồ sơ. Dùng R21 để kiểm tra khi nhãn giữ nguyên nhưng thiếu quyền công bố và R15 để kiểm tra việc chọn chứng minh thay thế. Sau đó chọn một chuỗi tham chiếu có điều kiện áp dụng đã được xác nhận độc lập. [Đánh giá khả năng viết bài và đối chứng trên dev](CONFERENCE_REVIEW.md) giải thích cách chọn các quy tắc này.
