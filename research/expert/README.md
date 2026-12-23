# Phiếu hỏi chuyên gia tín dụng

Đáp án chuẩn hiện do SQL của chính dự án sinh ra. Phiếu này cho 1–2 người am hiểu luật tín dụng chấm độc lập một mẫu nhỏ, và trả lời sáu câu về cách hiểu quy tắc.

## Dùng

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -B -m research.expert.form
```

Lệnh tạo hai tệp trong `results/loan/expert/`:

| Tệp | Việc cần làm |
|---|---|
| `Phieu-chuyen-gia.html` | Gửi cho chuyên gia. Mở bằng trình duyệt, không cần mạng hay cài đặt |
| `KHONG-GUI-dap-an.json` | Giữ lại. Tệp này chứa đáp án của ta |

Mỗi người gửi lại một tệp `tra-loi-….json`. Chấm một hoặc hai người:

```powershell
& $py -X utf8 -B -m research.expert.score nguoi-1.json nguoi-2.json
```

Kết quả ở `results/loan/expert/KET-QUA.md`: câu trả lời về cách hiểu, tỉ lệ đồng ý với đáp án chuẩn theo từng quy tắc, mức trùng giữa hai người (Cohen's kappa) và danh sách hồ sơ khác nhau.

## Cách chọn mẫu

- 35 hồ sơ dev: bảy quy tắc có vi phạm thật, mỗi quy tắc ba hồ sơ "không đạt" và hai hồ sơ "đạt". Không đọc D4 hay External. Đổi số bằng `--violations` và `--others`.
- R09 cho cùng câu hỏi với R05 nên không hỏi lại.
- Hồ sơ được rút theo một hàm băm cố định, không chọn tay. Thứ tự đạt và không đạt được trộn.
- Phiếu không nêu mã quy tắc, kết luận của ta hay mã hồ sơ gốc.

## Giới hạn

- Mẫu nhỏ và cố ý chọn nhiều vi phạm. Tỉ lệ đồng ý chỉ mô tả các hồ sơ này, không phải độ chính xác chung.
- Câu hỏi nêu mục đích của quy tắc bằng lời thường, không chép nguyên điều kiện SQL. Vì vậy một chỗ khác nhau có thể do cách hiểu luật, không phải do SQL sai. Đối chiếu với phần A trước khi kết luận.
- Tên hoạt động do nhóm tác giả dịch. Tóm tắt điều khoản cũng vậy; nguyên văn tiếng Anh có trong phiếu.
- Nếu chuyên gia hiểu khác ở phần A, đáp án chuẩn của quy tắc đó phải được xem lại. Số External đã chạy vẫn đúng theo cách hiểu cũ; cần nêu rõ cả hai khi viết bài.
