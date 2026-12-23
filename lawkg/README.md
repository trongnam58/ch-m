# Bản thử: từ điều luật gốc đến quy tắc trong KG

Sáu khoản của Chỉ thị 2008/48/EC: 5(1), 6(1), 8(1), 8(2), 11(1), 14(1). Tách riêng khỏi v8.x và v9.0: chỉ dùng lại bộ nạp dữ liệu dev và client LLM của `v90/`. Không đọc External hay D4.

## Cách làm

1. **LLM rút quy phạm** từ nguyên văn khoản luật: ai, phải hay được, sự kiện trước, sự kiện sau, thời hạn, điều kiện. Các sự kiện, thời hạn và điều kiện phải chép nguyên chữ. "Ai" là do LLM chọn, người duyệt phải tự xem.
2. **Mã kiểm lại, không dùng LLM:** trích dẫn có thật không, thời hạn có khớp không, thứ tự có đúng chữ "before" không, có đủ các mốc "from the day" không, quyền có bị biến thành nghĩa vụ không. Sai thì trả lại, tối đa ba lượt. Vẫn sai thì loại.
3. **LLM nối sự kiện với hoạt động trong log.** Không có dấu vết thì phải nói không có và nêu chứng từ cần thêm. Có nhiều cách nối thì giữ tất cả.
4. **Mã ghép thành các cách hiểu**, thử từng cách trên phản ví dụ, chạy thử trên 125 hồ sơ dev. Chỉ kết luận khi mọi cách hiểu cho cùng một kết quả.
5. **KG:** khoản luật → quy phạm → sự kiện → hoạt động, cùng các khoản dẫn tới nó có thể là ngoại lệ.
6. **Người duyệt** chấm từng quy phạm và từng cách hiểu. Chưa duyệt thì `check` không chạy.

## Chạy

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -B -m lawkg draft --confirm-external   # gọi Cerebras, 12–36 lượt
# đọc results/loan/lawkg/REVIEW.md, điền "có" hoặc "không" vào results/loan/lawkg/review.json
& $py -X utf8 -B -m lawkg approve
& $py -X utf8 -B -m lawkg check
```

`draft` chỉ gửi văn bản luật công khai và tên hoạt động, không gửi hồ sơ nào. Câu trả lời được lưu, nên dừng giữa chừng thì chạy lại là tiếp. `show` dựng lại bản đọc mà không gọi mạng. Sửa phiếu, bản nháp hay mã sau khi duyệt thì phải duyệt lại.

Kiểm thử: `& $py -X utf8 -B -m pytest -q -p no:cacheprovider lawkg/tests`. Câu trả lời trong kiểm thử do người viết tay, không phải của mô hình.

## Giới hạn

- Bước kiểm bằng mã chỉ chứng minh bản nháp **chép đúng luật**. Nó không chứng minh bản nháp hiểu đúng luật, và không biết việc nối với log có hợp lý không. Hai việc đó là của người duyệt.
- Chỉ dịch được hai dạng: nghĩa vụ về thứ tự có chữ "before" và quyền có thời hạn tính bằng ngày. Dạng khác được ghi vào KG nhưng không kiểm.
- Chỉ đếm hoạt động đã hoàn tất và coi log là đủ, đúng. Phần sự kiện mất hay bị giấu là việc của v8.9 và v9.0, chưa nối với bản thử này.
- Danh sách khoản dẫn tới lấy theo số hiệu, nên có khi thừa. Ví dụ Điều 25(2) nói về Điều 5a của một quyết định khác.
- Sáu khoản không đủ để báo cáo độ chính xác. Bảng so với bản viết tay cũ chỉ cho biết hai bản nháp giống nhau tới đâu.
- Chỉ thị 2008/48/EC đã được Chỉ thị (EU) 2023/2225 thay thế cho hợp đồng mới từ 20-11-2026.
- Ý tưởng cho LLM sửa theo phản hồi của bộ kiểm và thử phản ví dụ có trong [kienquang/neuron_symbolic_MDE](https://github.com/kienquang/neuron_symbolic_MDE). Mã ở đây viết mới.
