# Bốn lượt do chủ dự án chạy: E08, E2E, EBPIC, E10H

Người đọc: chủ dự án. Chưa lượt nào được chạy. Chỉ chạy sau khi phiên kiểm độc lập đã xét mã v10.2. Lệnh chạy bằng PowerShell từ gốc repo:

```powershell
$py = "$env:USERPROFILE\.venvs\nsai-compliance\Scripts\python.exe"
$env:OPENBLAS_NUM_THREADS = '1'; $env:PYTHONHASHSEED = '0'
```

Khóa API đọc từ máy bạn như các lượt trước. Không dán khóa vào lệnh, tệp hay tin nhắn. Trước mỗi lượt, ghi lại dấu mã:

```powershell
& $py -X utf8 -B -c "from v10.__main__ import code_digest; print(code_digest())"
```

Dấu này phải trùng dấu trong [NGHIEM_THU_V102.md](../../NGHIEM_THU_V102.md). Khác thì dừng.

## E08 · Có và không có LLM khi tìm điều khoản

| Mục | Nội dung |
|---|---|
| Kiểm trước | `& $py -X utf8 -B -m v10.bench try` chạy xong, ngoại tuyến. `results/loan/v10.2/bench/run` chưa tồn tại |
| Lệnh | `& $py -X utf8 -B -m v10.bench run --confirm-external` |
| Gửi ra ngoài | Câu hỏi và văn bản luật công khai. Không có hồ sơ |
| Chi phí | 188 lượt gọi nếu không phải hỏi lại, khoảng 40 phút theo ước tính cũ; trần 400 lượt. Giá tiền chưa biết |
| Đầu ra | `results/loan/v10.2/bench/run/metrics.json` và `REPORT.md` |
| Thành công khi | Báo cáo có đủ năm cách trên 32 câu có đáp án và 15 câu không, kèm số lần không trả lời được |
| Chạy lại | Câu đã nhận được giữ trong `results/loan/v10.2/cache`, nên chạy tiếp được. **Chạy lại sẽ ghi đè báo cáo.** Chép báo cáo đầu ra chỗ khác trước. Không đổi câu hỏi rồi chọn lượt đẹp |

## E2E · Đối chiếu đầu cuối với Kiên Quang

Hai chế độ cần mô hình thật; giới hạn ở [ss/README.md](ss/README.md). **Mới đủ điều kiện một phần**: phía ta có đường chạy. Phía kia cần bạn tự chạy bộ sinh của họ từ repo của họ, vì bản ghim không có phần đó.

1. `& $py -X utf8 -B -m research.compare_github.v102 packets DIR` với `DIR` trống ngoài repo.
2. Phía ta, từng mục trong 22 mục, mỗi mục một thư mục luật riêng để bản nháp không trộn nhau: `& $py -X utf8 -B -m v10 read <tệp luật 2008/48> --law LUAT\R07`, rồi
   - chế độ đoạn luật: `... -m v10 study --clause "Art5(1)" --law LUAT\R07 --confirm-external`
   - chế độ toàn văn: `... -m v10 study "<câu hỏi trong gói>" --law LUAT\R07 --confirm-external`
   - đổi sang dòng nộp: `... -m research.compare_github.v102 convert R07 LUAT\R07\draft.json`, gom vào `ta.jsonl`.
3. Phía kia: đưa cùng gói vào bộ sinh của họ, cùng mô hình và cùng số lần hỏi lại, ghi `ho.jsonl` theo mẫu ở đầu `v102.py`. Từ chối thì ghi `"clause": null`. Quy tắc có điều kiện trên trường dữ liệu phải ghi `"guard": [trường, dấu, giá trị]` (R13, R14, R17–R21); điều kiện không viết được như vậy thì ghi vào `"condition"`. Thiếu một trong hai, quy tắc bị chấm là khác. Bộ đổi của phía ta hiện không sinh được `guard`, nên bảy mục đó phía ta sẽ bị tính là sai: **bất lợi cho ta và phải nêu khi trích số**.
4. Chấm: `... -m research.compare_github.v102 score passage ta.jsonl ho.jsonl --given research\iciit2027\handoff\bang-chung\v102\ss\quy_tac_cho_san_1fbeba19.json --out <tệp mới>`. Bên chưa chạy thì ghi `-`; kết quả để trống, không phải 0.

- **Chi phí:** `study` dừng ở tối đa 200 lượt mỗi lệnh. Tổng cho 22 mục chưa biết. Thử một mục trước rồi nhân lên.
- **Thành công khi:** `not run` trống và mỗi bên có đủ 22 mục trong mẫu số.
- **Rủi ro:** chạy lại nhiều lần rồi chọn lượt tốt là gian lận số liệu. Giữ lượt đầu.

## EBPIC · BPIC chính thức

**Chưa đủ điều kiện chạy.** Cần bạn chốt phạm vi trước, vì:

- D4, External và lượt 3.000 hồ sơ đã mở, không chạy lại. Lệnh `v10 new` từ chối chạy.
- Hồ sơ còn lại đang do lượt diện rộng của v9.0 dùng. Muốn gọi một phần là "chưa thấy" thì phải lập danh sách mã hồ sơ và khóa bằng SHA-256 trước khi mở.
- Bộ đo HD5 hiện chỉ đọc 125 hồ sơ dev. Phần đã sẵn sàng cho hồ sơ khác là nhập và nêu việc: `cases`, `policy`, `fields`, `plan --batch` với `--data`, xem [ho_so/README.md](ho_so/README.md). Nó không cần API và không cho số đo đúng hay sai.

Việc của bạn: quyết định danh sách hồ sơ, câu hỏi cần trả lời và ngưỡng, ghi lại trước khi chạy. Sau đó mới viết bộ đo cho đúng phạm vi ấy.

## E10H · Người duyệt thật

Hướng dẫn, lệnh, đồng thuận và quyền dừng: [nguoi_duyet/README.md](nguoi_duyet/README.md). Đầu ra ở `results/loan/v10.2/usertest/real`. Lệnh `make` từ chối khi đã có phiếu. Lệnh `score` ghi đè `score.json`, nên chỉ chấm một lần sau khi thu đủ. Chi phí: khoảng một giờ mỗi người là ước đoán, chưa ai đo.
