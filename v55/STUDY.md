# BPIC55 · Đọc độc lập năm quy tắc kỹ thuật

**Tạo phiếu chưa tạo ra nhãn hay kết quả thử nghiệm.** Mỗi kết luận tham chiếu phải do hai người đọc độc lập thống nhất hoặc do người thứ ba phân xử. Mục tiêu là đo mức đồng thuận, thời gian đọc và số trường hợp còn cần xác minh trên mẫu dev. Phiếu không dùng để quyết định cho vay hay kết luận pháp lý.

## Chuẩn bị và quyền riêng tư

Điều phối viên xác nhận quyền dùng dữ liệu và yêu cầu phê duyệt của đơn vị trước khi tuyển người. Nêu rõ mục đích, người liên hệ, thời hạn lưu, cách rút dữ liệu và xin đồng thuận tự nguyện. Dùng sáu người riêng biệt chưa xem mẫu, dự đoán hay kết quả cũ. P004 và P005 đọc độc lập. P006 chỉ đọc câu có bất đồng. Bốc thăm P001–P003 cho ba người thử giao diện. Dùng cùng hướng dẫn và thiết bị tương đương. Không trao đổi câu trả lời, xem mã nguồn hoặc tra cứu bên ngoài.

Chỉ gửi riêng từng tệp HTML đúng mã. Trang ngoại tuyến dùng số dòng cục bộ, thời gian tương đối và thuộc tính cần thiết cho câu hỏi. Chuỗi sự kiện và giá trị còn lại vẫn có thể nhận diện gián tiếp. Giới hạn quyền truy cập dữ liệu kể cả bản đồng bộ, lưu danh sách liên hệ riêng. Cho phép dừng bất cứ lúc nào. Khi có yêu cầu rút, ngừng sử dụng và xử lý dữ liệu theo thỏa thuận. Nếu thiếu phản hồi bắt buộc, báo chưa hoàn tất. Không tự điền, thay người sau khi xem kết quả hoặc bỏ nhánh.

## Quy trình

Chạy `./Run-V55.ps1 -Mode Study` sau khi kiểm tra bản dev. Các bước sau thay giá trị `-Mode`. Đường dẫn dưới đây tính từ thư mục BPIC55. Mỗi bước xuất thư mục mới và từ chối ghi đè.

1. **Study** tạo `P004.html` và `P005.html`. Hai người đọc không bị giới hạn thời gian, không thấy tô dòng hoặc dự đoán. Lưu nguyên tệp tải xuống `BPIC55-P004.json` và `BPIC55-P005.json` vào `references/`.
2. **Adjudicate** so sánh nhãn, nguồn chính và tập dòng. Nếu khác bất kỳ thành phần nào, gửi riêng `adjudication/P006.html`. Trọng tài đọc lại độc lập, không thấy hai lựa chọn trước. Đặt `BPIC55-P006.json` vào `references/`. Nếu không có bất đồng thì không có phiếu P006.
3. **Seal** khóa kết luận của hai người đọc hoặc của trọng tài trong `sealed/gold.json`. Lưu `gold_sha256` độc lập trước khi phát ba phiếu trong `sealed/forms/`. Đưa từng người đúng tệp P001, P002 hoặc P003. Lưu nguyên ba tệp JSON vào `participants/`.
4. **Score** thêm `-GoldSha256` kèm giá trị đã lưu. Sau khi xác minh tham chiếu và đủ phản hồi, bộ chấm mới đọc nội dung `decisions.jsonl` để đối chiếu. Đọc `report/scores.json`. Không chia sẻ thư mục kết quả với người tham gia.

## Mẫu và cách đọc

Mẫu gồm 15 hồ sơ khác nhau trên dev, ba hồ sơ mỗi quy tắc. Ba lượt đi qua R12, R15, R17, R20, R21. Mỗi lần chọn hồ sơ chưa dùng có tên sự kiện kích hoạt, theo thứ tự băm cố định. Không lọc theo nhãn, hàng chờ hoặc dự đoán. Có thể trùng hồ sơ với nghiên cứu trước. Mẫu không đại diện cho tần suất tự nhiên hay các trường hợp thiếu hoàn toàn sự kiện kích hoạt.

Mỗi người chọn một nhãn, nguồn chính cần đối chiếu và tập dòng tối thiểu hỗ trợ lựa chọn. Trích dòng kích hoạt khi thiếu chứng cứ. Nếu chỉ có nhật ký, không suy ra vi phạm từ sự vắng mặt. Với quan hệ theo thời gian, dùng sự kiện hoàn tất, thứ tự tăng nghiêm ngặt và liên kết truy được về đúng lần tạo. Nếu nhiều lần kích hoạt cho kết quả khác nhau, ưu tiên mâu thuẫn rõ ràng, rồi phản ví dụ đáng tin, rồi thiếu chứng cứ. Chỉ kết luận đạt khi đủ bằng chứng. Nhãn không kích hoạt dành cho trường hợp thiếu sự kiện kích hoạt.

| Quy tắc | Tiêu chí |
|---|---|
| R12 | Trước mỗi A_Validating phải có một lần khởi tạo hồ sơ duy nhất, sau đó tạo offer rồi hoàn tất W_Call after offers. Nếu có bất kỳ lần gửi nào trong hồ sơ, kể cả sau A_Validating, cần một lần gửi hợp lệ của offer đã tạo trước cuộc gọi. Chấp nhận cả hai kênh. Thiếu mốc thì chưa đủ dữ kiện. |
| R15 | Trong 14 ngày trước mỗi A_Cancelled phải có O_Sent (mail and online) của hồ sơ, liên kết hợp lệ tới offer đã tạo trước lần gửi. Chỉ trực tuyến không đủ. |
| R17 | Truy A_Pending về lần chấp nhận duy nhất trước đó và đúng offer. Nhiều offer lúc chấp nhận cần xác nhận liên kết độc lập. CreditScore khi tạo phải dương, số âm là mâu thuẫn, điểm 0 chưa rõ ý nghĩa. |
| R20 | Đối chiếu RequestedAmount trên toàn hồ sơ và tại A_Create Application. Giá trị ghi nhận khác nhau là mâu thuẫn. Thiếu hoặc không dương là chưa đủ dữ kiện. |
| R21 | Kiểm tra MonthlyCost tại mọi lần tạo offer. Nếu cả MonthlyCost và OfferedAmount cùng không dương ở một lần tạo, cần đối soát mâu thuẫn. MonthlyCost đáng tin ≤ 0 là vi phạm kỹ thuật. Thiếu dữ liệu và chưa có phản ví dụ thì chưa đủ dữ kiện. |

## Đọc báo cáo

- `agreement` mô tả hai người đọc trước phân xử. Báo số khớp từng thành phần, số khớp cả ba, số bất đồng, tỷ lệ khớp nhãn và Cohen’s kappa không trọng số. Kappa để trống khi không xác định. Một tập dòng khác vẫn có thể hợp lý.
- `effort` tính tổng phút công của hai người đọc và trọng tài, kể cả thời gian phân xử, rồi chia cho 15 để tính phút mỗi tham chiếu. UNKNOWN và CONFLICT vẫn là nhãn tham chiếu hợp lệ, cần thêm chứng cứ. Các số này không đo tiền công, thời gian chờ tài liệu hay chi phí xử lý thực tế.
- `arms` mô tả ba giao diện. Nhánh log có nhật ký gốc, trigger đánh dấu dòng kích hoạt, candidates thêm dòng có hoạt động hoặc thuộc tính liên quan, không đánh dấu theo dự đoán. Mỗi người làm mỗi hồ sơ một lần, mỗi quy tắc một lần mỗi nhánh. Mỗi hồ sơ xuất hiện đúng một lần mỗi nhánh, do ba người khác nhau trả lời. Mỗi câu tối đa 120 giây. Hết giờ tính đủ thời gian, không khớp và cần chuyển tiếp. `minutes_per_exact` chia toàn bộ phút đã dùng cho số câu khớp cả ba thành phần. Không có câu khớp thì để trống.
- `machine` đối chiếu nhãn hệ thống với tham chiếu, theo hàng là tham chiếu và cột là dự đoán. UNKNOWN và CONFLICT của hệ thống được tính là yêu cầu chuyển người. Báo riêng trường hợp hệ thống tự quyết khi người đọc còn thiếu dữ kiện hoặc thấy mâu thuẫn. Chưa xác minh hồ sơ bên ngoài nên không coi đồng thuận là sự thật thực địa.
- Đồng hồ chạy từ khi hiện câu đến lúc ghi, gồm cả thời gian ẩn thẻ, không tính nghỉ giữa câu. Dấu ẩn thẻ chỉ là chỉ báo. Phiếu ngoại tuyến không chống xem trước, tải lại hoặc chỉnh sửa hợp lệ, mã băm không xác thực người trả lời. Ba người thử, hiệu ứng học, độ dài nhật ký, tên quy tắc gợi nguồn và cách tô dòng đều có thể làm lệch so sánh. Không suy rộng sang hiệu quả hàng chờ hoặc suy ra quan hệ nhân quả.
