# Bổ sung bằng chứng và chạy lại luật trên dev

Chỉ dùng khi có chứng từ độc lập cho một mục trong `results/loan/workflow_v54/dev/queue.jsonl`. Chế độ này dùng bản dev đã khóa. Mỗi lần chạy tạo bản kiểm tra riêng và giữ nguyên nhật ký, hàng đợi, điểm thực nghiệm và các lần kiểm tra trước.

## 1. Xác định yêu cầu

Chọn dòng có `state = UNKNOWN`, `trace_flag = true` và điểm kích hoạt cần xác minh trong `tasks`. Chép nguyên `case_key`, `view_key`, `rule`, `proof_digest` từ dòng đó và `source`, `anchor`, `event` từ **cùng một** phần tử của `tasks`. `anchor` là số dòng hiển thị bắt đầu từ 1. `event` là mã băm của dòng kích hoạt. Trường `EventID` của chứng từ dùng mã nghiệp vụ do bên quản lý nguồn đối chiếu với dữ liệu dev.

## 2. Nhận sổ chứng từ từ bên quản lý nguồn

Giữ tệp JSON và tài liệu gốc trong vùng lưu trữ riêng. Bên quản lý nguồn xác nhận quan hệ giữa mã hồ sơ, chứng từ và sự kiện, sau đó gửi mã SHA-256 của **toàn bộ tệp JSON theo byte** qua kênh tin cậy riêng. Ghi nhận mã này trước khi nhận phản hồi. Mã băm kiểm tra tính toàn vẹn. Việc xác thực người cấp, tính độc lập, nội dung tài liệu và thời điểm chốt mã thuộc quy trình bên ngoài. Không dùng mã tự tạo từ tệp do người phản hồi cung cấp.

Sổ gồm đúng ba trường.

| Trường | Giá trị |
| --- | --- |
| `source_sha256` | Mã SHA-256 của bản dev, `f867c2b7575bb57ad6a88b4e11cb02df171429f6fa244c35928bb420c03a1a35` |
| `issuer` | Mã đơn vị cấp |
| `facts` | Mảng có ít nhất một mục. Mỗi mục gồm bảy trường định vị ở bước 1, `document` là mã tham chiếu chứng từ duy nhất và `witness` là đối tượng theo bảng dưới |

| Luật và nguồn | Trường bắt buộc trong `witness` |
| --- | --- |
| R12, `call_log` | `case:concept:name`, `EventID` mới, `concept:name` bằng `W_Call after offers`, `lifecycle:transition` bằng `complete`, `time:timestamp` trước lần `A_Validating` cần kiểm tra |
| R05, R07, R09, R15, R16, `dispatch` | Cùng năm tên trường trên với `concept:name` bằng `O_Sent (mail and online)` và có thêm `OfferID` trỏ đến đề nghị trong chính hồ sơ đó |
| R20, `application` | `case:concept:name`, `EventID` đúng sự kiện `A_Create Application` đã ghi, `case:RequestedAmount` dạng số hữu hạn |

Dùng thời gian ISO 8601 có giây và múi giờ, dạng `YYYY-MM-DDThh:mm:ssZ` hoặc kèm độ lệch `±hh:mm`. R05 và R09 cần lần gửi sau điểm kích hoạt. R07, R15 và R16 cần lần gửi trước điểm kích hoạt. R15 xét toàn hồ sơ trong 14 ngày. R16 xét cùng đề nghị trong 30 ngày. R12 chỉ kiểm tra dấu vết cuộc gọi hoàn tất. Nội dung tư vấn cần được xem xét riêng.

Một sổ chỉ có một chứng từ cho mỗi bộ hồ sơ, luật và điểm kích hoạt. Mã sự kiện bổ sung phải mới trong tập dev và trong sổ. Các chứng từ cạnh tranh cho cùng điểm kích hoạt cần được đối soát tại nguồn trước. Mọi trường ngoài lược đồ, khóa lặp, sai phiên bản hoặc sai liên kết đều khiến cả lô bị từ chối.

## 3. Gửi phản hồi và chạy kiểm tra

Người rà soát lập tệp JSON thứ hai gồm đúng `reviewer` (mã người rà soát khác `issuer`), `register_sha256` (mã sổ đã chốt, chữ thường) và `documents` (mảng liệt kê mỗi mã `document` đúng một lần, đủ cả sổ). Không thêm nhãn kết quả. Cả hai tệp phải là tệp `.json` thông thường. Đặt `$pin` bằng mã sổ nhận qua kênh độc lập.

```powershell
.\Run-V54.ps1 -Mode Feedback -Register .\private\register.json -RegisterSha256 $pin -Reply .\private\reply.json -Output review01
```

## 4. Đọc kết quả

Mở `results/loan/workflow_v54/feedback/review01/`. Đổi tên đầu ra khi chạy lại. `summary.json` ghi mã băm đầu vào, mã băm nhật ký kiểm tra và số cặp đã nộp, xác minh được, còn chờ. Giữ bản sao mã băm ở nơi độc lập để đối chiếu sau này. `audit.jsonl` ghi từng cặp, điểm kích hoạt, tham chiếu đã băm, chứng minh và trạng thái trước và sau.

`verified_pairs` đếm các cặp đạt `SATISFIED` khi chạy lại với giả định nguồn đã được người có thẩm quyền xác thực. `document_id_sha256` băm mã tham chiếu. `supplemental_event_uid` định vị sự kiện bổ sung. `cited_for_bound_anchor` cho biết chứng minh có trích sự kiện ấy cho đúng điểm kích hoạt hay không. Chẳng hạn, khi có hai cuộc gọi, luật có thể trích cùng một cuộc gọi sớm cho cả hai lần xác minh.

Mỗi cặp được chạy lại riêng bằng bộ luật ký hiệu trên bản sao hồ sơ. Một lần gửi có thể liên quan đến nhiều luật, nhưng chỉ cặp được nộp mới có kết quả. Nếu vẫn thiếu bằng chứng ở điểm kích hoạt khác, cặp có thể tiếp tục ở trạng thái `UNKNOWN`. Khi đã có lần gửi cùng đề nghị, kết quả `dispatch_needs_reconciliation` yêu cầu đối soát kênh hoặc thời gian tại nguồn. R20 chỉ so sánh số tiền và ghi `amount_matches` hoặc `amount_disagrees`, luôn giữ nguyên dữ kiện đã ghi và trạng thái chờ. Thiếu chứng từ không chứng minh vi phạm. `SATISFIED` chỉ áp dụng trong phạm vi chứng minh của luật trên dấu vết được kiểm tra. `legal_verdict` luôn là `null`.
