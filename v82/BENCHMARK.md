# Đánh giá thăm dò v8.2 trên dev

`v82.benchmark.run(logs, legacy)` mặc định nhận `logs` từ `v52.release.load("dev", False)` và thư mục `results/loan/workflow_v53/dev` ở dạng `pathlib.Path`. Hàm chỉ trả số liệu gộp, không ghi đè kết quả cũ. Cần gói dữ liệu dev và các tệp đối chứng GitHub đã kiểm tra. Chỉ runner phát hành nạp tập chính thức sau khi chủ dự án xác nhận rõ ràng. Khi đó các phép chấm dùng đúng sổ của tập ấy.

## Đầu vào và ranh giới chấm

Hàm kiểm tra dấu của manifest v5.3, SHA-256 sổ dự đoán, tập 125 hồ sơ và từng liên kết hồ sơ – phiên bản sự kiện trên log sạch và 135 kịch bản F1–F9. Khi chạy, ba đối chứng được phát lại từ dự đoán lưu sẵn nếu trùng cả hồ sơ và tập sự kiện. Các phiên bản mới dùng hàm thật của v5.2, kể cả bộ phân loại GitHub với quy tắc cho sẵn, không dùng API.

Hàm suy luận chỉ nhận các dòng quan sát được và kết quả ba đối chứng. Cột vị trí gốc, số seed, mã lỗi, tỷ lệ gây lỗi, nhãn tham chiếu và khóa chọn mẫu không được dùng để ra quyết định. Sau khi tính xong toàn bộ dự đoán, chương trình đọc lại sổ, kiểm lại SHA-256 và mới đưa nhãn kỹ thuật log sạch vào bộ chấm. Đây là tách vai trò trong mã, không phải cô lập bảo mật cấp tiến trình.

## Phương pháp và mẫu số

- `decision` là kết luận kỹ thuật v5.5. `flag` gồm kết luận VIOLATION và cờ chờ duyệt gốc. `screen` thêm yêu cầu thẩm tra R12, R15 chưa xác định nhưng KG theo log thấy dấu hiệu. Không thay đổi quyết định. Xem cả `screen_vs_kg_disagreements` để phát hiện trường hợp hai phương pháp đơn giản trả cùng tập cờ.
- `kg_trace`, `sql_object`, `github` giữ đặc tả từng bộ kiểm. Cột cờ của các nhánh này lấy đúng các kết luận VIOLATION. Các quy ước về lifecycle và đối tượng khác nhau. Không thể quy mọi khác biệt cho kiến trúc.
- `hybrid` phát tín hiệu khi KG theo log trả VIOLATION hoặc khi KG trả CONFLICT đồng thời SQL theo offer trả VIOLATION. Đây là giả thuyết chọn sau khi xem dev. Không tự nâng mâu thuẫn thành kết luận. `hybrid_vs_kg` cho số hồ sơ và số cặp duy nhất có thêm tín hiệu, kể cả ngoài tập chấm.
- `determinate` chỉ tính cặp có nhãn nhị phân trong chuẩn nội bộ trên log sạch. `positives` là số phản ví dụ trong nhóm này. `tp`, `fp`, `fn` đếm cờ trùng, cờ lệch và phản ví dụ không có cờ. Precision và recall chia số cờ trùng lần lượt cho tổng cờ được chấm và số phản ví dụ. F1 bằng 2TP / (2TP + FP + FN). Mẫu số bằng 0 trả null. `unscored_flags` ghi riêng cờ ngoài mẫu chấm.
- Chỉ các nhánh đưa ra phán đoán nhị phân mới báo độ phủ và tỷ lệ bất đồng trong số đã kết luận. Bất đồng bằng số đạt nhầm cộng số báo vi phạm nhầm. Không suy ra người duyệt tiết kiệm thời gian từ số cờ.

## Phân tích độ nhạy

`clean` tách khỏi `common` gồm 9 họ lỗi × 5 mức × 3 seed và `extended` gồm 6 họ F10, F11, F12, F14, F15 và F18 × 5 mức × 3 seed. Chỉ chấm các hồ sơ chịu can thiệp, tính lặp qua các kịch bản. 45 kịch bản chứng từ không trộn vào các chỉ số log. F11 thay đổi chi phí tháng, số tiền chào hoặc cả hai theo seed và trường sẵn có. Phải xem riêng bất đồng của F11 trước khi tin cậy nguồn tài chính.

`families` gộp từng họ. `leave_one_out` lần lượt loại một họ khỏi 9 họ chung, giữ nguyên mọi tham số. `sensitivity` loại R12, R15 và kết hợp với loại F6. Đây là phân tích phụ sau khi xem dev. Các tổng phản ánh tần suất kịch bản trong bộ thử, không ước lượng tần suất lỗi thực tế ở ngân hàng.

`probes` chọn tối đa một sự kiện đủ điều kiện F6 trên mỗi hồ sơ bằng thứ tự băm cố định. So bản sao đổi lifecycle trùng ID với đảo thứ tự, thay thế bản gốc và bản sao mang ID mới. Hai cách đảo thứ tự phải cho cùng dấu tập sự kiện và được dùng chung dự đoán. Các biến thể này không được cộng vào hai lưới chính. Khi đổi ID sự kiện tạo offer, phép thử còn ảnh hưởng định danh gốc nên không thể xem là phép thử thuần túy về lifecycle.

`bootstrap` dùng 3.000 lượt lấy mẫu có hoàn lại, seed 601, ghép theo hồ sơ. Mỗi lượt giữ tất cả quy tắc, kịch bản và các phương pháp của cùng hồ sơ. Chênh lệch F1 là tỷ lệ trong khoảng −1 đến 1, lấy nhánh trước trừ nhánh sau. Khoảng phân vị 95% chỉ sử dụng lượt có hai mẫu số hợp lệ, kèm số lượt. Khoảng này không xử lý thiên lệch từ chọn phương pháp sau khi xem dev hay thay đổi phân bố lỗi ngoài đời.

Các kết quả chỉ đo mức khớp với chuẩn kỹ thuật có cùng nguồn đặc tả với hệ thống. Thẩm định độc lập, thử nghiệm người thật và kiểm tra tính khái quát trên dữ liệu mới là các bước riêng.

## Đối chứng SQL có truy nguyên bằng chứng

`v82.sql_audit.evaluate(rows)` dùng SQLite để truy vấn độc lập 14 mã ngoài tám mã trong `v82.matched`. Từng kết quả ghi trạng thái, lý do, danh sách EventID, các đường dẫn theo lần kích hoạt và phạm vi chỉ báo. Hai bên dùng chung chuẩn hóa đầu vào. Phần truy vấn SQL không gọi bộ kiểm KG. Tách đối chứng này khỏi `sql_object` v5.2 trong bảng gây lỗi vì quy ước xử lý dữ liệu thiếu khác nhau.

- R01, R08, R13 xác nhận một cặp sự kiện đúng thứ tự. R13 áp dụng cho loại hồ sơ Limit raise. Thiếu một đầu của cặp chưa đủ để kết luận vi phạm.
- R02, R10 chỉ báo vi phạm kỹ thuật khi có đủ hai sự kiện mâu thuẫn với quy tắc. Vắng cặp cấm chưa chứng minh được toàn bộ lịch sử.
- R03, R04, R06, R11, R22 chỉ cung cấp dấu vết để kiểm tra tính liền kề, lịch sử từ chối và danh sách offer còn mở. Với R22, cửa sổ 30 × 24 giờ bao gồm thời điểm kết thúc.
- R14, R19 cần đường liên kết từ quyết định qua offer được chấp nhận tới đúng nguồn. R18 xét số kỳ trên offer đã gửi. R20 xác nhận số tiền yêu cầu dương với các giá trị đã ghi nhất quán.

`v82.sql_audit.audit(logs)` hoàn thành các dự đoán SQL trước khi gọi v5.5 để đối chiếu. `same_state` tính cả trạng thái không kích hoạt và chưa rõ. Chỉ trên các cặp có cùng kết luận nhị phân, `same_witness_sets` so tập ID từng đường, bỏ qua thứ tự trình bày, và `same_owner` so danh sách offer của R14, R18, R19. Khác tập ID có thể do tồn tại nhiều đường hợp lệ. Khớp trên dev không chứng minh tương đương mọi trường hợp, đặc biệt ở dữ liệu có nhiều xung đột đồng thời.
