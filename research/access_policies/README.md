# Kết quả có phụ thuộc vào chính sách quyền không?

BPIC2017 không ghi quyền của ai, nên chính sách đang dùng là suy đoán từ hành vi. Phép thử này đo v9.0 dưới năm chính sách, từ "chỉ thấy việc mình làm" đến rất lỏng. Mô hình học một lần dưới chính sách đang dùng rồi giữ nguyên, giống khi quản trị viên sửa quyền mà không huấn luyện lại.

Tiêu chí chốt trước khi chạy: tỉ lệ sai trên mọi câu kết luận, cận trên KTC 95%, không quá 1% ở mỗi tình huống (như H1 của v9.0).

## Kết quả, 23-12-2026

**Bốn trên năm chính sách đạt.** Mỗi ô là độ phủ / tỉ lệ sai trên cả 21 quy tắc, log sạch nhưng thiếu quyền.

| Chính sách | Phần hồ sơ thấy được | SQL trên phần được xem | v9.0 | Cận trên ≤ 1% ở cả ba tình huống |
|---|---|---|---|---|
| Chỉ thấy việc mình làm | 14% | 20,2% / 39,17% | 10,1% / 0,99% | **không đạt** (tới 1,66%) |
| Chặt: 8 vai trò, cần 1/2 số người làm | 61% | 51,5% / 20,38% | 32,6% / 0,03% | đạt |
| Đang dùng: 5 vai trò, cần 1/3 | 72% | 66,3% / 12,75% | 45,5% / 0,00% | đạt |
| Lỏng: 3 vai trò, cần 1/5 | 73% | 67,0% / 12,75% | 46,2% / 0,00% | đạt |
| Rất lỏng: 3 vai trò, cần 1/20 | 89% | 76,2% / 4,62% | 58,7% / 0,00% | đạt |

- Khi người xem thấy từ 61% hồ sơ trở lên, quyền hẹp hơn làm v9.0 nói ít đi mà tỉ lệ sai vẫn thấp. SQL thì sai nhiều lên.
- Tiêu chí tính trên cả 21 quy tắc. Chỉ xét tám quy tắc có vi phạm thật thì tỉ lệ sai của v9.0 lên tới 1,07% (chính sách rất lỏng, F1–F9) và 1,02% (chính sách đang dùng, F10–F18).
- Khi người xem chỉ thấy khoảng một phần bảy hồ sơ, tình huống mô hình chưa từng học, cận trên vượt 1%. Nếu định dùng chính sách hẹp như vậy, cần học lại mô hình dưới chính sách đó rồi đo lại; việc học lại có đủ hay không thì chưa thử.
- Câu trả lời của bộ kiểm gần như không phụ thuộc chính sách: phủ 99,5% ở cả năm. Mức lộ thông tin dưới các chính sách khác chưa được đo.

## Chạy lại

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
& "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe" -X utf8 -B -m research.access_policies.measure --workers 3
```

Lệnh chạy offline trên 125 hồ sơ dev, không đọc D4 hay External. Mất khoảng 18 phút với ba tiến trình. Nó dừng nếu chính sách đang dùng không cho lại đúng số đã công bố. Kết quả ở `results/loan/workflow_v90/access_policies/REPORT.md`.

Giới hạn: đây vẫn là các chính sách giả định, và số dev chỉ có tính mô tả. Nó cho biết kết luận có vững khi quyền thay đổi không, không cho biết quyền thật của ngân hàng.
