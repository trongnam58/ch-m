# BPIC82 · Thử nghiệm hỗ trợ người đọc hồ sơ

## Phạm vi

Đây là pilot khả dụng trên dev. Không dùng số liệu pilot để suy ra độ chính xác pháp lý, khả năng khái quát của AI, ưu thế riêng của KG trước SQL hay thời gian tiết kiệm trong vận hành ngân hàng. Không sử dụng D4. Không thay đổi pilot BPIC55.

Mỗi người thử đọc 16 hồ sơ khác nhau. Mỗi mã R05, R07, R09, R12, R15, R16, R17 và R21 có hai hồ sơ, một có một offer và một có nhiều offer. Chọn trước theo hoạt động kích hoạt và số offer, không xem nhãn hoặc kết quả máy. Không dùng mẫu này để ước tính tỷ lệ vi phạm hay hiệu quả xếp thứ tự hàng chờ.

- Cả hai nhánh dùng cùng trường đã được phép xem, thời gian tương đối, chỉ báo, câu hỏi và bộ chọn đáp án. Cả hai đều tô những dòng do bộ kiểm tương ứng truy xuất, ẩn phán đoán và tên phương pháp.
- Nhánh SQL dùng dòng được tô theo bộ kiểm SQL xét đúng offer. Nhánh KG bổ sung nhóm sự kiện theo offer, mốc giây và danh sách nguồn tĩnh có thể đối chiếu. Hai bộ kiểm có thể trả cùng dòng. Khác biệt can thiệp là **gói hỗ trợ trình bày**. Mục `different_highlights` báo số hồ sơ có dòng được tô khác nhau.
- Mỗi người thử đọc tám câu mỗi nhánh, một câu mỗi nhánh cho từng quy tắc. Cùng hồ sơ được phân giữa những người khác nhau cho cả hai nhánh. Khi số người lẻ, chênh lệch tối đa một người trên mỗi hồ sơ. Dùng bốc thăm để gán bí danh cho người thử. Chuẩn bị bài tập luyện riêng không trùng 16 hồ sơ. Hướng dẫn, thiết bị và thời gian như nhau. Không cho người thử xem đáp án hoặc bảng điều phối.
- Hai người đọc độc lập chỉ nhận hồ sơ và hướng dẫn, không nhận tô dòng, dự đoán hay nguồn gợi ý. Người thứ ba đọc lại riêng những câu bất đồng, không được xem các câu trả lời trước. Thống nhất trên log không xác nhận nội dung liên hệ ngoài đời.

## Chuẩn bị và phân quyền

Từ thư mục gốc, dùng môi trường Python dự án. Lệnh đầu chỉ tạo kế hoạch, cờ `approved` mặc định là `false`. Đã có kế hoạch thì dùng lại hoặc tạo tệp tên khác khi cần đề cử lại. Các lệnh không ghi đè.

```powershell
python -m v82.study plan --out results/loan/BPIC82_plan_final.json
```

Mặc định P001–P003 thử giao diện, P004–P005 đọc độc lập, P006 phân xử. Có thể chỉ định `--testers P101 P102 P103 P104 --readers P105 P106 --judge P107` ở bước plan. Cần bí danh riêng cho từng người. Không lấy tên thật làm tham số. Không dùng bí danh đã được gán để giả định người đó đã tham gia hoặc đồng ý.

Điều phối viên đối chiếu phạm vi, quyền sử dụng dữ liệu, người nhận, việc tham gia tự nguyện, quyền rút, thời hạn lưu và yêu cầu của đơn vị. Mỗi dòng trong kế hoạch gắn với mã băm hồ sơ và bản chiếu chính xác. Chỉ người có thẩm quyền đã kiểm tra và đồng ý cho công bố nội bộ các bản chiếu này mới lập bản riêng `BPIC82_grant.json` từ kế hoạch với `approved` bằng `true`. Không sửa danh sách người, mẫu hay trường. Nếu không đủ quyền, dừng phát hành. Đây là tệp quản trị nội bộ. Mã băm kiểm tra tính nhất quán, không xác thực danh tính.

Không gửi nguyên thư mục. Dữ liệu đã dùng bí danh vẫn có nguy cơ nhận diện gián tiếp. Chỉ cấp một tệp HTML đúng người. Không cấp log thô, thư mục private, tệp mã, kế hoạch, kết quả của người khác hoặc đường dẫn nội bộ. Khi rút quyền, ngừng phát hành và xử lý bản sao đã cấp theo thỏa thuận. Công cụ ngoại tuyến không thu hồi tệp đã chuyển.

## Các bước sau khi được phê duyệt

```powershell
python -m v82.study prepare --root results/loan/BPIC82 --grant results/loan/BPIC82_grant.json
python -m v82.study adjudicate --root results/loan/BPIC82
python -m v82.study seal --root results/loan/BPIC82
python -m v82.study score --root results/loan/BPIC82 --gold-sha256 <dấu_Seal>
```

Chạy riêng từng dòng khi đến lượt. Thay `<dấu_Seal>` bằng giá trị `gold_sha256` in khi Seal hoàn tất.

1. **Prepare** xác nhận quyền đúng bộ dev, 16 bản chiếu và phiên bản giao diện. Cấp riêng `readers/P004.html` và `readers/P005.html`. Khi đã thu phiếu tự nguyện, đặt nguyên hai tệp tải xuống `P004.json`, `P005.json` vào `inbox/`.
2. **Adjudicate** so trạng thái và toàn bộ phương án gồm offer, dòng trích và bước tiếp theo. Nếu có bất đồng, cấp riêng `adjudication/P006.html` và nhận lại `inbox/P006.json`. Không cần phiếu trọng tài khi không có bất đồng.
3. **Seal** kiểm tra lại đáp án, chốt `sealed/private/gold.json`. Lưu riêng dấu in ra. Chỉ lúc này mới có các trang `sealed/forms/P001.html` đến `P003.html`. Mỗi người tự xác nhận tham gia, làm việc độc lập và có thể dừng. Thu tệp trả lời của từng người vào `inbox/`.
4. **Score** cần đầy đủ phiếu và mã băm chính xác. Thiếu phản hồi phải ghi chưa hoàn tất. Không tự điền hộ, không đổi người sau khi biết đáp án, không loại ca khó. Xem `report/summary.json`. Dữ liệu theo từng bí danh và câu nằm trong `report/private/by_task.json`.

## Tiêu chí và giới hạn

Người đọc có thể đánh dấu nhiều phương án dẫn chứng hợp lệ cho cùng một kết luận. Mỗi phương án chứa tập offer, tập dòng và bước tiếp theo. Người thử chọn một phương án. Điểm trọn vẹn cần đúng trạng thái và khớp đồng thời cả ba phần của ít nhất một phương án. Không ghép các phần riêng lẻ từ những đáp án khác nhau. Ca thiếu chứng cứ cần trích những dòng chỉ ra khoảng trống và chọn nơi xác minh hoặc ghi nhận chưa thể xác minh. Cần cho phép các đường dẫn hợp lệ khác nhau khi phân xử.

Đồng hồ mỗi người thử tính từ lúc hiện câu đến khi ghi, kể cả khi ẩn thẻ. Giới hạn 120 giây mỗi câu. Hết giờ tính một thất bại, cộng đủ thời gian. Không tính thời gian nghỉ giữa câu. Người đọc chuẩn và người phân xử không có hạn giờ. Không đo được thời gian chờ chứng từ ngoài hệ thống. Dùng `exact_per_hour` kèm tỷ lệ đúng toàn bộ, số ghi đạt nhầm, phản ví dụ bỏ sót, số chuyển duyệt có thể tránh, ẩn thẻ và hết giờ. `kappa` chỉ phản ánh mức nhất trí nhãn của hai người đọc trước phân xử, có thể trống nếu không xác định. Dùng tổng hợp mô tả. Các câu cùng người hoặc cùng hồ sơ không độc lập.

Trước nghiên cứu xác nhận, chốt tiêu chí an toàn, mức cải thiện tối thiểu có ý nghĩa, công suất dự kiến có xét tương quan theo cả người và hồ sơ, cách ghi nhận thời gian ngoài hệ thống và các ca không có nguồn. Cần kiểm soát danh tính, quan sát làm bài và tải lại phiếu nếu đòi hỏi phép đo có giám sát. Pilot ngoại tuyến không tự đảm bảo các điều kiện này.
