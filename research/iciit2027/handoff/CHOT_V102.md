# Chốt v10.2 · Lệnh giao việc và điều kiện dừng

Dùng khối đầu tiên cho phiên đang viết mã. [Phiếu công việc](GIAO_VIEC_V102.md) quy định đủ 10 mục. [Bảng nghiệm thu](NGHIEM_THU_V102.md) là nơi ghi tiến độ và bằng chứng. Khối cuối dành riêng cho phiên kiểm tra độc lập.

## Prompt cho agent đang triển khai

```text
Tiếp tục hoàn thiện v10.2 trong workspace hiện tại. Đọc AGENTS.md và ba tệp trong research/iciit2027/handoff/ gồm CHOT_V102.md, GIAO_VIEC_V102.md và NGHIEM_THU_V102.md. Dùng bản hiện tại của ba tệp này thay cho prompt chốt trước. Phạm vi gồm đủ 10 dòng của phiếu công việc.

Hãy trực tiếp triển khai, kiểm thử và bàn giao. Đầu tiên xác định mã đang có, kể cả thay đổi chưa commit của các phiên khác. Đối chiếu từng mục với đường gọi và đầu ra thật. Giữ các phần đã đúng, tái hiện lỗi trước khi sửa và ghi bằng chứng ngay sau từng nhóm việc. Đừng dừng ở lập kế hoạch hay tổng số test.

Hoàn thành Legal KG từ nguồn luật, nối với bằng chứng hồ sơ, sửa H1–H5 và kiểm tra chất lượng đầu vào, xung đột diễn giải, quyền theo thuộc tính và vòng kiểm chứng lại. Giữ lõi đối chứng v9.0, kiến trúc hiện tại và nguyên tắc LLM đề xuất, symbolic kiểm tra, người có thẩm quyền phê duyệt.

Ưu tiên phần chọn hành động tiếp theo. So sánh hỏi chính sách, xin chứng từ và chuyển người có quyền theo lợi ích dự kiến và chi phí. Một chứng từ có thể phục vụ nhiều nghĩa vụ. Một câu chính sách đã duyệt có thể dùng chung đúng phạm vi. Phải kiểm chứng lại từng nghĩa vụ và đo cả việc còn mở, sai sót, chi phí. Thực hiện đầy đủ HD1–HD5 và I3.

Chuẩn bị đối chứng KG với bảng quan hệ ở cả phía luật và hồ sơ, so sánh đầu cuối với Kiên Quang, giao diện nhận dữ liệu ngoài dev và bộ thử người thật. Kiểm tra ngoại tuyến bằng dữ liệu được phép. Tách phần đã làm khỏi phép đo thật cần chủ dự án chạy.

Không tự chạy thực nghiệm chính, D4, full BPIC, lượt 3.000 hồ sơ, API thật hay nghiên cứu với người thật. Không tự phê duyệt, sửa nhãn, đổi ngưỡng, ghi đè kết quả, commit hoặc push. Không thay đổi kiến trúc hay thêm mô hình mới.

Nếu bị chặn, ghi rõ điều kiện còn thiếu và tiếp tục những việc độc lập. Chỉ đánh dấu READY khi có bằng chứng. Không tự ghi VERIFIED. Báo riêng trạng thái kỹ thuật, trạng thái từng thực nghiệm và việc còn chờ tôi. Khi đáp ứng điều kiện bàn giao, dừng để kiểm tra độc lập. Không tự mở phiên bản tiếp theo.
```

## Ranh giới đã thống nhất

1. **Chỉnh đúng chỗ.** Dùng lại mã trong `lawkg`, `v10` và công cụ nghiên cứu hiện có. Có thể thêm bộ chuyển đổi, kiểm tra quyền, logic chọn việc, lệnh và test cần cho 10 mục. Giữ nguyên `v90`, `openlaw`, dữ liệu nguồn, chính sách gốc và kết quả cũ. Nếu giao diện hiện có thiếu dữ kiện, thêm lớp kiểm tra ở biên v10. Mọi hành vi mới phải có đối chứng cũ chạy lại được.
2. **Bảo toàn công việc.** Dùng CodeGraph trước khi tra mã nếu có `.codegraph/`. Đọc trạng thái Git, tệp mới và dấu mã thực tế. Không tự chuyển nhánh, khóa tệp, xóa dữ liệu hay ghi đè việc người khác. Nếu cùng tệp đã đổi, đọc phần thay đổi và tích hợp có chọn lọc. Không ghi đè phiếu hay chính sách thật.
3. **Dữ liệu được phép.** Dùng văn bản công khai cục bộ, mẫu tổng hợp, dữ liệu dev và phản hồi phát lại ngoại tuyến. Chỉ dùng mã đối chứng đã kiểm tra và được phép chạy. Lưu kết quả mới trong thư mục riêng. Nếu thiếu nhãn, dịch vụ, quyền hoặc người tham gia, chuẩn bị lệnh, thử với dữ liệu giả lập được ghi rõ và để phép đo thật chờ. Không gửi hồ sơ hoặc khóa ra ngoài.
4. **Đánh giá trung thực.** Tách kết quả có sẵn quy tắc, có sẵn đoạn luật và tự tìm từ văn bản. Tách đầu ra mô phỏng khỏi đầu ra thật. Giữ nguyên chia tập, mẫu số, tiêu chí, ngưỡng và mốc đối chứng. Báo cả kết quả âm, số ca bỏ ngỏ và chi phí phát sinh. Không dùng dữ liệu đánh giá để xếp hạng hành động.
5. **Điều kiện dừng.** Có thể bàn giao kỹ thuật khi các dòng kỹ thuật có bằng chứng, lỗi chặn đã xử lý, giao diện và lệnh chạy lại được, các mục chờ bên ngoài được tách riêng. Nếu còn mục kỹ thuật bị chặn, bàn giao phần có thể kiểm và ghi rõ phạm vi chưa sẵn sàng. Chỉ sửa tiếp khi có yêu cầu chưa đạt hoặc lỗi ảnh hưởng kết luận, bằng chứng, quyền, số đo hay khả năng tái lập. Kết quả không thuận lợi là kết quả nghiên cứu. Ghi hạn chế còn lại, không tự mở vòng tối ưu mới.

## Prompt cho phiên kiểm tra độc lập

```text
Kiểm tra độc lập v10.2 theo CHOT_V102.md, GIAO_VIEC_V102.md và NGHIEM_THU_V102.md trong research/iciit2027/handoff/. Xác nhận dấu mã rồi kiểm từng dòng trên mã hiện có. Đọc đường gọi thật, chạy lại bằng chứng ngoại tuyến và thêm phản ví dụ độc lập. Ưu tiên H1–H5, D1–D3, PQ1–PQ2 và HD1–HD5. Thử dữ liệu bị che, hai cách hiểu loại trừ, chi phí đảo thứ tự, dùng nhầm chứng từ giữa các offer, phê duyệt hết hiệu lực và vòng lặp không tiến triển. Kiểm cả đối chứng KG, so sánh Kiên Quang, lệnh ngoài dev và bộ thử người duyệt.

Giữ nguyên mã sản phẩm và các mốc cũ. Chỉ lưu biên bản kiểm riêng và xác nhận VERIFIED cho mục thật sự tái hiện trên đúng dấu mã. Không tự chạy thực nghiệm chính, mở dữ liệu giữ riêng, gọi dịch vụ thật hoặc tạo quyết định thật. Phân biệt lỗi chặn với hạn chế nghiên cứu. Kết luận riêng cho mỗi phép đo, ghi điều kiện còn thiếu và dừng khi không còn lỗi chặn.
```
