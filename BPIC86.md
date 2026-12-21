# BPIC 2017 · v8.6 · Điều phối bằng chứng và hỗ trợ kiểm duyệt

Bản này chỉ làm việc trên 125 hồ sơ dev và dữ liệu giả lập. V8.5 là mốc so sánh. V8.6 chạy offline, không đọc khóa mô hình, không tính phí API và không có lệnh mở D4. Giữ kế hoạch D4 cũ riêng cho chủ dự án. Không dùng kết quả thăm dò ở đây làm kết quả xác nhận trên tập chưa từng thấy.

## Chạy từ thư mục gốc

Cần PowerShell 7, môi trường Python hiện có của dự án, SciPy có MILP và các đầu vào dev đã xác minh của v8.5. Dùng tham số `-Python` nếu môi trường nằm ngoài vị trí mặc định. Lệnh Python tương ứng là `python -m v86 check`, `python -m v86 dev` và `python -m v86 verify`.

```powershell
.\Run-Study86.ps1 -Mode Check
.\Run-Study86.ps1 -Mode Test
.\Run-Study86.ps1 -Mode Dev
.\Run-Study86.ps1 -Mode Verify
```

- Check xác nhận đầu vào, phiên bản v8.5 và kiểm tra báo cáo hiện tại nếu có.
- Test chạy kiểm thử v8.5, v8.6 và mô phỏng nghiên cứu. Không yêu cầu khóa API.
- Dev tính lại cả 3.750 lượt hồ sơ qua các phép che và so khớp kết quả nếu đã tồn tại. Báo cáo, số liệu, bảng học theo năm phần và biên nhận ở `results/loan/workflow_v86/dev-*/`. Đây là thư mục nội bộ. Không gửi bảng học, biên nhận hay bản ghi vận hành cho người nhận giải thích.
- Verify đối chiếu thành phần tệp, dấu nội dung và báo cáo. Muốn chạy lại phép đo, dùng Dev. Dấu nội dung dùng để phát hiện sai lệch và hỗ trợ tái lập. Nó không xác thực danh tính người phát hành.

## Một luồng xử lý

1. [workflow.inspect](v86/workflow.py) dựng lại đồ thị, chạy bộ kiểm v5.5 và đối soát v8.3. Trên log gốc, bộ chạy kiểm tra quyết định, cờ và yêu cầu có khớp v8.5. Mỗi đề nghị tra trong danh mục cố định phải khớp một yêu cầu symbolic. Giữ yêu cầu đối soát tài chính nếu chưa có xác nhận độc lập theo v8.3.
2. [acquisition.recommend](v86/acquisition.py) đề xuất một trong bốn kho sự kiện giả định. Chỉ xét nguồn có quyền, đủ ngân sách và chưa thử, tối đa hóa lợi ích kỳ vọng chia cho giá tra. Tên nguồn gồm `application` cho A, `origin` cho hai hoạt động tạo offer, `follow` cho các O còn lại và `work` cho W. Đề nghị này tách riêng khỏi việc hỏi chứng từ từ sổ tài chính.
3. [workflow.assist](v86/workflow.py) là cổng Python cho bộ kết nối nội bộ. Bộ kết nối cung cấp `fetch(case, revision, source)` và `trusted(delivery)` để xác thực độc lập tài liệu, nguồn, nội dung, hiệu lực và quyền. Dữ liệu lấy về được hợp nhất theo EventID và chạy lại symbolic. Lượt trống, lỗi kết nối, sai phiên bản, sai nguồn và xung đột vẫn được tính phí. Lưu `spent` và `attempted` qua các lượt của cùng đợt. Mỗi lần cần cấp lại quyền trên hồ sơ mới và chuyển các cờ biến mất hoặc kết luận đổi dẫn chứng sang đối soát.
4. [evidence.recheck](v86/evidence.py) kiểm từng chứng thực theo hồ sơ, phiên bản, mục đích, danh sách quy tắc, tài liệu, sổ và thời hạn. Chỉ tái sử dụng liên kết giữa các quy tắc được liệt kê rõ. Phạm vi và liên kết được xét đồng thời trong từng quy tắc. Một chứng thực độc lập `complete_call_absence` chỉ áp dụng cho R12, đúng sự kiện xác thực và cửa sổ thời gian tính bằng nanô giây. Nhà cung cấp phải xác nhận đủ lịch sử cuộc gọi, vắng cuộc gọi hợp lệ trong cửa sổ và đã loại trừ ngoại lệ. Truy vấn trống không đáp ứng điều kiện này. Đây là phản ví dụ kỹ thuật. Dữ liệu thật của nghiên cứu chưa cung cấp sổ này.
5. [planning.plan](v86/planning.py) dùng hai mục tiêu riêng. `flags` giữ tối thiểu 95% trần cặp cờ có thể xếp, cân bằng tỷ lệ phục vụ giữa các quy tắc và nhóm cần nhiều lượt, rồi ưu tiên số cặp và số hồ sơ đủ mọi cờ, giảm số lần mở. `cases` chọn nhiều hồ sơ đủ toàn bộ công việc nhất. Có thể đặt giá theo nguồn và phí mở hồ sơ. Yêu cầu trùng định danh trong cùng hồ sơ chỉ trả tiền một lần. Ngân sách trong báo cáo là các phương án độc lập. Xếp đủ lịch chưa chứng minh đã lấy được tài liệu.

## Quyền người nhận

Chỉ người vận hành tin cậy mới được cung cấp tệp cấp quyền. Không nhận quyền tự khai từ người xem, LLM hay biểu mẫu công khai. Cổng hiện tại là công cụ cục bộ, chưa cung cấp dịch vụ xác thực tổ chức hoặc sổ chứng thực bên ngoài.

- Một hồ sơ dùng cùng đối tượng `audience` của [v8.4](v84/io.py) trong một tệp JSON. Các trường bổ sung ở cùng cấp gồm `derived` (mặc định false) và `sources` (mặc định danh sách rỗng). Nếu không có quyền suy ra, trả danh sách quy tắc và tham chiếu pháp lý công khai theo quyền, không tiết lộ việc có tồn tại cảnh báo, vị trí, nguồn hoặc thứ tự ưu tiên.
- Để xem hàng chờ chi tiết, cần cấp rõ `derived` cho nội dung và hình thức của thẻ, đủ quyền sự kiện, đủ 22 quy tắc và đủ các trường `activity`, `lifecycle`, `predicate`. Kiểm tra vai trò auditor, mục đích audit, hồ sơ, trạng thái phân công, xung đột người thực hiện và hạn dùng. Thẻ đã cấp quyền được sắp theo thông tin công khai cho người nhận. Tệp đơn chỉ gợi ý kho tiếp theo trong `sources`, không thực hiện truy vấn kho. Ngân sách CLI áp dụng cho các lượt lên lịch.
- Để lập lịch nhiều hồ sơ, dùng một đối tượng có `assignments` là danh sách các tệp cấp quyền dạng đối tượng JSON, `opening` là giá mở hồ sơ nguyên không âm và `prices` là bảng giá nguyên dương theo nguồn yêu cầu. Giá mặc định là 0 khi mở và 1 khi tra. Tất cả phải là cùng một người có quyền chi tiết, mỗi hồ sơ chỉ xuất hiện một lần. Trường `assignment` đánh số từ 1 theo đầu vào. Một phần tử không đủ quyền làm cả đợt bị từ chối.
- API `assist` chỉ trả trường `public` cho người nhận. Phần còn lại chứa hồ sơ và thông tin đối soát nội bộ. Phải giữ lịch sử các thay đổi cần đối soát trong ứng dụng vận hành. Dùng dịch vụ v8.4 cho các truy vấn có chính sách lịch sử hoặc nhiều thế giới. V8.6 giới hạn phần thẻ ở chính sách `permitted`.

```powershell
.\Run-Study86.ps1 -Mode Review -Grant .\operator-grant.json -Budget 105 -Goal flags
```

Tệp trong lệnh là ví dụ về đường dẫn do người quản lý cấp quyền cung cấp. Không có tệp mặc định cấp toàn quyền.

## Cách đọc kết quả

Các mức che là 5%, 10%, 20%, 30%, 50%. Mỗi kiểu che dùng ba hạt giống, năm phần tách theo hồ sơ gốc. Tối đa 5 truy vấn trên 25 hồ sơ trong một phần, mỗi hồ sơ tối đa một nguồn. Bảng học chỉ dùng phép che từng sự kiện của bốn phần còn lại, có làm trơn với trọng số 10. Các nhánh đều dựa trên cùng 125 hồ sơ nên mẫu lặp phụ thuộc nhau.

- Nhánh v86 tối ưu tổng có trọng số bằng nhau của số kết luận phục hồi đúng trừ hồi quy, số sai lệch cờ giảm ròng và số sai lệch thành phần hàng chờ symbolic giảm ròng. Ba đại lượng có thể trùng nhau. Đây là hàm chọn nguồn thử nghiệm. Báo cáo tách từng đại lượng để tránh diễn giải tổng điểm như số việc tiết kiệm.
- Một kết luận phục hồi phải lấy lại đúng nhãn nhị phân và đúng danh sách sự kiện dẫn chứng. Cờ mất thêm phải được đối soát. Sai lệch hàng chờ so với log gốc tính cả mục thừa và mục bị bỏ sót. Hàng chờ trong phép che khác với tập yêu cầu tài chính đầy đủ khi lập lịch.
- Các đối chứng và định nghĩa có trong [phân tích thăm dò](research/bpic85_review/README.md). Mỗi lần thử giả lập trả lại đúng các hàng gốc của kho đã chọn. Chưa đo tỷ lệ phản hồi, độ tin cậy của sổ bên ngoài hoặc thời gian thật. Phép che đánh giá chính sách chọn nguồn và bộ kiểm, không đại diện cho toàn bộ tích hợp với một cơ quan cung cấp dữ liệu.
- Xem đồng thời số cặp, số hồ sơ, số cờ, tỷ lệ sai và chi phí. Cần xác định ngưỡng bỏ sót, lấy dữ liệu sổ độc lập được phép dùng và làm thực nghiệm người thật trước khi kết luận giảm công việc. Không có suy diễn từ thời gian máy chạy ra thời gian người duyệt.
