# C3 · Giao thức gán nhãn độc lập cho module luật

Trạng thái: đã chuẩn bị, chưa có người gán nhãn. Nhãn hiện có đều do mô hình gán một lượt, không phải nhãn chuyên gia, và không được gọi như vậy trong bài báo.

## Ai làm

Hai người đọc được luật tiếng Anh, làm riêng, không xem đầu ra của máy. Người thứ ba phân xử. Người viết mã không gán nhãn.

## Chọn mẫu

1. Chọn văn bản chưa dùng để sửa bộ đọc. Các văn bản đã dùng: 2008/48/EC, 2014/17/EU, (EU) 2023/2225, 2011/83/EU.
2. Lấy mẫu theo điều, không theo điểm, để các điểm cùng khoản không tách sang hai phần. Hạt giống ghi trước.
3. Mẫu gồm cả câu không có dẫn chiếu và câu không có quy phạm.
4. Chạy máy, lưu đầu ra kèm dấu mã, rồi mới phát phiếu trống.

## Phiếu 1 · Dẫn chiếu (mỗi câu một dòng)

| Cột | Cách điền |
|---|---|
| Đích | Mã đến điểm, ví dụ Art10(2)(a). Nhiều đích thì liệt kê hết, kể cả đích trong dải |
| Văn bản ngoài | Có hoặc không |
| Tác dụng | dẫn thường, định nghĩa, điều kiện, chỉ áp dụng, loại trừ, ngoại lệ của ngoại lệ, lựa chọn quốc gia |
| Chiều | Khoản nào bị tác động |
| Không chắc | Đánh dấu và ghi cách đọc thứ hai |

## Phiếu 2 · Quy phạm

| Cột | Cách điền |
|---|---|
| Chủ thể | Tên trong câu, hoặc "không nêu" |
| Tình thái | nghĩa vụ, cấm, quyền, coi như |
| Loại | thứ tự, thời hạn, nội dung |
| Mốc và số ngày | Chép nguyên văn |
| Điều kiện | Chép nguyên văn từng cụm |
| Không chắc | Đánh dấu |

Mẫu phiếu trống đã dùng: [nhan/quy_pham.json](nhan/quy_pham.json), [nhan/cau_luat_khac_3.json](nhan/cau_luat_khac_3.json).

## Tính điểm

1. Báo tỷ lệ đồng thuận và Cohen kappa cho từng cột trước khi phân xử.
2. Khóa nhãn đã phân xử, ghi sha256, rồi mới chấm.
3. Báo precision, recall, F1 riêng từng cột, kèm tử số và mẫu số. Câu không chắc báo riêng, không bỏ khỏi mẫu số chung.
4. Báo số quy phạm bị đảo nghĩa mà không có cảnh báo, và số bản nháp cần người sửa.
5. Sau khi chấm, sửa máy thì phải lấy mẫu mới. Mẫu cũ chỉ dùng làm hồi quy.

## Không được làm

- Không dùng tỷ lệ 34/34 cặp nguồn–đích cũ làm bằng chứng cho toàn bộ ngữ nghĩa.
- Không suy ra độ phủ trên BPIC 2017 từ các số này.
- Không mở phần `gdpr` của NormBench trước khi giao thức này được duyệt.
