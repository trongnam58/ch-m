# BẢN MÔ PHỎNG: người bịa, không phải kết quả. Không phát cho ai.

# Phiếu nhóm X

Mỗi việc: đọc bảng, rồi ghi bạn sẽ xin xem loại bản ghi nào, có chuyển cho người khác không, và kết luận: đạt, không đạt, chưa đủ. Bấm giờ từng việc. Không tra cứu ngoài phiếu.

## T01

Kiểm tra: O_Created, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Created | 0 | A | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |

## T02

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete | 1099.0 |
| O_Create Offer | 0 | B | complete | 0.0 |
| O_Accepted | 6 | A | complete |  |
| A_Pending | 6 |  | complete |  |

Gợi ý của hệ thống: Không còn việc nào cần làm thêm trong phần bạn được xem.

## T03

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 1 | A | complete |  |
| O_Create Offer | 1 | B | complete |  |
| O_Sent (mail and online) | 1 | B | complete |  |
| O_Sent (mail and online) | 1 | A | complete |  |

## T04

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete | 0.0 |

Bạn không có quyền xem: A_Pending, O_Accepted.

Gợi ý của hệ thống: [R17] Chuyển cho vai trò VT3. Phần cần xem nằm ngoài quyền của bạn.

## T05

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |

Bạn không có quyền xem: O_Sent (mail and online).

## T06

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete | 0.0 |
| O_Create Offer | 0 | B | complete | 914.0 |
| O_Accepted | 8 | B | complete |  |
| A_Pending | 8 |  | complete |  |

Gợi ý của hệ thống: Không còn việc nào cần làm thêm trong phần bạn được xem.

## T07

Kiểm tra: O_Sent (mail and online), O_Accepted (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |

Bạn không có quyền xem: O_Sent (mail and online).

## T08

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Create Offer | 0 | B | complete |  |
| O_Sent (mail and online) | 0 | B | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |
| O_Create Offer | 8 | C | complete |  |
| O_Create Offer | 8 | D | complete |  |
| O_Sent (mail and online) | 8 | D | complete |  |
| O_Sent (mail and online) | 8 | C | complete |  |
| O_Create Offer | 28 | E | complete |  |
| O_Sent (mail and online) | 28 | E | complete |  |

Gợi ý của hệ thống: Không còn việc nào cần làm thêm trong phần bạn được xem.

## T09

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 8 | A | complete | 0.0 |
| O_Create Offer | 61 | B | complete | 781.0 |

Bạn không có quyền xem: A_Pending, O_Accepted.

## T10

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |
| O_Create Offer | 4 | B | complete |  |

Gợi ý của hệ thống: [R09] Hỏi người phụ trách chính sách, một lần cho mọi hồ sơ: Offer chỉ gửi bằng kênh online có tính là đã gửi không?

## T11

Kiểm tra: O_Created, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 1 | A | complete |  |
| O_Created | 1 | A | complete |  |
| O_Create Offer | 1 | B | complete |  |
| O_Created | 1 | B | complete |  |

## T12

Kiểm tra: O_Created, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Created | 0 | A | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |

Gợi ý của hệ thống: Không còn việc nào cần làm thêm trong phần bạn được xem.
