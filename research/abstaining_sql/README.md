# SQL biết từ chối: v9.0 hơn được bao nhiêu ngoài việc im lặng đúng lúc?

**Làm sau khi đã biết mọi kết quả, chỉ trên 125 hồ sơ dev.** Đây là phép so để hiểu v9.0, không phải giả thuyết đã đăng ký, và không chạy trên External hay D4.

Đường cơ sở lấy kết luận SQL trên phần được xem rồi học khi nào nên im lặng. Nó dùng đúng cách học, cách đặt ngưỡng 0,5% và cách chia năm phần của v9.0. Nó chỉ thấy quy tắc, kết luận SQL và việc quy tắc có đọc đủ thứ nó cần hay không. Nó không phục hồi sự kiện và không biết dấu hiệu log hỏng. Một đường cơ sở nữa không học gì: "thấy đủ mới trả lời", tức lặp lại kết luận SQL khi thấy đủ thứ quy tắc đọc, ngoài ra im lặng.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
& $py -X utf8 -B -m research.abstaining_sql.measure   # lần đầu dựng bảng dev, khoảng 10 phút; sau đó vài giây
```

## Kết quả dev, 23-12-2026

Mỗi ô là **độ phủ / tỉ lệ sai / vi phạm bị nói đạt hoặc không áp dụng**. R05 và R09 có cùng nhãn ở cả 125 hồ sơ, nên từ hàng thứ hai chỉ tính một.

| Quy tắc | Cách làm | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| Tám quy tắc | SQL | 69,2% / 23,68% / 598 | 71,0% / 11,12% / 1.789 | 87,7% / 3,18% / 295 | 53,6% / 27,94% / 6.759 | 62,9% / 18,43% / 1.637 |
| | Thấy đủ mới trả lời | 48,3% / 0,00% / 0 | 71,0% / 11,12% / 1.789 | 87,7% / 3,18% / 295 | 38,9% / 11,14% / 776 | 46,8% / 1,64% / 152 |
| | SQL biết từ chối | 41,1% / 0,00% / 0 | 48,2% / 0,48% / 49 | 65,4% / 1,42% / 78 | 27,5% / 0,45% / 19 | 36,5% / 1,00% / 38 |
| | v9.0 | 49,5% / 0,00% / 0 | 77,4% / 0,93% / 157 | 81,9% / 1,43% / 83 | 41,0% / 0,95% / 108 | 45,9% / 1,02% / 38 |
| R05, R09 tính một | SQL biết từ chối | 40,2% / 0,00% / 0 | 49,6% / 0,51% / 39 | 66,3% / 1,53% / 68 | 28,0% / 0,48% / 14 | 36,2% / 0,97% / 30 |
| | v9.0 | 50,1% / 0,00% / 0 | 79,0% / 1,00% / 157 | 83,8% / 1,56% / 73 | 42,6% / 1,05% / 107 | 47,2% / 1,01% / 30 |
| Như trên, bỏ R12 | SQL biết từ chối | 38,5% / 0,00% / 0 | 46,0% / 0,37% / 39 | 61,6% / 1,97% / 68 | 26,5% / 0,25% / 14 | 34,5% / 1,21% / 30 |
| | v9.0 | 49,8% / 0,00% / 0 | 78,4% / 0,58% / 34 | 80,8% / 1,93% / 73 | 42,7% / 0,35% / 7 | 46,2% / 1,23% / 30 |
| R07 và R17 | SQL biết từ chối | 14,4% / 0,00% / 0 | 39,3% / 0,28% / 9 | 54,8% / 4,96% / 53 | 6,7% / 0,00% / 0 | 7,7% / 11,26% / 17 |
| | v9.0 | 16,8% / 0,00% / 0 | 74,9% / 0,21% / 7 | 69,4% / 5,47% / 53 | 12,6% / 0,10% / 2 | 11,1% / 7,87% / 17 |

- Ở lỗi F1–F9, phần lớn độ phủ của v9.0 **không** đến từ việc biết im lặng: 77,4% so với 48,2%.
- v9.0 trả giá bằng tỉ lệ sai cao hơn đường cơ sở (0,93% so với 0,48%). Phần lớn số vi phạm bị nói đạt thêm nằm ở R12.
- Chỉ thiếu quyền mà log không hỏng thì 0% sai không phải là thành tích riêng của v9.0: "thấy đủ mới trả lời" cũng 0% sai, phủ 48,3% so với 49,5%. Khi log hỏng thì cách đó sai 11%.
- Hai cách ở hai điểm khác nhau của cùng một ngưỡng, nên đừng so độ phủ mà bỏ qua tỉ lệ sai.
- R07 và R17 chỉ có 20 hồ sơ vi phạm trên dev. Đọc hàng đó như mô tả.
