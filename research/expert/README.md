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

**Hiện chưa có chuyên gia.** Chủ dự án đã chọn [bản chốt sáu điểm](CHOT-CACH-HIEU.md) do AI soạn. Phiếu và phần dưới đây để dành khi tìm được người.

## Dùng mô hình AI khi chưa có chuyên gia

```powershell
& $py -X utf8 -B -m research.expert.ai prompts   # viết phan-A.md và phan-B.md vào results/loan/expert/ai/
& $py -X utf8 -B -m research.expert.ai score     # đọc các câu trả lời, viết KET-QUA-AI.md
```

1. Chọn ít nhất ba mô hình của ba hãng khác nhau. Ghi lại tên, phiên bản và ngày hỏi.
2. Với mỗi mô hình, mở **một cuộc trò chuyện mới**, tắt bộ nhớ, gửi `phan-A.md`. Lưu câu trả lời thành `<mô hình>-A.json`.
3. Mở **một cuộc trò chuyện mới khác**, gửi `phan-B.md`. Lưu thành `<mô hình>-B.json`. Phần B nêu quy ước của ta, nên gửi chung sẽ gợi ý đáp án cho phần A.
4. Không cho mô hình này xem câu trả lời của mô hình kia, không nêu kết quả của ta và không hỏi lại để được câu trả lời khác.

Quyết định trước khi xem câu trả lời: kết quả AI **không đổi quy tắc hay nhãn**. Phần A chỉ dùng để nói kết luận nào phụ thuộc cách hiểu luật; phần B chỉ kiểm việc đọc hồ sơ. Trong bài gọi là "rà soát bằng mô hình ngôn ngữ", không gọi là chuyên gia. Đáp án chuẩn vẫn chưa được người am hiểu luật xác nhận.

Báo cáo có thêm cột kienquang (`1310a41`). Phần A lấy từ quy tắc và nhãn họ công bố; phần B là bộ kiểm của họ chạy trên cùng 35 hồ sơ. Quy tắc của họ và của ta cùng một bộ, nên trùng nhau không phải kiểm chứng độc lập. Cần bốn tệp mã của họ như [upstream.py](../compare_github/upstream.py) ghi.

## Cách chọn mẫu

- 35 hồ sơ dev: bảy quy tắc có vi phạm thật, mỗi quy tắc ba hồ sơ "không đạt" và hai hồ sơ "đạt". Không đọc D4 hay External. Đổi số bằng `--violations` và `--others`.
- R09 cho cùng câu hỏi với R05 nên không hỏi lại.
- Hồ sơ được rút theo một hàm băm cố định, không chọn tay. Thứ tự đạt và không đạt được trộn.
- Phiếu không nêu mã quy tắc, kết luận của ta hay mã hồ sơ gốc.

## Giới hạn

- Mẫu nhỏ và cố ý chọn nhiều vi phạm. Tỉ lệ đồng ý chỉ mô tả các hồ sơ này, không phải độ chính xác chung.
- Phần B in sẵn quy ước của từng quy tắc, nên chỉ kiểm việc đọc hồ sơ. Đồng ý ở phần B **không** có nghĩa quy ước đúng luật; chuyện đó chỉ phần A trả lời.
- Phần B chỉ hiện khi phần A đã trả lời hết, để quy ước không gợi ý câu trả lời. Người trả lời vẫn sửa lại phần A được; phiếu chỉ xin họ đừng làm vậy.
- Số đếm trong phần A lấy từ 125 hồ sơ dev ngày 23-12-2026 và được ghi tay trong `questions.json`.
- Phiếu đầu tiên (`701cb2cf31db`) không nêu kênh gửi ở phần B và thiếu định nghĩa luật ở phần A. Không dùng phiếu đó nữa.
- Tên hoạt động do nhóm tác giả dịch. Tóm tắt điều khoản cũng vậy; nguyên văn tiếng Anh có trong phiếu.
- Nếu chuyên gia hiểu khác ở phần A, đáp án chuẩn của quy tắc đó phải được xem lại. Số External đã chạy vẫn đúng theo cách hiểu cũ; cần nêu rõ cả hai khi viết bài.
