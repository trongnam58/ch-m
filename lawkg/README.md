# Bản thử: từ điều luật gốc đến quy tắc trong KG

Sáu khoản của Chỉ thị 2008/48/EC: 5(1), 6(1), 8(1), 8(2), 11(1), 14(1). Tách riêng khỏi v8.x và v9.0: chỉ dùng lại bộ nạp dữ liệu dev và client LLM của `v90/`. Không đọc External hay D4.

## Cách làm

1. **LLM rút quy phạm** từ nguyên văn khoản luật: ai, phải hay được, sự kiện trước, sự kiện sau, thời hạn, điều kiện. Các sự kiện, thời hạn và điều kiện phải chép nguyên chữ. "Ai" là do LLM chọn; khi câu trích không nêu tên, bản đọc nói rõ để người duyệt tự xem.
2. **Mã kiểm lại, không dùng LLM:** trích dẫn có thật không, thời hạn có khớp không, thứ tự có đúng chữ "before" không, có đủ các mốc "from the day" không, quyền có bị biến thành nghĩa vụ không, điều kiện mở đầu câu ("Where applicable", "if the parties agree") có bị bỏ không, người chỉ được nhận thông tin có bị ghi là người phải làm không, câu "shall be deemed" có bị coi là nghĩa vụ không. Sai thì trả lại, tối đa ba lượt. Vẫn sai thì loại.
3. **LLM nối sự kiện với hoạt động trong log.** Không có dấu vết thì phải nói không có và nêu chứng từ cần thêm. Có nhiều cách nối thì giữ tất cả.
4. **Mã ghép thành các cách hiểu**, thử từng cách trên phản ví dụ, chạy thử trên 125 hồ sơ dev. Kết quả chỉ nói **log cho thấy gì**, không nói hồ sơ có đúng luật hay không, xem bảng dưới. Các cách hiểu thấy khác nhau thì báo "tùy cách hiểu".
5. **KG:** khoản luật → quy phạm → sự kiện → hoạt động, cùng các khoản dẫn tới nó có thể là ngoại lệ.
6. **Người duyệt** chấm từng quy phạm và từng cách hiểu. Chưa duyệt thì `check` không chạy.

7. **Nối với v9.0** (`join`): khi quy phạm và một quy tắc cùng khoản, cùng thứ tự hai sự kiện, mà luật cho thêm một hoạt động quy tắc không tính, mã sinh ra một câu hỏi theo đúng mẫu của [openlaw](../openlaw/README.md). openlaw trả lời bằng mã sẵn có. Không sửa v9.0, không sửa openlaw.

## Kết quả được phép nói gì

| Trên log | Nghĩa |
|---|---|
| đúng thứ tự | Thấy bước trước rồi mới tới bước sau, cùng offer nếu là bước của offer |
| không thấy bước trước | Log không có bước trước. Có thể chưa làm, cũng có thể không được ghi |
| không thấy mốc sau | Chưa có gì để xét |
| đã bắt đầu, chưa ghi hoàn tất | Việc của nhân viên (`W_`) có mở ra nhưng log không ghi là xong. Không tính là đã làm, cũng không tính là không thấy |
| chưa xác định offer | Thiếu mã offer. Hai mã trống không được coi là cùng một offer |
| tùy cách hiểu | Các cách nối luật với log cho kết quả khác nhau |
| trong hạn, ngoài hạn, thiếu mốc tính hạn | Dùng cho quyền có thời hạn. Dùng quyền ngoài hạn không phải là vi phạm |

Kết quả kèm "thiếu bằng chứng" khi hoạt động được chọn chưa chứng minh đủ điều luật đòi, và kèm "nếu khoản này áp dụng" khi quy phạm có điều kiện. Riêng "không thấy mốc sau" không kèm gì, vì chưa có gì để xét. Không có hai cảnh báo đó cũng không có nghĩa là đã đủ chứng cứ. Mỗi lần xảy ra bước sau được xét riêng: một offer thiếu mã không che được bước bị thiếu của offer khác.

## Kết quả nối, 23-12-2026

Từ sáu khoản, bản nháp sinh ra đúng một câu hỏi, cho R07: offer chỉ gửi trực tuyến có tính là đã cung cấp thông tin không. Câu này làm đúng phép đổi của câu Q1 mà nhóm từng viết tay, nên openlaw cho cùng một ghi chú. Đó là hệ quả của cách dựng, không phải bằng chứng thống kê. `join` in đường đi từ câu hỏi về nguyên văn khoản luật.

Kết quả này chỉ cho thấy đường ống chạy được từ đầu tới cuối trên **một** quy tắc:

- Q1 viết tay còn áp dụng cho R05, R09, R15, R16. Bản nháp không sinh ra bốn quy tắc đó.
- Năm câu hỏi viết tay còn lại cũng không sinh ra từ đây.
- Quy tắc đích và cách đọc đang giả định vẫn lấy từ danh mục viết tay của v9.0.
- Hoạt động mà openlaw chưa đọc được thì câu hỏi chỉ được in ra, không đem dùng.
- Câu hỏi lấy từ mọi cách nối của bản nháp, nên bản nháp gộp hay tách các cách nối thì câu hỏi vẫn vậy.

## Chạy

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -B -m lawkg draft --confirm-external   # gọi Cerebras, 12–36 lượt
# đọc results/loan/lawkg/REVIEW.md, điền "có" hoặc "không" vào results/loan/lawkg/review.json
& $py -X utf8 -B -m lawkg join                       # câu hỏi đặt cho v9.0, offline
& $py -X utf8 -B -m lawkg approve
& $py -X utf8 -B -m lawkg check
```

`draft` chỉ gửi văn bản luật công khai và tên hoạt động, không gửi hồ sơ nào. Câu trả lời được lưu, nên dừng giữa chừng thì chạy lại là tiếp. `show` dựng lại bản đọc mà không gọi mạng. Sửa phiếu, bản nháp hay mã sau khi duyệt thì phải duyệt lại. Bản nháp của phiên bản cũ mà thiếu mối nối thì được báo "draft again": chạy lại `draft`.

Kiểm thử: `& $py -X utf8 -B -m pytest -q -p no:cacheprovider lawkg/tests`. Câu trả lời trong kiểm thử do người viết tay, không phải của mô hình.

## Giới hạn

- Trên nghĩa vụ do chuyên gia đánh dấu, các phép kiểm từ chối nhầm 10,3% và còn bỏ lọt nhiều điều kiện bị mất, xem [research/oblex](../research/oblex/README.md). Số đó đo ở bản khóa trước 0.2.
- Bước kiểm bằng mã chỉ chứng minh bản nháp **chép đúng luật**. Nó không chứng minh bản nháp hiểu đúng luật, và không biết việc nối với log có hợp lý không. Hai việc đó là của người duyệt.
- Chỉ dịch được hai dạng: nghĩa vụ về thứ tự có chữ "before" và quyền có thời hạn tính bằng ngày. Dạng khác được ghi vào KG nhưng không kiểm.
- Chỉ đếm hoạt động đã hoàn tất và coi log là đủ, đúng. Phần sự kiện mất hay bị giấu là việc của v8.9 và v9.0, chỉ nối với bản thử này qua `join`.
- Danh sách khoản dẫn tới lấy theo số hiệu, nên có khi thừa. Hai chỗ đã biết là sai, từ Điều 25(2) tới Điều 5 và Điều 8, bị bỏ khi đọc (`source.law_view`) và được liệt kê trong `REVIEW.md`: đoạn đó nói về Quyết định 1999/468/EC. File luật gốc giữ nguyên vì v9.0 cũng dùng. Đây là sửa hai chỗ, chưa phải cách phân giải tham chiếu tổng quát.
- Hai sự kiện cùng một thời điểm không được coi là trước sau, nên báo "không thấy bước trước". SQL của v9.0 báo chưa rõ ở chỗ này.
- Bản nháp nối Điều 8(1) với bốn nhóm hoạt động, có nhóm nối sai. Trên dev, cả 125 hồ sơ ra "tùy cách hiểu". Ở 40 hồ sơ, một trong bốn cách hiểu thấy việc đã bắt đầu mà chưa ghi hoàn tất, ba cách còn lại không thấy bước trước. Đừng đọc số nào ở đây là vi phạm.
- Câu có chữ về thứ tự mà bản nháp ghi là "nội dung" thì không bị từ chối, chỉ được nhắc trong `REVIEW.md` để người duyệt xem lại.
- Sáu khoản không đủ để báo cáo độ chính xác. Bảng so với bản viết tay cũ chỉ cho biết hai bản nháp giống nhau tới đâu.
- Chỉ thị 2008/48/EC đã được Chỉ thị (EU) 2023/2225 thay thế cho hợp đồng mới từ 20-11-2026.
- Ý tưởng cho LLM sửa theo phản hồi của bộ kiểm và thử phản ví dụ có trong [kienquang/neuron_symbolic_MDE](https://github.com/kienquang/neuron_symbolic_MDE). Mã ở đây viết mới.
