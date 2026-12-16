# BPIC2017 v3 · Rà soát hồ sơ và kiểm kê yêu cầu lặp

Lệnh `queue` đọc kết quả `expert` v2, giữ nguyên từng quyết định đã lưu và liên kết công việc cùng chứng cứ gốc. Bộ kiểm v3 bổ sung tín hiệu về điểm được ghi nhận tại mốc chấp nhận. Không có quyết định pháp lý mới. Không cần gọi LLM hay tải mô hình.

## Chạy trên tập dev

Từ thư mục dự án, dùng Python 3.11.9 của môi trường đã chuẩn bị. Ví dụ sau chỉ dùng 125 application thực trong tập dev công khai. Thư mục đích phải là đường dẫn mới.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$run = "results/loan/qa_v2_dev/check"
$out = "results/loan/workflow_v3/queue_replay"
& $py scripts/run_loan_v3.py queue --run $run --out $out
if ($LASTEXITCODE -ne 0) { throw "Không thể tạo hàng đợi" }
```

Có thể thêm `--experiment-sha256` với mã SHA-256 của `experiment.json` đã lưu độc lập. Mã băm này giúp phát hiện thay đổi đồng thời ở tệp và manifest. Hệ thống đọc và đối chiếu ba tệp `expert.jsonl`, `expert.cases.jsonl`, `context.jsonl`, hai manifest của expert và context cùng `experiment.json`. Trước khi xuất bản, công cụ kiểm tra lại cả sáu mã băm. Trùng hồ sơ, mất dòng, sai khóa offer–khoản, sai số đếm, lệch chứng cứ hoặc sai SHA-256 đều làm dừng lần tạo.

## Tra cứu và đối chiếu

Mở `index.html` trong trình duyệt cục bộ. Tìm theo mã hồ sơ, chọn mã đầy đủ rồi bấm **Mở**. Có thể dùng **Trước** và **Sau**. Tệp hàng đợi tới 16 MiB được nhúng vào HTML. Với tệp lớn hơn, chọn `queue.jsonl` trong cùng thư mục khi được yêu cầu. Trình duyệt dùng Web Crypto kiểm tra SHA-256 của từng lát dữ liệu trước khi hiển thị. Không có yêu cầu mạng. Giữ tệp HTML cùng chế độ bảo vệ như dữ liệu nguồn.

| Tệp | Nội dung |
|---|---|
| `queue.jsonl` | Mỗi dòng là một application. `events` hiển thị thời điểm UTC và định danh gốc. `offers` lưu thành phần pháp lý. `observations` giữ phép kiểm v2. `assistance` chứa tín hiệu và phương án tra cứu v3. `tasks` giữ yêu cầu đã gộp và các đích xác minh riêng |
| `mapping_review.jsonl` | Một dòng cho mỗi bối cảnh thẩm định ánh xạ, có số hồ sơ và lượt nhắc. Truy ngược tới từng đích qua `mapping_key` ở `tasks` |
| `summary.json` | Số lượng hồ sơ, sự kiện, offer, thành phần, tín hiệu, lượt yêu cầu và nhóm tra cứu |
| `manifest.json` | Phiên bản giao thức, SHA-256 của sáu tệp đầu vào và bốn tệp đầu ra |

Trong hàng đợi, `expert_line` và `targets[].line` đếm từ 1 theo `expert.jsonl`. `task_index` đếm từ 0 theo danh sách `review_tasks` của dòng gốc. `event_row` đếm từ 0 sau khi sắp theo thời gian UTC, sau đó theo khóa nút để hiển thị ổn định. Không suy diễn thứ tự phát sinh nếu thời gian bằng nhau hoặc bị thiếu. `event_node` tra ngược vào KG của đúng application. `events[].offer_id` bằng `raw_offer_id` kể cả khi trống. Mã offer từ liên kết đã duyệt không được chép vào trường gốc.

## Đọc sáu thành phần

| Khoản trong danh mục v2 | Quan sát được dùng để định hướng tra cứu | Căn cứ chuyển duyệt |
|---|---|---|
| 5(1) | Gửi sau tạo, gửi trước chấp nhận | Nội dung, phiên bản, cách giao bản tiêu chuẩn và mốc ràng buộc |
| 6(1) | Dấu vết gửi của đúng offer | Chế độ sản phẩm, tài liệu tương ứng và mốc ràng buộc |
| 8(1) | Bản ghi tạo, dấu vết điểm, liên kết và thứ tự ở mốc chấp nhận | Phạm vi đánh giá, quyết định có thời điểm và mốc giao kết |
| 8(2) | Loại đơn, kể cả yêu cầu tăng hạn mức | Mức trước và sau, hiệu lực và chứng từ đánh giá lại |
| 11(1) | Không có phép đo trực tiếp trong các quan sát v2 mặc định | Từng mốc đổi lãi suất và thông báo tương ứng |
| 14(1) | Giới hạn quan sát của hồ sơ | Tài liệu xác định mốc bắt đầu, thời hạn và phạm vi kênh thông báo rút |

Các quan sát chỉ điều hướng tra cứu. `ZERO` mô tả giá trị ghi trên dòng tạo. `NOT_ACTIVATED` mô tả việc thiếu mốc kích hoạt. Không dùng hai tín hiệu này để suy ra vi phạm hoặc miễn trừ. Khi cần bổ sung, mỗi danh sách con trong `requests` là một phương án tra cứu theo giao thức. Mỗi phương án đòi hỏi đủ những mục trong danh sách. Phải kiểm tra lại sau khi nhận tài liệu, kể cả trường hợp chỉ còn một ứng viên quan sát được.

## Phạm vi gộp và kiểm tra dev

Chỉ gộp những yêu cầu tra cứu giống nhau trong một application. Giữ nguyên tất cả đích gồm offer, khoản và vị trí gốc. Cùng tập sự kiện chưa gán có thể được tra một lần nhưng từng liên kết vẫn phải được xét riêng. Thẩm định ánh xạ được lập chỉ mục theo vai trò, định nghĩa ánh xạ, loại đơn và dấu nguồn của cấu hình, dữ liệu, từ điển. Nếu chưa rõ sản phẩm, phiên bản hoặc thời kỳ hiệu lực, tiếp tục xác minh trước khi áp dụng cho từng hồ sơ. Các nhóm này không tự động phê duyệt bất kỳ đích nào.

Trên dev đã kiểm tra 125 hồ sơ, 168 offer, 4.800 sự kiện. Cả 1.008 thành phần vẫn ở trạng thái `REVIEW`. Tín hiệu điểm gồm 50 dương, 14 chỉ ghi điểm 0 và 61 không có mốc. 4.460 lượt yêu cầu được trình bày thành 3.461 nhóm tra cứu nội bộ từng hồ sơ. Trong đó, 2.184 lượt thẩm định nghĩa hoạt động tương ứng 1.375 nhóm trong từng hồ sơ và 22 bối cảnh tra cứu liên hồ sơ cho 11 vai trò. Có 127 lần nhắc đến 82 cặp hồ sơ–sự kiện cần xác minh liên kết. Số lượt nhắc giảm trên giao diện chưa chứng minh thời gian duyệt hoặc tỷ lệ lỗi giảm.

Để đánh giá người dùng, tạo gói riêng qua `human-prepare`. Không gửi giao diện hàng đợi này cho người lập tham chiếu độc lập vì nó hiển thị tín hiệu hệ thống và kết quả kiểm tra.
