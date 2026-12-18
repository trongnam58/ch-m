# v5.1 · Quy ước trước khi chạy lại dev

Phạm vi là kiểm thử kỹ thuật trên dev và các phản chứng tổng hợp. Đây là phát triển sau khi xem lỗi v5.0, không phải một thực nghiệm xác nhận. V4.0.1 có giao thức riêng và giữ nguyên mẫu heldout. Không cho phép dùng kết quả chính thức để sửa mã hoặc chọn ngưỡng.

## Điều kiện nghiệm thu

- Đóng băng v5.0 trước thay đổi bằng gói ZIP có SHA-256 b754a1e03cca009c3456574042545da2e71905427b3aa9ec1b3d4a62353c6b75. Kiểm tra khóa v4.0.1. Bảo toàn tệp kết quả cũ.
- Chạy lại 19 phản chứng, kiểm thử cả hồ sơ độc lập trong cùng lô, thay đổi thứ tự dòng, trường bị thiếu, nguồn mâu thuẫn, ID rỗng giả và chứng từ có cùng nội dung nhưng khác nguồn cấp. Phiếu mới gắn với nguồn cấp và bằng chứng. Phiếu chưa gắn phải được xác nhận lại.
- R01–R22, chẩn đoán R25/R29/R30 riêng. Báo chênh lệch so với dữ liệu gốc và 136 kịch bản của v4.0.1 cho cả ba phạm vi. Không ép trùng khớp nếu đường bằng chứng cũ có mâu thuẫn. Rà lại các thay đổi, nhất là kết luận xác định mới, và ghi rõ mọi hạn chế trước khi chốt.
- Kiểm toàn bộ quan hệ của mỗi nhóm trước khi cập nhật. Kết quả theo log vẫn phục vụ chẩn đoán. Chuyển duyệt các đường suy luận phụ thuộc nhóm mâu thuẫn, giữ kết quả có nguồn độc lập. Mọi sửa đổi có thể tái hiện từ bản gốc, sổ đã ghim và phiếu đã duyệt.

## Đo truy xuất

Giữ mô hình, ngưỡng và phân nhóm của v5.0 để đo thăm dò. Không dùng hình dạng tương lai của hồ sơ để chọn lại mô hình. Lọc symbolic trước, chỉ gọi MLP nếu còn nhiều ứng viên. Ứng viên duy nhất vẫn cần chứng từ. Thuận lợi khi có sổ tra trực tiếp phải được báo riêng.

Trên các hồ sơ nhiều offer của dev, che từng liên kết, che toàn bộ và che lồng nhau ở 5%, 10%, 20%, 30%, 50% với các seed 5101–5103. Tách hồi cứu và thời điểm truy vấn. Khi đo tại thời điểm truy vấn, chỉ thấy lịch sử trước thời điểm đó và bản thân truy vấn. Đánh giá theo số ứng viên còn lại, cả nhóm 0. Ghi rõ tỷ lệ che thực tế và số truy vấn. Đối chứng gần nhất, MLP trước và sau ngưỡng, top 1 và 2, độ phủ, tỷ lệ sai và bootstrap theo hồ sơ. Các lượt của cùng một hồ sơ không độc lập. Không dùng sổ đối chiếu làm đặc trưng xếp hạng. Không suy từ hiệu quả trên dev sang hiệu quả ngoài mẫu.
