# Rà soát lần hai sau D4

Nhánh `development/law-module` tại `46fee51` cùng thay đổi LawKG đang làm. Xem [vòng đầu](RA_SOAT_SAU_D4.md). Các kiểm tra dưới đây dùng 125 hồ sơ dev, phản ví dụ tự tạo và số đếm tổng hợp đã lưu. Không chạy lại D4, không thay mã hay kết quả đã công bố. Đây là phân tích bổ sung sau thực nghiệm.

## 1. Hàng đợi đưa R06 lên đầu dù quy tắc này không được chấm

[Danh sách chấm điểm](../../v90/base/gate.py#L36) loại R06. [Gate.level](../../v90/gate.py#L127) luôn để ngỏ quy tắc đó. [Desk.overview](../../v90/service.py#L99) vẫn tính điểm cho tất cả quy tắc và [bảng tổng quan](../../v90/base/explain.py#L210) lấy năm quy tắc chưa kết luận có điểm cao nhất.

Đã gọi trực tiếp bảng tổng quan với mô hình đúng phần chia của từng hồ sơ, log sạch và chính sách dev. Có 125 hồ sơ và 773 lượt xem theo vai trò, nhiều người có thể xem cùng một hồ sơ.

| Tình huống | Còn ít nhất một mục mở | Chỉ còn R06 | R06 trong năm mục đầu | R06 đứng đầu |
|---|---:|---:|---:|---:|
| Đủ quyền | 125/125 | 71/125 | 125/125 | 116/125 |
| Theo vai trò | 773/773 | 0/773 | 613/773 | 80/773 |

Ở 56,8% hồ sơ đủ quyền, cả 21 quy tắc được chấm đã có kết luận, kể cả kết luận không áp dụng. Vẫn có thể có vi phạm cần người xử lý. Không thể suy ra tiết kiệm được 56,8% công việc. Khi bị hạn chế quyền, tách R06 vẫn để lại việc ở cả 773 lượt xem.

**Đề nghị.** Hiển thị riêng nhóm chưa có chuẩn tham chiếu. Chỉ xếp hạng theo rủi ro trong tập đã được chấm. Báo cáo thêm số hồ sơ có kết luận vi phạm, số còn thiếu căn cứ và số cần xử lý thủ công bắt buộc. Đo lại top 5 ở cấp hồ sơ trước khi dùng kết quả xếp hạng theo cặp để mô tả trải nghiệm người dùng.

## 2. Mất nguyên offer giải thích phần tăng số lỗi của H3 trên D4

Ở 21 quy tắc, thiếu quyền kèm lỗi mở rộng, số phát biểu sai tăng từ 105 lên 153. Dùng cùng định nghĩa [statement_risk](../../v90/base/evaluate.py#L27) và [các ô đếm](../../v90/evaluate.py#L59). F15 xóa sự kiện tạo offer và mọi sự kiện có mã liên kết tới offer đó theo [bộ tạo lỗi](../../v90/core/damage.py#L256).

| Nhóm lỗi D4 | v8.9, sai / đã phát biểu | v9.0, sai / đã phát biểu |
|---|---:|---:|
| F15 | 79/4.518 (1,75%) | 127/5.174 (2,45%) |
| Nhóm mở rộng còn lại | 26/25.595 (0,102%) | 26/25.709 (0,101%) |
| Toàn nhóm | 105/30.113 (0,349%) | 153/30.883 (0,495%) |

Trong F15, cả hai bản có 79 kết luận nhị phân sai trên lượt thực sự áp dụng. Chênh lệch ròng gồm 36 lượt bản mới trả đạt hoặc vi phạm dù quy tắc không áp dụng và 12 lượt trả không áp dụng khi quy tắc áp dụng. Đây là thay đổi của số đếm tổng hợp. Không có căn cứ ghép 79 lỗi thành đúng cùng các lượt giữa hai phiên bản. Trên External, F15 chiếm 17 trong 27 lượt tăng thêm. H3 vẫn phải được báo cáo theo toàn nhóm đã chốt.

**Kiểm tra trên dev.** Dựng lại riêng F15 kèm thiếu quyền, khớp 39 lỗi trên 1.782 phát biểu của v9.0. Cả 10 lượt trả kết luận nhị phân khi không áp dụng đều ở R15, từ hai hồ sơ. 16 lượt báo đạt sai ở R05 và R09 chia đều 8 lượt cho mỗi quy tắc, mỗi quy tắc chỉ liên quan một hồ sơ. Cùng trường hợp có thể được tính ở nhiều mức lỗi và hạt giống. Chưa biết quy tắc nào đóng góp bao nhiêu vào 48 lượt chênh trên D4.

**Đề nghị.** Kiểm riêng tính áp dụng và tình trạng đủ offer trước khi xét đạt hay vi phạm. Thử với trường hợp có và không có nguồn đối chiếu danh sách offer. Nếu mất cả đối tượng mà không còn dấu vết độc lập, cần nêu giả định đầy đủ hoặc yêu cầu đối chiếu. Dùng dev cho thay đổi phương pháp, giữ nguyên H3 trên D4.

### Phạm vi thực tế của các họ lỗi

[Bộ sinh](../../v90/core/damage.py#L32) chỉ định sáu họ mở rộng F10, F11, F12, F14, F15, F18. Bảng `families` của dev và External có đủ sáu. D4 có năm, thiếu F12 ở cả `noise` và `both`. Chưa có cơ sở ghi F12 đạt hay sai 0% trên D4. Tên “F10–F18” là tên nhóm. Nên công bố các họ thực sự có mẫu và số hồ sơ duy nhất cho mỗi họ.

## 3. Đoán loại sự kiện bị hạn chế khác với đoán sự kiện chưa từng thấy

[Access.sees](../../v90/base/rights.py#L46) cho phép xem hoạt động tự thực hiện ngoài danh mục quyền chung của vai trò. [Phép đo suy đoán](../../v90/leak.py#L61) dùng danh mục vai trò để chọn mục tiêu. Vì vậy, có lúc sự kiện hoàn tất đã xuất hiện ngay trong phần người nhận được xem.

Trên dev sạch có 62/9.007 cặp lượt xem và loại hoạt động như vậy, thuộc 59/773 lượt xem. Với log gây lỗi là 59/5.842 cặp, thuộc 54/500 lượt xem. Đây là vấn đề chọn mẫu đánh giá. Chưa thấy bằng chứng có người đọc được một bản ghi trái quyền từ phép thử này.

Đã tái lập các mức tăng khả năng đoán ban đầu của cả hai chế độ trên dev. Sau đó loại riêng từng mục tiêu có đặc trưng `has|<hoạt động>` trong thông tin người dùng đã biết, rồi ước lượng lại bằng cùng cách chia theo hồ sơ.

| Đoán O_Cancelled trên dev sạch | Lượt xem | Trước thông báo | Ba thông báo | Hai thông báo |
|---|---:|---:|---:|---:|
| Ngoài danh mục vai trò | 213 | 83,10% | 91,08% | 90,14% |
| Loại lượt đã thấy hoạt động hoàn tất | 205 | 82,44% | 89,76% | 90,73% |

Thứ tự hai chế độ đổi ở chỉ số này với chênh lệch chỉ hai dự đoán trên 205 lượt. Chưa thể kết luận chế độ nào tốt hơn từ điểm ước lượng đó. Không suy rộng sang D4. Phép đo trên cũng khác với số bit của thông báo trong H8.

**Đề nghị.** Báo cáo riêng hai quần thể, kèm khoảng tin cậy ghép cặp theo hồ sơ. Tách người đã biết câu trả lời qua hoạt động của chính mình. Phân biệt mô phỏng từng người hỏi trong [leak.py](../../v90/leak.py#L65) với hệ thống [cố định kết quả lần đầu](../../v90/service.py#L136) khi nhiều người hỏi cùng một hồ sơ và quy tắc.

## 4. LawKG có thể coi hai mã offer trống là cùng một offer

Dùng bản nháp thật `Art5(1).N1.C1`, tạo hai offer A và B có đủ sự kiện tạo, một sự kiện gửi rồi một sự kiện chấp nhận. Mọi sự kiện đều hoàn tất, khác mã sự kiện và khác giờ.

| Mã trên sự kiện gửi và chấp nhận | LawKG | SQL R07 |
|---|---|---|
| A, A | Đạt | Đạt |
| A, B | Vi phạm | Vi phạm |
| Cùng thiếu mã | Đạt | Chưa xác định |
| Cùng là chuỗi rỗng | Đạt | Chưa xác định |
| Chuỗi `null`, chuỗi `None` | Vi phạm | Chưa xác định |

[LawKG](../../lawkg/readings.py#L101) so trực tiếp mã sau khi gom nhóm. Hai giá trị thiếu có thể bằng nhau. Bộ phản ví dụ hiện có báo 0 lỗi trên cách đọc này. Một phản ví dụ phụ với nhóm đích chứa cả `O_Accepted` và `A_Pending` làm [by_offer](../../lawkg/readings.py#L40) trả false, cho phép lần gửi của A làm căn cứ cho lần chấp nhận B. Trường hợp nhóm đích hỗn hợp là giả lập.

Ở [OpenLaw Q4](../../openlaw/questions.py#L57), hai sự kiện chấp nhận và hủy cùng thiếu mã cũng được coi là cùng offer khi lọc bước kích hoạt. Thử nghiệm này xác nhận lỗi ghép ở bước biến đổi, chưa xác nhận kết luận cuối của v9.0 sai. LawKG đang là bản thử tách khỏi mã chấm D4.

**Đề nghị.** Dùng chung [hàm chuẩn hóa mã](../../v90/core/graph.py#L65), yêu cầu mã có giá trị và truy được về đúng một offer. Khi thiếu mối nối, giữ trạng thái chưa xác định. Kiểm phạm vi theo từng sự kiện đích. Bổ sung ca thử thiếu mã, mã rỗng, trùng nguồn và trộn hoạt động cấp hồ sơ với cấp offer.

## 5. Giới hạn của ngưỡng rủi ro

Với [hàm chọn ngưỡng](../../v90/base/gate.py#L120), cho mỗi hồ sơ một điểm 0,72 và không có lỗi quan sát được. Ở cả 1, 2, 5 và 10 hồ sơ, mức đặt 0,5% đều cho ngưỡng 0,72. Lấy mẫu lại từ toàn ví dụ đúng luôn cho 0 lỗi, kể cả khi mẫu quá ít. Đây là phản ví dụ thống kê, chưa cho thấy các nhóm dùng thực tế có cỡ mẫu nhỏ như vậy. Cần nêu số hồ sơ hỗ trợ từng ngưỡng và gọi 0,5% là mục tiêu hiệu chỉnh. Không dùng nó làm bảo đảm sai số.

## Cách kiểm lại phép phân rã H3

Đoạn Python chỉ đọc tệp tổng hợp có sẵn, chạy trong thư mục chứa `metrics.json` của v9.0.

```python
from pathlib import Path
import json

m = json.loads(Path("metrics.json").read_text(encoding="utf-8"))
for arm in ("v89", "v90_0.5%"):
    for group in (m["families"]["both/F15"], m["methods"]["all"]["rights_extended"]):
        r = group[arm]
        errors = r["wrong"] + r["spurious"] + r["inactive_wrong"]
        total = r["concluded"] + r["spurious"] + r["inactive_claimed"]
        assert abs(errors / total - r["statement_risk"]) < 1e-12
        print(arm, errors, total, r["spurious"], r["inactive_wrong"])
```
