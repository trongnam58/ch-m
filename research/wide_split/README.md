# Cách tách quy tắc khi đọc lượt diện rộng

Ghi ngày 23-12-2026. Lượt diện rộng (nhánh `development/v9.0-wide`, commit `aef499a`) do một thành viên khác chạy.

**Viết trước khi thấy kết quả nào của lượt này.** Lúc ghi, máy của chủ dự án không có thư mục kết quả `results/loan/wide`. Tài liệu này không khẳng định được thành viên kia đã chạy xong hay chưa. Nếu họ xong trước giờ của commit này thì phải nói rõ khi trích dẫn. Cách tách được nghĩ ra **sau** khi đã thấy dev, External và D4, nên nó là cách báo cáo, không phải giả thuyết của v9.0. Mã, tiêu chí và mô hình của lượt chạy không đổi.

## Các nhóm

Lấy từ mục `rules` trong `metrics.json`, vốn đã lưu số đếm theo từng quy tắc. Cộng số đếm rồi mới chia, không lấy trung bình các tỉ lệ.

| Nhóm | Quy tắc | Vì sao |
|---|---|---|
| A. Tám quy tắc | R05, R07, R09, R12, R15, R16, R17, R20 | Như đã công bố, để so với các lượt trước |
| B. Tính R05 và R09 một lần | A bỏ R09 | Hai quy tắc có cùng nhãn ở cả 125 hồ sơ dev, tính cả hai là đếm đôi |
| C. R12 đứng riêng | R12 | 85 trong 251 vi phạm dev, chỉ có nhờ quy ước "cuộc gọi bỏ dở không tính" |
| D. B bỏ R12 | R05, R07, R15, R16, R17, R20 | Kết quả có còn không khi thiếu R12 |
| E. Khớp với khoản luật được trích | R07, R17 | Nhóm "một phần" của [bảng rà quy tắc](../rule_audit/README.md) có vi phạm trên dev, trừ R12 |
| F. Phần còn lại của B | R05, R15, R16, R20 | So với E |

## Báo gì

Với mỗi nhóm và mỗi tình huống, cho SQL, v8.9 và v9.0 mức 0,5%: số cặp, độ phủ, tỉ lệ sai trong các kết luận, số vi phạm bị nói đạt hoặc không áp dụng, và số vi phạm. Nhóm nào cũng được báo, kể cả khi v9.0 kém hơn.

- Chỉ có ước lượng điểm. Lượt chạy không lưu số đếm theo từng hồ sơ cho từng quy tắc, nên không có khoảng tin cậy cho các nhóm B–F.
- Trước khi dùng nhóm B, so số đếm của R05 với R09 trên log sạch. Nếu khác nhau thì nói rõ; nhóm B vẫn giữ nguyên định nghĩa.
- R06 không được chấm.

## Điều dev đã cho thấy, để so

Lỗi F1–F9, nhóm D: v9.0 phủ 78,4%, sai 0,58%. Thiếu quyền + F1–F9: nhóm B sai 1,05%, nhóm D sai 0,35%. Xem [SQL biết từ chối](../abstaining_sql/README.md). Số dev là mô tả vì hệ thống được thiết kế trên dev.
