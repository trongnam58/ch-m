# Sàng lọc hồ sơ vay khi nhật ký thiếu bằng chứng

*Bản thảo kết quả thăm dò BPIC 2017 v8.3, ngày 21-12-2026. Chưa có số liệu D4 hoặc người tham gia. Xem [kế hoạch phân tích](ANALYSIS.md).*

## Tóm tắt

Khi một hồ sơ có nhiều đề nghị vay, sự kiện gửi của đề nghị này có thể bị dùng nhầm làm bằng chứng cho đề nghị khác. Một khó khăn khác là dữ liệu bị mất có thể khiến một hành động hợp lệ trông như chưa diễn ra. Chúng tôi tách chức năng gắn cờ cần duyệt khỏi kết luận kỹ thuật và bước xác minh nguồn. Trên 125 hồ sơ phát triển, bộ sàng lọc tăng F1 10,86 điểm phần trăm so với cờ gốc dưới chín họ nhiễu. Mức tăng tập trung ở hai quy tắc. SQL có xét đối tượng đạt F1 gần với bộ sàng lọc. Chưa thấy bằng chứng rõ ràng rằng mô hình neural cải thiện việc chọn liên kết so với cách chọn đề nghị gần nhất sau cùng bước lọc. Kết quả đo khả năng khôi phục chỉ báo của log sạch theo chuẩn nội bộ.

## Thiết kế

Mỗi hồ sơ cung cấp một đồ thị sự kiện và đề nghị vay. Bộ kiểm ký hiệu đánh giá các quan hệ quan sát được theo 22 chỉ báo. Quyết định gốc v5.5 được giữ nguyên. Cờ bổ sung đưa trường hợp thiếu chứng cứ nhưng có dấu hiệu bất thường vào diện thẩm tra. Chứng nhận còn phụ thuộc tính nhất quán và nguồn đối soát. MLP xếp hạng liên kết trước khi người duyệt xác minh. Không có LLM quyết định tuân thủ.

Chúng tôi dùng bảy nhánh trên cùng phiên bản dữ liệu, giữ riêng các phép kiểm có phạm vi khác nhau. Nhánh GitHub chạy bộ phân loại với quy tắc được cung cấp trước. SQL và KG có thể dùng chung giả định. Khác biệt giữa nhánh chịu ảnh hưởng của cả ngữ nghĩa quy tắc, cách xử lý thiếu dữ liệu và kiến trúc. Câu hỏi chính đo thay đổi F1 của cờ trong kịch bản nhiễu. Câu hỏi bổ sung đo độ phủ kết luận, tính nhất quán của chứng cứ, gợi ý liên kết và phân bổ lượt tra cứu.

## Kết quả phát triển

### Sàng lọc

125 hồ sơ chứa 4.800 sự kiện và 2.750 cặp hồ sơ × quy tắc. Trên log sạch có 1.708 cặp với nhãn nhị phân xác định, gồm 251 phản ví dụ kỹ thuật. Cờ gốc và cờ bổ sung đều khớp toàn bộ 251 trường hợp này. Sự trùng khớp trên dữ liệu tạo chuẩn cần được đọc cùng phân tích nhiễu.

| Nhánh | F1 sạch | F1 chung F1–F9 | F1 mở rộng | Precision chung | Recall chung |
|---|---:|---:|---:|---:|---:|
| Cờ gốc | 100,00% | 59,03% | 79,11% | 71,06% | 50,48% |
| Sàng lọc | 100,00% | 69,89% | 82,76% | 75,81% | 64,82% |
| Bộ phân loại GitHub | 75,74% | 48,58% | 53,66% | 52,40% | 45,28% |
| KG theo log | 100,00% | 69,89% | 83,75% | 75,81% | 64,82% |
| SQL theo đối tượng | 100,00% | 70,01% | 83,75% | 68,72% | 71,34% |
| Kết luận tự động | 0,00% | 0,00% | 0,00% | — | 0,00% |
| Kết hợp KG và SQL, thăm dò | 100,00% | 75,13% | 83,75% | 77,83% | 72,61% |

Nhóm chung gồm 7.705 lượt hồ sơ với 106.144 cặp có nhãn xác định tính cả lặp. KTC bootstrap 95% theo hồ sơ cho thay đổi F1 so với cờ gốc là [+9,11, +12,94] điểm phần trăm. So với bộ phân loại GitHub, mức thay đổi đạt +21,31 [+16,07, +26,98]. So với SQL, chênh lệch là −0,12 [−1,45, +1,39]. Khoảng này chưa chứng minh ưu thế hay tương đương. KG theo log và sàng lọc cho cùng cờ trên nhóm chung.

Khi bỏ R12, chênh lệch so với cờ gốc còn +0,88 điểm. Bỏ cả R12 và R15, hai nhánh cùng đạt 57,51%. Đó là hai vị trí duy nhất được bổ sung điều kiện sàng lọc. Không có cơ sở ngoại suy mức tăng sang mọi quy tắc.

### Kết luận và bằng chứng

Hệ thống đưa ra 1.029 kết luận nhị phân, chiếm 37,42% tổng số cặp hoặc 60,25% trong nhóm có nhãn xác định. Tất cả là kết luận đạt theo chỉ báo. Trong số này không có sai khác với chuẩn nội bộ, đồng thời không có kết luận vi phạm tự động hoặc chứng nhận đủ điều kiện. Nếu chỉ lấy kết luận tự động để tìm phản ví dụ, recall bằng 0. Điểm F1 sàng lọc cao do đó không thể dùng thay F1 kết luận.

Trên 1.000 cặp thuộc tám quy tắc ghép KG và SQL, số bất đồng được ghi nhận bằng 0. Trên 1.750 cặp còn lại, phép kiểm SQL bổ sung khớp trạng thái ở 1.750 cặp, trong đó 583 cặp cùng có kết luận nhị phân và khớp tập bằng chứng. Trong bốn cặp mô phỏng đổi offer, hai bộ kiểm có xét đối tượng đổi trạng thái theo đặc tả ở cả bốn cặp. Bộ phân loại GitHub vẫn cho trạng thái đạt sau bốn lần đổi. Các tình huống được thiết kế để phân biệt phạm vi đối tượng.

### Xếp hạng liên kết

Trong 468 truy vấn có 419 truy vấn chỉ còn một ứng viên sau lọc. MLP chọn đúng 463/468, cách chọn gần nhất đúng 461/468. Riêng 49 lượt mơ hồ thuộc 24 hồ sơ, hai nhánh đạt 44/49 và 42/49. Có 5 lượt MLP đúng riêng và 3 lượt đối chứng đúng riêng. Chênh lệch +4,08 điểm với KTC 95% [−9,62, +16,67]. Tỷ lệ đúng chung cao phần lớn phản ánh việc thu hẹp tập ứng viên.

Khi mất sự kiện tạo, việc hoãn đề xuất nếu nghi ngờ thiếu đối tượng gốc giảm số sai từ 106 xuống 10 trên 7.020 lượt, đồng thời số đúng giảm từ 4.979 xuống 4.892. Khi mất đồng thời các dấu vết liên quan, hai phương án đều sai 106 lượt. Một dấu hiệu để phát hiện thiếu dữ liệu cũng có thể biến mất cùng dữ liệu.

### Phân bổ công việc

743 cặp có chi phí tra cứu mô phỏng, 314 cặp cần xác minh nguồn, 34 cặp thuộc cả hai nhóm. Tổng số cặp theo dõi là 1.023. Với một nửa ngân sách mô phỏng, lịch ưu tiên tiếp cận 251 cặp có phản ví dụ so với 162 theo lịch gốc, nhưng chỉ bao quát 294 cặp tổng cộng so với 443. Tập trung vào cờ làm giảm số cặp khác được xem. Đây là phân tích trên dữ liệu đã biết chuẩn, chưa đo thời gian con người hoặc số vấn đề đã xử lý xong.

## Phần cần hoàn tất sau thu thập

| Nội dung | Nguồn cần lấy | Điều kiện diễn giải |
|---|---|---|
| D4 | manifest và `SUMMARY.md` của heldout | Ghi số thực chấm, loại trừ, lịch sử tiếp xúc và mọi sai lệch |
| Hiệu ứng chính | `screening.csv`, `intervals.csv` | Nêu cả số lượt hợp lệ và KTC theo hồ sơ |
| Độ nhạy | `ablations.csv`, `sensitivity.csv`, `rules.csv`, `noise.csv` | Giữ cả nhánh thua và ô không xác định |
| Đối soát | `review.csv`, `sql_audit.csv`, `budgets.csv` | Phân biệt đối soát, yêu cầu và chứng nhận |
| Liên kết | `ranking.csv`, `missing_links.csv`, `loss_totals.csv` | Tách số đúng bị hoãn, số sai tránh được và nhóm mơ hồ |
| Pilot | `report/summary.json` và `aggregate.csv` riêng | Báo số người thực tế, bất đồng, sai khi cho qua và thời gian |

Trước khi nộp bài, xác minh điều kiện sử dụng dữ liệu, ghi nguồn bộ log, mã đối chứng, công trình liên quan và phiên bản công cụ thực tế. Mọi khẳng định về hiệu quả pháp lý đòi hỏi chứng cứ và đánh giá chuyên môn độc lập ngoài thiết kế này.
