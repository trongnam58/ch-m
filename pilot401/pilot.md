# BPIC401 · Hướng dẫn điều phối

Đây là đợt mới trên 22 hồ sơ dev, độc lập với phiếu BPIC40. Không dùng lại câu trả lời cũ. Nếu một người đã xem đáp án hoặc gợi ý trên các hồ sơ này thì không coi họ là người đọc mù. Không gửi cả thư mục, design.json, báo cáo, hoặc bảng dự đoán cho người tham gia. Kiểm tra đồng bộ OneDrive và quyền truy cập trước khi thu trả lời. Chỉ thu dữ liệu khi đã giải thích quyền rút lui và nhận sự đồng ý.

1. Tại gốc dự án chạy `.\Run-V401.ps1 -Mode VerifyStudy`. Phát từng tệp HTML riêng theo bí danh. Dùng máy tính, không tải lại trang giữa chừng. Mỗi người có một câu tập dượt tổng hợp không tính giờ vào kết quả và 22 câu chính thức, tối đa 300 giây hiển thị mỗi câu. Mỗi người tự đánh giá dấu vết kỹ thuật.
2. P001, P002, P003 thử ba chế độ. A chỉ có nhật ký, B thêm kết luận có hỗ trợ cấp hồ sơ, C thêm trích dẫn và cảnh báo độ đầy đủ. Ba người bắt đầu lần lượt với A, B, C. Ghi các tệp BPIC401-P001.json đến BPIC401-P003.json vào participants. Tránh xem dữ liệu khi chưa khóa đáp án.
3. P004, P005 đọc độc lập, không thấy gợi ý. Đặt hai JSON vào references. P006.html ban đầu chỉ giải thích. Chạy `.\Run-V401.ps1 -Mode Adjudicate`. Chỉ nếu có bất đồng nhãn hoặc hết giờ mới chuyển adjudication/P006.html cho P006. Lưu BPIC401-P006.json vào references. Nếu cùng nhãn nhưng khác dòng, cả hai tập dòng được giữ. Hết giờ phân xử không tạo nhãn.
4. Chạy `.\Run-V401.ps1 -Mode Seal`. Cất riêng dấu băm gold ngoài máy. Có thêm bản ghi SHA ở thư mục cha để phát hiện tạo lại đáp án. Tệp trên cùng máy không chống được người có quyền xóa mọi bản sao.
5. Chạy `.\Run-V401.ps1 -Mode Score -GoldSHA256 MA_DA_LUU`. Xem report/scores.json. machine_vs_blind chỉ tính nhãn độc lập xác định, báo cả độ phủ. Mốc thời gian đo trong trình duyệt không phải phép đo sự tập trung. Không kết luận ý nghĩa thống kê từ ba người.

Nếu người thử rút, dùng thêm `-Withdrawn P003` khi Score với bí danh tương ứng. Chỉ báo cáo mô tả, không bù dữ liệu. Nếu một trong hai người đọc rút trước bước Adjudicate, thêm `-AbsentReader P005` ở bước đó. P006 sẽ là người đọc thứ hai và chỉ giữ nhãn hai người thống nhất. Nếu P006 rút, thêm `-JudgeWithdrawn` khi Seal để loại câu chưa thống nhất. Không tiếp tục dùng phiếu đã rút. Nếu có thay đổi sau niêm phong thì dừng, lập đợt khác và ghi lại lý do.

Gói độc lập chạy bằng `python -m pilot401 --lock-sha256 $pin` cùng các lệnh prepare, verify, adjudicate, seal và score. Sau khi tạo phiếu, truyền --design-sha256 cho các bước tiếp. Lệnh score cần --gold-sha256. Không dùng heldout cho pilot.
