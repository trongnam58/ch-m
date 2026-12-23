# Kết luận đổi vì cách đọc luật, hay vì thiếu bằng chứng?

Hai nguyên nhân này thường bị trộn vào nhau. Phép đo này tách chúng, trên tám quy tắc có câu hỏi mở trong [openlaw](../../openlaw/README.md).

- **Cách đọc luật:** trên log sạch và đầy đủ, có một cách đọc khác làm "vi phạm" thành "không vi phạm" hoặc ngược lại.
- **Thiếu bằng chứng:** giữ nguyên cách đọc hiện tại, bộ kiểm SQL thường không còn cho cùng câu trả lời khi log bị lỗi hoặc bị che theo quyền. Nói ngược lại và không trả lời được đều tính vào đây: ở F1–F9, 9.123 trong 13.739 lần đổi là không trả lời được; ở thiếu quyền chỉ 101 trong 1.430.

```powershell
& $py -X utf8 -B -m research.sensitivity.measure --workers 3   # khoảng 5 phút, offline
```

Chỉ dùng 125 hồ sơ dev. Hệ thống được thiết kế trên chính các hồ sơ này, nên đây là **số mô tả, không phải phép thử**. External và D4 không được đọc.

## Kết quả, 23-12-2026

Khoảng trong ngoặc là 95%, lấy lại mẫu theo hồ sơ.

| Tình huống | Không đổi | Chỉ do cách đọc luật | Chỉ do thiếu bằng chứng | Cả hai |
|---|---|---|---|---|
| Log sạch, thấy hết | 65,7% | 34,3% [30,5; 38,1] | 0% | 0% |
| Lỗi F1–F9 | 43,8% | 24,4% [21,6; 27,3] | 21,9% [20,3; 23,4] | 9,9% |
| Lỗi F10–F18 | 61,1% | 32,0% [28,3; 35,6] | 3,7% [2,8; 4,5] | 3,3% |
| Thiếu quyền | 49,5% | 18,5% [15,6; 21,5] | 18,3% [16,2; 20,4] | 13,7% |
| Thiếu quyền + F1–F9 | 40,4% | 15,0% [12,6; 17,6] | 25,2% [23,1; 27,3] | 19,3% |
| Thiếu quyền + F10–F18 | 51,5% | 19,1% [15,9; 22,5] | 13,3% [10,7; 15,9] | 16,1% |

1. **Có đủ bằng chứng vẫn chưa đủ.** Trên log sạch và thấy hết, 34,3% kết luận vẫn tùy cách đọc luật. Sửa dữ liệu hay mở thêm quyền không giải quyết được phần này, chỉ người am hiểu luật mới làm được.
2. **v9.0 xử lý được phần lớn phần do bằng chứng, trừ F10–F18.** Bảng dưới chỉ xét các cặp mà bằng chứng làm SQL đổi câu trả lời.
3. **Phụ thuộc cách đọc tập trung ở vài quy tắc.** Trên log sạch: R12 93%, R15 83%, R16 68%; năm quy tắc còn lại 14–22%. Một con số chung cho mọi quy tắc sẽ che mất điều này.

### v9.0 nói gì khi bằng chứng làm SQL đổi câu trả lời

"Trùng" và "trái" là so với cách đọc luật đang giả định. Ở nhóm "cả hai", chính cách đọc đó còn để ngỏ, nên "trùng" không có nghĩa là đúng luật.

| Tình huống | Chỉ do bằng chứng: trùng / trái / im | Cả hai: trùng / trái / im |
|---|---|---|
| Lỗi F1–F9 | 56,2% / 1,7% / 42,1% | 44,9% / 3,7% / 51,5% |
| Lỗi F10–F18 | 0,0% / **11,4%** / 88,6% | 0,0% / **24,3%** / 75,7% |
| Thiếu quyền | 14,0% / 0,0% / 86,0% | 8,2% / 0,0% / 91,8% |
| Thiếu quyền + F1–F9 | 27,5% / 0,6% / 72,0% | 13,8% / 1,3% / 84,9% |
| Thiếu quyền + F10–F18 | 15,8% / 0,8% / 83,4% | 10,2% / 2,3% / 87,6% |

- Ở các cặp mà bằng chứng không làm đổi gì, v9.0 gần như không trái: 3 lần trong cả sáu tình huống.
- Ở F10–F18, khi bằng chứng làm đổi câu trả lời thì v9.0 không cứu được cặp nào: hoặc im, hoặc sai. Nhóm này chỉ chiếm 7% số cặp, nên tỉ lệ sai chung vẫn thấp và dễ che mất điểm yếu này.
- Khi chỉ cách đọc luật còn mở, v9.0 vẫn kết luận như thường. Chỉ lớp openlaw cho người dùng biết điều đó.

## Thứ tự học được có trả lời trước câu hỏi Q1 không?

v9.0 học thứ tự các bước từ log sạch. Ở một trong năm phần chia của dev (22 hồ sơ), nó học rằng `O_Sent (online only)` luôn đứng trước `O_Accepted`, tức điều gần với câu Q1 đang hỏi; bốn phần kia không đủ số lần để học. Thứ tự này chỉ được dùng để đặt chỗ cho một bước mất giờ. Trên dev không có cặp nào vừa thuộc phần chia đó vừa cần đặt chỗ như vậy, nên nó không ảnh hưởng tới số nào ở đây. Phép kiểm này không nói gì về dữ liệu khác.

## Giới hạn

- Sáu câu hỏi do dự án viết, chưa có luật sư xác nhận. Thêm câu hỏi thì phần "do cách đọc" chỉ có thể tăng.
- Mức mất bằng chứng do bộ sinh lỗi quyết định. Tỉ lệ giữa hai nguyên nhân vì vậy chỉ đúng cho các tình huống này.
- 16 trong 22 quy tắc không khớp hẳn với khoản luật được trích, xem [rule_audit](../rule_audit/README.md). "Cách đọc" ở đây là cách đọc quanh quy tắc đã viết, không phải mọi cách hiểu Chỉ thị.
