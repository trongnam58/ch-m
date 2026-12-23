# Bản chốt sáu điểm về cách hiểu luật

Chốt ngày 23-12-2026 theo quyết định của chủ dự án. Người trả lời là Claude, mô hình AI đã tham gia xây dựng hệ thống. **Đây không phải ý kiến chuyên gia và không độc lập.** Câu trả lời được viết sau khi đã biết nhãn, số đếm trên dev và hai bản trả lời AI trước đó.

## Hai loại đáp án, không trộn lẫn

| | Dùng để | Trạng thái |
|---|---|---|
| **Nhãn vận hành** (SQL trên log sạch) | Chấm mọi thực nghiệm của v9.0 | Giữ nguyên, đã khóa |
| **Cách hiểu luật** (bảng dưới) | Nói một "vi phạm" có nghĩa gì về pháp lý | Chốt ở đây |

Không đổi nhãn theo bảng dưới: lượt External đã chạy một lần theo nhãn cũ, và đổi nhãn sau khi thấy kết quả là chọn đáp án theo số liệu.

## Câu trả lời

| Câu | Quy ước của nhãn | Chốt | Lý do |
|---|---|---|---|
| Q1: gửi chỉ trực tuyến | Không tính là đã gửi | **Tùy trường hợp** | Điều 3(m) xét khách có lưu, xem lại và sao lại nguyên vẹn được không, không xét kênh. Nhật ký không cho biết |
| Q2: cuộc gọi "bị bỏ dở" | Chưa gọi | **Tùy trường hợp**; không đủ căn cứ nói là chưa gọi | Trên dev cả 113 việc gọi đều đã bắt đầu và đều đóng cách lúc hồ sơ chuyển sang thẩm định hoặc bị hủy không quá 3 giây. Nhiều khả năng hệ thống tự đóng. Điều 5(6) cũng không buộc giải thích qua điện thoại |
| Q3: 14 ngày khi chưa ký | Có áp dụng | **Không áp dụng** | Điều 14(1) là quyền rút khỏi hợp đồng đã ký, tính từ ngày ký hoặc ngày nhận điều khoản |
| Q4: 30 ngày khi chưa ký | Có áp dụng | **Không áp dụng** | Điều 13(1) nói về chấm dứt hợp đồng không xác định thời hạn. Ở đây chưa có hợp đồng, và mọi đề nghị đều ghi số kỳ |
| Q5: điểm 0 | Thiếu đánh giá | **Tùy trường hợp** | Điều 8(1) đòi đánh giá dựa trên thông tin đầy đủ, không đòi có điểm. Chưa biết số 0 nghĩa là gì |
| Q6: số tiền yêu cầu 0 | Thiếu thông tin | **Tùy trường hợp** | Trường này gần như chắc chắn chưa ghi, nhưng số tiền của đề nghị có ghi riêng, nên chưa thể nói ngân hàng thiếu thông tin |

## Hệ quả trên 251 vi phạm dev

| Nhóm | Số | Theo bản chốt |
|---|---:|---|
| R15, R16 | 72 | Điều luật không áp dụng |
| R12 | 85 | Chưa đủ thông tin |
| R05, R07, R09, chỉ gửi trực tuyến | 46 | Chưa đủ thông tin |
| R17, R20 | 34 | Chưa đủ thông tin |
| R05, R09, đề nghị chưa từng gửi (7 hồ sơ) | 14 | Trái quy tắc vận hành ở mọi cách hiểu, nhưng chưa phải trái luật |

Ở nhóm cuối, không đề nghị chưa gửi nào được khách chấp nhận: tất cả bị hủy hoặc bị từ chối. Điều 5(1) bảo vệ khách trước khi bị ràng buộc, nên việc không gửi một đề nghị bị bỏ không tự nó trái luật.

**Vậy không vi phạm nào trong 251 vi phạm đủ căn cứ để gọi là vi phạm Chỉ thị 2008/48/EC chỉ từ nhật ký.**

## Cách viết trong bài

- Viết: "kiểm tra tuân thủ các quy tắc vận hành lấy cảm hứng từ Chỉ thị 2008/48/EC"; "độ đúng so với nhãn vận hành".
- Không viết: "phát hiện vi phạm luật"; "được chuyên gia xác nhận"; "đáp án đúng về pháp lý".
