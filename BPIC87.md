# BPIC 2017 · v8.7 · Kiểm tra theo bằng chứng và chi phí duyệt

V8.7 là bản nghiên cứu trên **125 hồ sơ dev** của BPIC 2017 với 4.800 sự kiện. Giữ [v8.6](BPIC86.md) và bộ kiểm v5.5 làm mốc. Bộ chạy này không có tùy chọn D4, không gửi dữ liệu ra ngoài và không dùng khóa API. Mọi kết luận đều là chỉ báo theo 22 quy tắc kỹ thuật của dự án. Chưa có kết luận pháp lý hay số liệu tiết kiệm thời gian thực tế.

## Chạy trên máy của dự án

Cần PowerShell 7, Python trong môi trường dự án và kết quả dev v8.6 đã xác minh. Có thể dùng `-Python` để chỉ định đường dẫn Python. Nếu máy mới thiếu kết quả v8.6, chạy `.\Run-Study86.ps1 -Mode Dev` sau khi chuẩn bị đầu vào theo hướng dẫn v8.6. Synthetic chỉ cần mã và dữ liệu cấu hình, không cần kết quả dev.

```powershell
.\Run-Study87.ps1 -Mode Synthetic
.\Run-Study87.ps1 -Mode Test
.\Run-Study87.ps1 -Mode Check
.\Run-Study87.ps1 -Mode Dev
.\Run-Study87.ps1 -Mode Verify
```

- Test chạy v8.7 cùng kiểm thử hồi quy v8.5, v8.6 và các mô phỏng nghiên cứu liên quan.
- Check xác nhận nguồn v8.6, biên nhận, mẫu dev và báo cáo v8.7 nếu có. Dev tính lại toàn bộ thí nghiệm thăm dò. Verify đối chiếu tệp, dấu nội dung, dữ liệu giả lập và cách dựng báo cáo. Dấu nội dung giúp phát hiện thay đổi, không xác thực người cung cấp.
- Báo cáo tổng hợp nằm tại `results/loan/workflow_v87/dev-*/REPORT.md`. Thư mục cùng cấp có `metrics.json` và `manifest.json`. Mỗi bản dùng thư mục theo mã nguồn và đầu vào. Nếu đã có, chạy lại Dev sẽ so khớp kết quả mà không ghi đè.
- Review dùng phong bì cấp quyền từ người vận hành như [v8.6](BPIC86.md). Ví dụ `.\Run-Study87.ps1 -Mode Review -Grant .\operator-grant.json -Budget 105 -Goal flags`. Với nhiều hồ sơ, có thể thêm `"subscriptions": {"R14": 1, "R20": 1, "R21": 1}, "source_budget": 2` bên cạnh `assignments`. Đơn giá đăng ký phải là số nguyên dương. Ngân sách người duyệt và ngân sách nguồn tách riêng. Mẫu JSON chỉ mô tả quyền đã được kiểm tra ở ngoài ứng dụng. Không nhận tệp tự khai của người dùng cuối làm căn cứ xác thực.

## Hai kết quả cần tách riêng

**Chỉ dùng log gốc.** 1.029/1.708 cặp hồ sơ × quy tắc có chuẩn nhị phân được kết luận (60,25%). Cả 1.029 đều là đạt theo kỹ thuật. Còn 679 cặp có chuẩn và 64 cặp R06 ngoài chuẩn đang chờ. Trong 1.029 cặp đã có kết luận, 749 cặp không còn yêu cầu rà soát và 280 cặp còn chờ tài chính. Chưa có bản xuất đối chiếu được xác thực trong dữ liệu thật.

| Hàng công việc | Hồ sơ | Cặp | Lượt tra |
|---|---:|---:|---:|
| Người duyệt | 125 | 743 | 732 |
| Tìm nguồn tài chính | 125 | 314 | 314 |
| Hợp hai hàng | 125 | 1.023 | 1.046 |

Có 34 cặp thuộc cả hai hàng. Chỉ đếm mỗi cặp một lần trong tổng cặp, vẫn tính đủ hai loại việc. Phân công lại 314 yêu cầu chưa chứng minh giảm 314 lượt lao động. Nếu chưa có nguồn tích hợp thì các việc này vẫn treo.

**Giả định có xác nhận.** [Nghiên cứu độ nhạy](v87/study.py) chỉ tạo các tình huống trong bộ nhớ. Những xác nhận này không vào Review và không được lưu làm chứng từ. Từng trường hợp dùng cùng mẫu số. Quy tắc kiểm tra kênh gửi vẫn yêu cầu gửi thư và trực tuyến theo cấu hình gốc.

| Giả định | Cặp kết luận | Tỷ lệ | Hồ sơ hết UNKNOWN kể cả R06 |
|---|---:|---:|---:|
| Chỉ log gốc | 1.029 | 60,25% | 0 |
| Chỉ xác nhận phạm vi | 1.401 | 82,03% | 4 |
| Thêm xác nhận liên kết | 1.457 | 85,30% | 4 |
| Thêm xác nhận lịch sử gọi | 1.542 | 90,28% | 20 |
| Thêm xác nhận lịch sử gửi | 1.646 | 96,37% | 48 |

Kịch bản cuối có 189 phản ví dụ kỹ thuật, còn 62 cặp có chuẩn chưa kết luận và 64 R06 để duyệt. Trong đó 85 hồ sơ có kết luận trên toàn bộ phần chấm được. Vẫn còn 148 lượt tra thủ công và 314 việc tài chính. Trên cùng dev đã dùng để thiết kế, kết quả đối chiếu với chuẩn nội bộ có thể lạc quan. Không dùng 96,37% làm độ phủ thực tế hoặc thay cho độ chính xác.

### Nên lấy nguồn nào trước

[Thuật toán](v87/finance.py) duyệt hết tám tổ hợp ba nguồn với chi phí tự cấu hình. Mỗi phép tính giả định nguồn trả đủ trường, đúng phiên bản, khớp số liệu và có xuất xứ độc lập. Các trường tài chính gồm R20 số tiền yêu cầu, R21 chi phí tháng và R14 số tiền của offer được chấp nhận.

| Nguồn | Hồ sơ xong tài chính trên log gốc | Xong tài chính nếu xác nhận cả lịch sử và liên kết | Hết việc ở cả hai hàng sau mọi giả định |
|---|---:|---:|---:|
| R20 + R21 | 53 | 53 | 48 |
| R20 + R21 + R14 | 93 | 105 | 48 |

Chọn R20 và R21 trước nếu mục tiêu là tối đa hóa số hồ sơ hết việc rồi tối thiểu hóa chi phí. Với mục tiêu tăng số hồ sơ hoàn tất riêng tài chính, R14 còn mang lại giá trị. Không có bộ nguồn tài chính nào tự xóa các việc thủ công hiện tại. Giá mỗi nguồn bằng một trong nghiên cứu, chưa có giá thực tế.

## Luồng kiểm chứng

1. [workflow.inspect](v87/workflow.py) chạy lại kiểm tra trên đồ thị và đối chiếu với kết quả kỹ thuật gốc. [evidence.requests](v87/evidence.py) sinh yêu cầu theo hồ sơ, phiên bản, quy tắc, mục đích và các mốc sự kiện cụ thể. Giữ R06 ngoài mẫu số, không tự động đóng.
2. R03 và R04 cần đủ mọi cặp liền kề và xác nhận khoảng giữa. R02, R10 cần lịch sử trạng thái liên quan. R11 và R22 cần danh mục hủy đầy đủ. Xác nhận liên kết chỉ áp dụng cho quy tắc, sự kiện chấp nhận và offer ghi trên phiếu. Xác nhận R03 có thể cần cả liên kết và phạm vi.
3. R12 cần chứng thực không có cuộc gọi hoàn thành từ lúc mở hồ sơ đến mốc xác minh. Bản ghi bắt đầu, lên lịch, tiếp tục, tạm dừng hoặc hủy kỹ thuật không chứng minh việc hoàn thành. Có 145 mốc cần hỏi trên 85 hồ sơ. Một phản ví dụ đủ bác bỏ yêu cầu phổ quát. Không dựng mốc đầu dựa trên lần gửi đầu tiên thấy trong log.
4. [Bộ lọc giả thuyết](v87/hypotheses.py) xét R05, R07, R09, R16 kể cả khi nới lỏng việc ghép offer. Chỉ giữ trường hợp không có phép ghép đủ số lượt gửi trong cửa sổ thời gian với các kích hoạt thuộc các offer khác nhau. R15 xét lịch gửi trước khi hủy. Muốn kết luận phải có xác nhận danh mục đầy đủ, gồm mọi lần gửi lại và đúng kênh. Với R14, mọi số tiền ứng viên cùng dương chỉ cho biết dấu, vẫn phải xác minh đúng offer.
5. Sau xác nhận, hệ thống dựng lại các đường dẫn bằng chứng liên quan rồi mới [đối soát tài chính](v87/finance.py). Thiếu nguồn, sai tiền tệ hoặc sai phiên bản không đóng yêu cầu. Nếu có dữ liệu mâu thuẫn phù hợp định danh, hệ thống giữ bằng chứng gốc, chuyển kiểm duyệt và ngăn phát hành kết luận nhị phân.
6. [Đối chiếu bản xuất](v87/integrity.py) chỉ so phần dữ liệu đã chọn cho từng quy tắc. Một bản xuất cùng nguồn có thể phát hiện thay đổi sau khi xuất. Nó không chứng minh log ban đầu đầy đủ hay độc lập. Chỉ trường `verified_export` biểu diễn cặp nhị phân có phần dữ liệu khớp bản xuất và đã qua đối soát tài chính nếu cần. Không thay thế chứng nhận v8.3.

### Kết nối nguồn thật

API nội bộ là `workflow.audit_batch` cho người vận hành, `workflow.batch` cho phản hồi theo quyền. Kho chứng từ phải kiểm tra danh tính, thẩm quyền đối với từng loại, nguồn phát hành, nội dung, thời hạn và quyền truy cập trước khi cung cấp hàm `trusted`. Không mặc định tin tệp đầu vào. Chưa có kết nối ngân hàng thật.

- `receipts` là các `Receipt` gắn với yêu cầu nguyên vẹn. Chỉ ký xác nhận sau khi bên quản lý sổ chứng minh nội dung đầy đủ. Nếu tìm thấy sự kiện mới, hợp nhất và chạy lại theo phiên bản mới. Không dùng lại xác nhận cũ.
- `records` là các `FinancialRecord` có loại `metadata` hoặc `external`. Loại đầu bổ sung xuất xứ, phiên bản và tiền tệ đã xác minh cho log, không chứa số tiền. Loại sau chứa số tiền ở nguồn khác. Đối chiếu theo hồ sơ, sự kiện, quy tắc, thời điểm UTC đến nano giây, phiên bản và tiền tệ. Bảng `registry` do bên có thẩm quyền cấp ánh xạ nguồn về họ xuất xứ. Bản sao cùng họ không có giá trị xác nhận độc lập.
- `snapshots` là các `Snapshot` lập trước thay đổi, gắn đúng hồ sơ và `batch_id`. Thời điểm `now`, `valid_from`, `valid_until` dùng giây Unix với khoảng hiệu lực đóng trái, mở phải. Dữ liệu giả trong [synthetic.py](v87/synthetic.py) chỉ để chạy kiểm thử.
- Chỉ trả cho người nhận kết quả đã lọc từ `batch` hoặc trường `public` của `assist`. Quyền xem chỉ mục cho ra danh sách quy tắc. Xem chi tiết cần quyền suy luận từ dữ liệu, toàn bộ sự kiện, đúng người và không có xung đột vai trò. Không gửi hồ sơ nội bộ hoặc chứng từ vào mô hình. Bảng học v8.6 chỉ xếp hạng nguồn được phép tra.

## Kiểm định giới hạn

[Đối chứng SQL](v87/control.py) dựng cạnh thời gian trong SQLite và tìm đường tăng thay cho ghép tham lam. Hai phương pháp đồng ý ở 79/79 phép kiểm bước ghép, trong đó loại 5 đề nghị. Điều này không chứng minh KG vượt SQL. Thêm cuộc gọi bị ẩn đảo 85/85 kết quả R12 và thêm lần gửi bị ẩn đảo 70/74 kết quả gửi đã thử. Các lịch sử khác nhau có thể cho cùng log quan sát.

[Kiểm tra gây nhiễu](v87/stress.py) dùng 226 kịch bản không có tài liệu ngoài, trong đó một log gốc, 135 kịch bản chung và 90 kịch bản mở rộng. Tạo dự đoán trước khi đọc nhãn đối chiếu. Các lượt lặp chung hồ sơ không độc lập. 290 lượt sai ở nhóm mở rộng gồm 49 lần sửa điểm tín dụng, 212 lần sửa trường tài chính, 22 lần mất offer và 7 lần tráo lịch sử. So sánh với bản xuất mô phỏng trước gây nhiễu chỉ đo khả năng phát hiện thay đổi trên các trường đã chọn.

Đợt dev `dev-702134b32acfafc2` có 6.998 biến thể phân biệt. Bảng dưới tính trên các kết luận nhị phân của bộ kiểm trước bước đối soát tài chính. Khi giữ lại toàn bộ hồ sơ nếu có bất cứ trường liên quan nào thay đổi, toàn bộ 11.973 lượt đúng ở nhóm mở rộng cũng bị tạm giữ. Đối chiếu từng quy tắc giữ được 10.919 lượt đúng trong số này.

| Nhóm | Kết luận ban đầu | Sai ban đầu | Giữ được khi đối chiếu từng quy tắc | Sai còn lại | Đúng bị tạm giữ |
|---|---:|---:|---:|---:|---:|
| Log gốc | 1.029 | 0 | 1.029 | 0 | 0 |
| Nhiễu chung | 30.557 | 0 | 16.304 | 0 | 14.253 |
| Nhiễu mở rộng | 12.263 | 290 | 10.919 | 0 | 1.054 |

Các trường hợp bị tạm giữ phải được kiểm tra lại. Chưa có bằng chứng bộ lọc luôn có lợi, đặc biệt ở nhóm nhiễu chung. Trong bài thử F14, thay đổi số tiền yêu cầu lặp trên sự kiện khác làm thay đổi phạm vi R20. Bộ kiểm đã hoãn R20 khi thấy mâu thuẫn. Vì vậy, đối chiếu theo từng quy tắc bảo toàn cả 3.233 lượt đúng khác trong F14.

Dấu SHA-256 của số liệu chuẩn hóa theo `v85.baseline.digest` ở đợt này là `3edb87f39ee877991596a7f40b9c52bb4627a7299a67eaa986236bfa5eaecd37`.

Khi đánh giá triển khai, cần ghi cả thời gian người duyệt, thời gian quản lý nguồn, số yêu cầu không có phản hồi, chi phí truy vấn và số kết luận sai bị bỏ qua. Cần khóa giao thức và bộ so sánh trước khi đánh giá xác nhận trên mẫu độc lập. Chủ dự án tự quyết định thời điểm chạy đợt chính.
