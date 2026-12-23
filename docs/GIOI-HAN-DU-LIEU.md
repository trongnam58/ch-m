# BPIC2017 · Giới hạn chứng cứ khi kiểm tra tuân thủ

Kiểm kê trên toàn bộ `bpic2017_events.parquet` mà pipeline sử dụng. SHA-256 của tệp là `da4d608c212dba2d3a23b6d52adb5fc7c36f7b4fd37b7f690b6fe17aeec834c9`. Phép kiểm kê đọc các cột và thống kê mô tả, không sinh dự đoán, chấm gold hoặc chọn lại holdout. Bộ dữ liệu ghi quy trình xử lý các đơn xin vay trực tuyến của một tổ chức tài chính Hà Lan. [Nguồn BPIC2017](https://doi.org/10.4121/uuid:5f3067df-f10b-45da-b98b-86ae4c7a310b)

## Các quan sát có thể tái lập

| Đơn vị đếm trên tệp hiện tại | Kết quả |
|---|---:|
| Sự kiện / application / mã offer phân biệt | 1.202.267 / 31.509 / 42.995 |
| Cột / tên hoạt động phân biệt | 19 / 26 |
| Application chứa ít nhất hai `OfferID` phân biệt | 8.559 |
| `W_Validate application/complete` có `OfferID` / tổng số | 0 / 15.848 |
| `O_Accepted/complete` có `OfferID` / tổng số | 17.228 / 17.228 |
| `O_Create Offer` có `EventID` khớp mã offer xuất hiện trong cùng application / tổng số | 42.995 / 42.995 |
| Application có loại `Limit raise` | 3.389 |
| Application có `A_Pending` | 17.228 |
| Application có khoảng từ `A_Pending` đầu tiên tới sự kiện cuối của chính hồ sơ ít hơn 14 × 24 giờ | 17.226 / 17.228 |
| Application có ít nhất 14 × 24 giờ từ `A_Pending` đầu tiên tới sự kiện cuối toàn bộ log | 17.020 / 17.228 |
| Trong 17.020 hồ sơ trên, số hồ sơ vẫn có sự kiện cuối của chính mình trước mốc 14 × 24 giờ | 17.018 |

Thời điểm sớm nhất và muộn nhất trong tệp là 01/01/2016 09:51:15.304 UTC và 01/02/2017 14:11:03.499 UTC. Các khoảng 14 × 24 giờ chỉ mô tả độ dài dấu vết. Hạn rút theo luật dùng ngày lịch và căn cứ xác định mốc bắt đầu riêng. Hai hồ sơ có dấu vết dài hơn vẫn cần bằng chứng rằng kênh nhận thông báo rút được ghi nhận đầy đủ. Cả 21.844 dòng mang `lifecycle:transition=withdraw` đều có `EventOrigin=Workflow`. Các thuộc tính `CreditScore`, `Accepted` và `Selected` có giá trị trên dòng tạo offer. Chúng thiếu dấu thời gian riêng cho việc chấm điểm, cập nhật trạng thái hoặc ký.

## Điều kiện để đưa ra kết luận trên từng hồ sơ

| Khoản trong danh mục thực thi | Log cung cấp được gì | Căn cứ cần bổ sung |
|---|---|---|
| 5(1), 6(1) · thông tin trước giao kết | Kênh gửi offer, mốc gửi và trả lại offer | Bản thông tin đúng chế độ sản phẩm, nội dung/phiên bản và phương tiện cung cấp, thời điểm cung cấp so với lần người tiêu dùng bị ràng buộc, căn cứ xét ngoại lệ. |
| 8(1) · đánh giá khả năng trả nợ | Trình tự công việc, điểm ghi trên dòng tạo đúng offer, mốc offer được chấp nhận | Hồ sơ quyết định ghi thời điểm, nguồn thông tin và phạm vi của đánh giá; căn cứ nối đánh giá với đúng thỏa thuận; thời điểm giao kết. Giá trị 0 hay giá trị dương tự nó đều chưa xác lập việc thực hiện nghĩa vụ. |
| 8(2) · tăng đáng kể tổng tín dụng | Nhãn hồ sơ yêu cầu tăng hạn mức, số tiền xin vay và số tiền đề nghị | Hợp đồng hiện hữu, hạn mức trước/sau của cùng hợp đồng, phụ lục thay đổi và ngày hiệu lực, căn cứ về mức tăng đáng kể, lần cập nhật thông tin và đánh giá tương ứng. |
| 11(1) · thay đổi lãi suất | Thuộc tính tiền và kỳ hạn của offer | Lịch sử lãi suất hợp đồng, ngày áp dụng từng lần điều chỉnh, nội dung và thời điểm thông báo cho đúng thay đổi, căn cứ về ngoại lệ thông báo định kỳ. |
| 14(1) · quyền rút | Trạng thái ứng dụng/offer và thao tác đóng, hủy công việc | Ngày giao kết, ngày nhận điều khoản và thông tin liên quan, chứng từ gửi thông báo rút, phạm vi kênh và thời gian quan sát. Không có yêu cầu rút có thể đơn giản là khách chọn giữ khoản vay. |

Danh mục phần mềm có sáu khoản với thành phần kiểm tra, bao gồm tác vụ rà quyền rút. Trong cấu hình mặc định có 11 vai trò chứng cứ, hai vai trò có hoạt động ứng viên, chín vai trò chưa gắn hoạt động. Cả 11 thiếu xác nhận độ phủ lịch sử. Việc lập chỉ mục 32 điều và 3 phụ lục phục vụ truy xuất văn bản. Để đánh giá chính xác từng khoản còn cần xác định quy định áp dụng cho thời kỳ, sản phẩm, trường hợp ngoại lệ và nhãn hồ sơ có căn cứ độc lập. [Danh mục thành phần](../configs/loan_rule_catalog.json) · [Cấu hình chứng cứ](https://github.com/trongnam58/ch-m/blob/v8.9/configs/loan_evidence.json) · [Văn bản dùng để dựng KG](https://eur-lex.europa.eu/eli/dir/2008/48/oj/eng)

Đơn vị cung cấp mô tả nhiều lần đánh giá cùng một application và giai đoạn kiểm tra giấy tờ sau khi nhận offer có chữ ký. Offer log công bố riêng là tập con với mã định danh dùng chung. Nó hỗ trợ truy vết offer nhưng không mở rộng thời gian quan sát sau giao kết. [Giải thích quy trình](https://promforum.win.tue.nl/discussion/764/activity-explanation) · [Mô tả offer log](https://research.tue.nl/nl/datasets/bpi-challenge-2017-offer-log-2/)
