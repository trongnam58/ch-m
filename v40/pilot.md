# Điều phối BPIC40

Bộ phiếu thử trên dev gồm 25 câu. Đây là thử nghiệm nhỏ để phát hiện vấn đề trong cách hỗ trợ người đọc. Trước khi phát phiếu, giải thích mục đích, cách dùng kết quả và quyền dừng. Chỉ thu dữ liệu khi người tham gia đồng ý. Thư mục dự án nằm trong OneDrive, hãy kiểm tra quyền chia sẻ và đồng bộ trước khi thu câu trả lời.

1. Giữ riêng thư mục này và design.json. Chạy `.\Run-V40.ps1 -Mode VerifyStudy` từ thư mục dự án. Mỗi người chỉ nhận đúng một tệp HTML có mã của mình, mở trong trình duyệt trên máy tính. Không mở chung màn hình, trao đổi đáp án hoặc tải lại trang giữa chừng.
2. P001, P002, P003 thử hệ thống. Đặt tệp tải về BPIC40-P001.json đến BPIC40-P003.json vào participants. Không xem kết quả trước khi chốt đáp án.
3. P004 và P005 đọc độc lập. Đặt BPIC40-P004.json và BPIC40-P005.json vào references. P006.html ở thư mục gốc chỉ giải thích vai trò.
4. Chạy `.\Run-V40.ps1 -Mode Adjudicate`. Nếu có bất đồng về kết luận hoặc dòng căn cứ, hay có câu hết giờ, chỉ chuyển adjudication/P006.html cho P006. Nhận lại BPIC40-P006.json và đặt vào references. Nếu số bất đồng bằng 0, bỏ qua bước chuyển.
5. Chạy `.\Run-V40.ps1 -Mode Seal` và lưu mã gold trả về tách biệt. Chạy `.\Run-V40.ps1 -Mode Score -GoldSHA256 MA_DA_LUU` sau khi nhận đủ ba phiếu thử. Mở report/scores.json. Các bước không ghi đè kết quả.
6. A chỉ hiện log, B thêm kết luận kỹ thuật và C thêm dòng bằng chứng cho cùng kết luận. Mỗi câu xuất hiện ở cả ba chế độ trên ba người khác nhau. Chỉ chấm đúng/sai với đáp án đạt hoặc không đạt. Thời gian tính cả câu khó, chỉ khi tab hiển thị. Số lần mở chi tiết là chỉ báo thao tác. Hai cách trích dẫn đúng có thể khác nhau. Không diễn giải độ khớp dòng là độ đúng pháp lý, không khái quát kết quả từ ba người.

Không đưa tệp JSON của người tham gia vào Git. Mã phiếu phát hiện nhầm tệp, không xác thực danh tính hay chống sửa giờ trên máy khách.
