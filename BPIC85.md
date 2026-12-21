# BPIC 2017 · v8.5 thử nghiệm trên dev

Mục tiêu của đợt này là đo đóng góp bổ sung của LLM sau khi đã kiểm soát quy ước sự kiện và việc gom yêu cầu. Điểm xuất phát là [v8.4.1](BPIC841.md) tại `ee48154`. Dấu nền là `558c0613cd864418e9e17cba692060d299602286b112f0d6ca41bfd340c6f169`. Giữ nguyên toàn bộ kết quả và giao thức cũ. Không có chế độ chọn D4 trong v8.5.

## Sử dụng

Chạy trong PowerShell 7 ở thư mục gốc với môi trường Python của v8.4.1. Máy phát triển đã có httpx và python-dotenv. Chỉ Prepare khi còn thiếu mẫu mới cần hai thư viện này.

| Lệnh | Tác dụng |
|---|---|
| `.\Run-Study85.ps1 -Mode Check` | Đối chiếu dấu bản nền, dữ liệu dev và số mẫu đã lưu. |
| `.\Run-Study85.ps1 -Mode Test` | Kiểm thử tình huống tổng hợp, không liên lạc API. |
| `.\Run-Study85.ps1 -Mode Controls` | Tái tạo đối chứng B2 nếu thiếu. Lần đầu cần chạy lại lưới 225 kịch bản và có thể mất nhiều phút. |
| `.\Run-Study85.ps1 -Mode Offline` | Đo các phương pháp không cần phản hồi mô hình. |
| `.\Run-Study85.ps1 -Mode Dev` | Đánh giá đầy đủ bằng các phản hồi đã lưu. Nếu đã có báo cáo, so lại số liệu vừa tính. |
| `.\Run-Study85.ps1 -Mode Verify` | Kiểm tra kết quả Dev hiện có và nội dung báo cáo. |
| `.\Run-Study85.ps1 -Mode Review -Grant <tệp-quyền>` | Hiển thị danh sách việc nội bộ của một hồ sơ dev cho kiểm toán viên có đủ quyền. |

Đầu ra nằm trong `results/loan/workflow_v85`. Mỗi lượt Dev lưu `REPORT.md`, `metrics.json` và `manifest.json` ở thư mục theo dấu đầu vào. Không đưa bộ nhớ đệm, văn bản cấp quyền, khóa hoặc kết quả cá nhân lên Git. Verify kiểm tra tính nhất quán cục bộ, không phải chữ ký xác thực từ nhà cung cấp.

Chỉ khi cần lấy lại các mẫu công khai còn thiếu, lệnh sau có thể phát sinh phí theo tài khoản Cerebras. Lần chạy hiện tại đã có đủ 30 mẫu trên máy.

```powershell
.\Run-Study85.ps1 -Mode Prepare -ConfirmApi -MaxCalls 30
```

Prepare đọc CEREBRAS_API_KEY từ môi trường hoặc .env cục bộ. Không ghi khóa vào lệnh, tệp kết quả hoặc thông báo lỗi. Không đổi tài khoản, tự thử lại hoặc đi theo chuyển hướng. Khi có lỗi, giữ các mẫu đã lưu. Khi tiến trình sập giữa chừng, kiểm tra không còn tác vụ đang gửi và đối soát việc sử dụng tại nhà cung cấp trước khi xử lý tệp request.lock. Xem [giao diện Cerebras](https://inference-docs.cerebras.ai/resources/openai) và [đầu ra có cấu trúc](https://inference-docs.cerebras.ai/capabilities/structured-outputs).

## Dữ liệu và suy luận

1. Khóa mã và số liệu v8.4.1 được kiểm tra trước khi chấm. Đầu vào chỉ gồm 125 hồ sơ dev. Người đọc, phiếu nhãn và dữ liệu D4 không tham gia.
2. Bộ truy xuất lấy đồ thị con theo mã quy tắc, sự kiện kích hoạt, quan hệ offer, lifecycle, điều kiện thời gian và tham chiếu pháp lý đã gõ kiểu. Phạm vi pháp lý kế thừa v8.4.1, chỉ lần theo các cạnh đã triển khai.
3. API xử lý trước toàn bộ danh mục 30 mẫu mô phỏng cố định, kể cả mẫu không xuất hiện. Mỗi truy vấn chỉ chứa đặc tả kỹ thuật, nhãn mẫu và cạnh pháp lý công khai. Không gửi nội dung từng hồ sơ, chứng từ, mã định danh, bí danh, số tiền, lịch sử hội thoại hay số lần mẫu xuất hiện. Mô hình `qwen-3.8-27b`, nhiệt độ 0, tối đa 128 token đầu ra. Một kết quả dùng lại cho mọi trường hợp cùng mẫu. Không xem 743 lượt áp dụng là 743 lần suy luận độc lập. Thay đổi bộ mẫu sẽ cần một đợt khác.
4. Bộ kiểm cục bộ chỉ chấp nhận gợi ý nguồn phù hợp với yêu cầu thực của bộ kiểm. Một đề xuất liên kết cần trỏ tới một sự kiện chấp nhận duy nhất và qua kiểm tra cấu trúc. Luôn cần xác nhận độc lập. Gợi ý chưa hợp lệ bị loại, nhiệm vụ gốc vẫn còn. Các kết luận do LLM dự đoán chỉ được chấm ngoại tuyến.
5. Danh sách việc giữ đầy đủ quy tắc, điều kiện và vị trí sự kiện. Gom tra cứu khi cùng hồ sơ, phiên bản, mục tiêu và bằng chứng. Đối với gửi offer, giữ cả mốc kích hoạt và cửa sổ thời gian. R11 và R22 có phạm vi khác nhau. Chúng không được tự động hợp nhất chỉ vì lý do giống nhau.
6. Hàm `v85.review.recheck` chỉ nhận chứng từ phạm vi hoặc liên kết từ một bộ kết nối tin cậy, kiểm tra hồ sơ và phiên bản đồ thị, rồi chạy lại chính sách symbolic. Hàm gọi phải xác thực chứng từ với nguồn độc lập. Dự án chưa kết nối sổ nghiệp vụ thật. Kết quả giả định cấp đủ chứng từ được lưu riêng dưới `counterfactual_only`.

## Quyền và thao tác của người duyệt

Review là công cụ cục bộ cho người vận hành tin cậy. Tệp quyền JSON chỉ có trường `audience` theo [giao diện v8.4.1](v84/io.py). Dùng tệp được cấp bởi quản trị viên tin cậy trong hệ thống nội bộ. CLI không xác thực danh tính hoặc chữ ký của bên cấp. Không lấy tệp do người nhận tự khai hoặc dùng như dịch vụ công khai.

Để nhận danh sách việc tổng hợp, cần chế độ permitted, vai trò auditor, mục đích audit, đủ quyền trên hồ sơ, sự kiện và 22 quy tắc, còn hạn, được phân công và không tham gia xử lý hồ sơ trước đó. Thiếu quyền sẽ không có danh sách này. Với người chỉ có quyền một phần, dùng đường trả lời giới hạn của v8.4.1. Chỉ thị high là gợi ý sắp xếp, không biểu thị vi phạm. Các trường request và anchors chỉ tới thứ tự yêu cầu và mốc sự kiện của hồ sơ nội bộ.

Danh sách việc trong từng hồ sơ ưu tiên mục có nhiều cờ hơn. Khi bằng số cờ, ưu tiên mục có thể phục vụ cặp cần ít lượt tra cứu hơn. Mô hình gợi ý nguồn và mức ưu tiên để người duyệt tham khảo. Phương án fewest_first được thêm sau khi xem dev. Để xem độ nhạy khi các mục bằng điểm, báo thêm 1.000 thứ tự phá hòa tại ngân sách 10%, seed 8501. Đây là phân tích thăm dò. Các lượt tra cứu thực tế có thể tốn thời gian khác nhau.

## Cách đọc kết quả

- B1 và B2 dùng cùng mã phân loại GitHub với AST cho sẵn. Ở B2 chỉ lọc schedule, start, resume, suspend và ate_abort của W_Call after offers cho R12. Giữ nguyên 21 dự đoán khác. B3 là SQL theo đối tượng. B4 giữ riêng kết luận, cờ và sàng lọc. Các giá trị F1 là so với chuẩn kỹ thuật nội bộ.
- B5 dùng dự đoán KG có neural đã lưu từ sổ v5.3. Kết quả xếp hạng liên kết của v8.3 có mẫu số riêng. B6 đo gom việc không LLM. B7 là phép thử dùng trực tiếp dự đoán mẫu cho UNKNOWN. B8 vẫn yêu cầu căn cứ độc lập để thay đổi kết luận. B6–B8 được đo trên log dev sạch, không trộn vào F1 chịu nhiễu.
- Các mức đồng thuận trên cùng 135 kịch bản F1–F9 là phép thử đánh đổi rủi ro và độ phủ. Không tự động tăng quyền ra quyết định. Điểm rủi ro bỏ trống khi không có kết luận chấm được. Mọi phép đo mới đều thăm dò sau khi đã xem dev.
- Với một ngân sách duyệt, làm tròn lên số hồ sơ. B6 xếp theo số cờ. B8 dùng số đề xuất ưu tiên đã qua kiểm tra để phân xử khi bằng số cờ. model_first đảo thứ tự hai tiêu chí để xem độ nhạy. Phá hòa bằng cùng khóa cố định. Recall đếm số phản ví dụ thuộc cặp được đưa đến người duyệt. Việc đến được hồ sơ chưa chứng minh người thật phát hiện đúng.
- Đối chiếu thêm theo cùng số lượt tra cứu sau gom. Cờ và đề xuất được xét theo từng yêu cầu. Một cặp chỉ được tính khi mọi yêu cầu của nó đều được xếp lịch. Các lượt có trọng số bằng nhau. Số hồ sơ có thể thay đổi. Không quy đổi thành thời gian hoặc chi phí tiền tệ.
- Số cặp, số yêu cầu và số lần tra cứu có mẫu số riêng. Chưa có thời gian duyệt thật, hóa đơn hay nhãn pháp lý độc lập. Giữ bản mới ở mức thử nghiệm cho tới khi có bằng chứng lợi ích riêng và đánh giá phù hợp.
