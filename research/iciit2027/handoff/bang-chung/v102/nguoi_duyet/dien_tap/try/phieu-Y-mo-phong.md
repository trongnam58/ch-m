# BẢN MÔ PHỎNG: người bịa, không phải kết quả. Không phát cho ai.

# Phiếu nhóm Y

Mỗi việc: đọc bảng, rồi ghi bạn sẽ xin xem loại bản ghi nào, có chuyển cho người khác không, và kết luận: đạt, không đạt, chưa đủ. Bấm giờ từng việc. Không tra cứu ngoài phiếu.

## T01

Kiểm tra: O_Created, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Created | 0 | A | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |

Gợi ý của hệ thống: Không còn việc nào cần làm thêm trong phần bạn được xem.

## T02

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete | 1099.0 |
| O_Create Offer | 0 | B | complete | 0.0 |
| O_Accepted | 6 | A | complete |  |
| A_Pending | 6 |  | complete |  |

## T03

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 1 | A | complete |  |
| O_Create Offer | 1 | B | complete |  |
| O_Sent (mail and online) | 1 | B | complete |  |
| O_Sent (mail and online) | 1 | A | complete |  |

Gợi ý của hệ thống: Không còn việc nào cần làm thêm trong phần bạn được xem.

## T04

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete | 0.0 |

Bạn không có quyền xem: A_Pending, O_Accepted.

## T05

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |

Bạn không có quyền xem: O_Sent (mail and online).

Gợi ý của hệ thống: [R09] Chuyển cho vai trò VT2. Phần cần xem nằm ngoài quyền của bạn.

## T06

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete | 0.0 |
| O_Create Offer | 0 | B | complete | 914.0 |
| O_Accepted | 8 | B | complete |  |
| A_Pending | 8 |  | complete |  |

## T07

Kiểm tra: O_Sent (mail and online), O_Accepted (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |

Bạn không có quyền xem: O_Sent (mail and online).

Gợi ý của hệ thống: [R07] Chuyển cho vai trò auditor. Phần cần xem nằm ngoài quyền của bạn.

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

## T09

Kiểm tra: O_Create Offer, A_Pending (Precedence).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 8 | A | complete | 0.0 |
| O_Create Offer | 61 | B | complete | 781.0 |

Bạn không có quyền xem: A_Pending, O_Accepted.

Gợi ý của hệ thống: [R17] Chuyển cho vai trò VT3. Phần cần xem nằm ngoài quyền của bạn.

## T10

Kiểm tra: O_Create Offer, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |
| O_Create Offer | 4 | B | complete |  |

## T11

Kiểm tra: O_Created, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 1 | A | complete |  |
| O_Created | 1 | A | complete |  |
| O_Create Offer | 1 | B | complete |  |
| O_Created | 1 | B | complete |  |

Gợi ý của hệ thống: [R05] Tìm bản ghi O_Sent (mail and online) của 2 offer. Cả dấu vết thường đi kèm cũng không có. Có thể chưa làm, có thể mất cả cụm.

## T12

Kiểm tra: O_Created, O_Sent (mail and online) (Response).

| Hoạt động | Ngày thứ | Offer | Trạng thái | Giá trị |
|---|---|---|---|---|
| O_Create Offer | 0 | A | complete |  |
| O_Created | 0 | A | complete |  |
| O_Sent (mail and online) | 0 | A | complete |  |
