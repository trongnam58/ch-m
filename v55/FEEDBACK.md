# Đối chiếu chứng từ trên dữ liệu dev

Chế độ Feedback kiểm tra tài liệu độc lập cho các yêu cầu đang mở trong `results/loan/workflow_v55/dev/queue.jsonl`. Chương trình giữ nguyên hàng đợi, nhật ký nguồn và điểm thực nghiệm. Mỗi cặp hồ sơ và luật có một lần chạy lại riêng. Ma trận thử thách mô phỏng chỉ kiểm tra hành vi của chương trình.

## Chọn yêu cầu

Trong dòng có `state = UNKNOWN`, chọn một mục của `tasks`. Giữ nguyên bốn trường `case_key`, `view_key`, `proof_digest`, `rule` trên dòng và ba trường `source`, `anchor`, `event` của mục. `anchor` là số thứ tự dòng hiển thị từ 1. `event` là mã băm của điểm kích hoạt. `EventID` trong chứng từ là mã sự kiện nghiệp vụ. Bên quản lý nguồn phải kiểm tra ánh xạ giữa các mã này.

## Lập sổ và chốt mã băm

Bên quản lý nguồn lập tệp JSON có đúng ba trường. Trường `issuer` lưu mã người hoặc đơn vị cấp. Trường `source_sha256` của dev là `f867c2b7575bb57ad6a88b4e11cb02df171429f6fa244c35928bb420c03a1a35`. Trường `facts` chứa danh sách chứng từ.

Mỗi chứng từ có mã tham chiếu `document`, loại nguồn `source`, bản ghi `witness` và danh sách `addresses`. Mỗi địa chỉ gồm sáu trường định vị còn lại. Với một địa chỉ, có thể đặt sáu trường ngay trên chứng từ và bỏ `addresses`. Ví dụ dưới đây chỉ mô tả cấu trúc một phần tử của `facts`. Các giá trị trong ngoặc nhọn phải lấy từ nguồn thật và hàng đợi đang xét.

```json
{
  "document": "<mã tham chiếu>",
  "source": "link_register",
  "witness": {
    "case:concept:name": "<hồ sơ>",
    "EventID": "<mã O_Accepted>",
    "OfferID": "<mã O_Create Offer>"
  },
  "addresses": [
    {
      "case_key": "<mã hồ sơ băm>",
      "view_key": "<mã phiên bản>",
      "proof_digest": "<mã chứng minh>",
      "rule": "R14",
      "anchor": 12,
      "event": "<mã băm dòng chấp nhận>"
    }
  ]
}
```

Thay số 12 bằng dòng thực tế. Để cùng chứng từ hỗ trợ R17 hoặc R19, thêm địa chỉ lấy từ chính mục `link_register` của từng luật đó. Cho phép lặp mã chứng từ hoặc sự kiện khi nguồn, nội dung và hồ sơ trùng khớp. Không lặp cùng một yêu cầu. Một sự kiện được thêm tối đa một lần trong mỗi bản sao hồ sơ.

## Nội dung bản ghi theo nguồn

Mọi `witness` đều có `case:concept:name` đúng hồ sơ. Bảng liệt kê các trường còn lại. Chỉ dùng giá trị nghiệp vụ và đúng các trường đã nêu.

| Nguồn | Luật | Trường và điều kiện |
| --- | --- | --- |
| `coverage` | R02, R03, R04, R06, R10, R11, R22 | `scope` bằng `complete_case`, `complete` là boolean `true`, `rule` và `view_key` phải khớp địa chỉ. Bên cấp xác nhận tính đầy đủ của toàn bộ dấu vết hồ sơ cho riêng luật đã nêu. |
| `link_register` | R03, R06, R14, R17, R19 | `EventID` của lần `O_Accepted` và `OfferID` đã ghi trên sự kiện đó. Liên kết phải dẫn đến một sự kiện tạo đề nghị hợp lệ trong hồ sơ. |
| `call_log` | R12 | `EventID` mới, `concept:name` bằng `W_Call after offers`, `lifecycle:transition` bằng `complete`, `time:timestamp` có múi giờ. |
| `dispatch` | R05, R07, R09, R15, R16 | Bốn trường như nhật ký cuộc gọi, với `concept:name` bằng `O_Sent (mail and online)`, thêm `OfferID` của đề nghị. |
| `application` | R20 | `EventID` của `A_Create Application` đã ghi và số hữu hạn `case:RequestedAmount`. |
| `credit_register` | R17 | `EventID` của `O_Create Offer` đã ghi và số hữu hạn `CreditScore`. |

Các mốc thời gian có dạng `YYYY-MM-DDThh:mm:ssZ` hoặc dùng độ lệch `±hh:mm`. R12 cần một lần tạo hồ sơ, tiếp đến là tạo đề nghị hợp lệ rồi mới đến cuộc gọi. Nếu có dấu vết gửi, cần xác minh được ít nhất một lần gửi trước `A_Validating`. Cuộc gọi phải sau mốc gửi hợp lệ sớm nhất và trước lần xác minh đang xét. Bản ghi cuộc gọi chỉ chứng minh dấu vết hoàn tất. Nội dung tư vấn cần đánh giá riêng.

R05 và R09 cần lần gửi sau điểm kích hoạt. R07, R15 và R16 cần lần gửi trước điểm kích hoạt. R15 xét toàn hồ sơ trong 14 ngày, R16 xét cùng đề nghị trong 30 ngày. Một lần gửi cạnh tranh với lần đã ghi được giữ lại để đối soát. Số tiền và điểm tín dụng chỉ dùng để so sánh. Chương trình không ghi đè giá trị cũ.

Với R03 hoặc R06, nếu hàng đợi yêu cầu cả `coverage` và `link_register`, nộp cả hai chứng từ cho luật đó để có đủ căn cứ. Chứng nhận đầy đủ vẫn phải qua kiểm tra của luật. Một lô vừa chứng nhận toàn bộ dấu vết vừa thêm sự kiện mới cho cùng hồ sơ bị từ chối vì phiên bản được chứng nhận sẽ thay đổi. Mọi thay đổi nguồn cần được đối soát trước khi cấp lại chứng nhận.

## Phản hồi và chạy

Nhận SHA-256 của **toàn bộ tệp sổ theo byte** qua kênh độc lập đáng tin cậy trước khi nhận phản hồi. Lưu giá trị này vào `$pin`. Người rà soát lập tệp JSON thứ hai với `reviewer` khác `issuer`, `register_sha256` bằng mã đã chốt viết thường và `documents` là danh sách đầy đủ mã tham chiếu, mỗi mã đúng một lần. Chương trình từ chối nhãn kết luận tự khai, khóa trùng và lô thiếu chứng từ. Giữ tệp gốc và thông tin định danh trong vùng lưu trữ riêng.

```powershell
.\Run-V55.ps1 -Mode Feedback -Register .\private\register.json -RegisterSha256 $pin -Reply .\private\reply.json -Output review01
```

## Đọc kết quả

Mở `results/loan/workflow_v55/feedback/review01/`. Chọn tên đầu ra mới nếu chạy lại.

- `summary.json` tách số chứng từ, số địa chỉ và số cặp. `verified_pairs` là tổng số cặp có kết quả kỹ thuật `SATISFIED` hoặc `VIOLATION` sau khi chạy lại. `remaining_submitted_pairs` chỉ tính các cặp đã nộp còn chưa xác định.
- `audit.jsonl` lưu kết quả trước và sau của từng cặp, tham chiếu chứng từ đã băm, phạm vi chứng nhận, số liên kết đối chiếu và đường chứng minh. `cited_for_bound_anchor` cho biết chứng minh có trích sự kiện cho đúng điểm kích hoạt. Có thể nộp nhiều bản ghi nhưng luật chỉ dùng một bản ghi thỏa điều kiện.

Mã băm kiểm tra tính toàn vẹn. Việc xác thực nguồn, người cấp và thời điểm chốt mã thuộc quy trình độc lập bên ngoài. Kết quả giả định các bước đó đã được thực hiện. Không suy rộng sang luật hoặc hồ sơ khác. `legal_verdict` luôn là `null`.
