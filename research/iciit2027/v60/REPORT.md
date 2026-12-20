# BPIC2017 thật · So sánh v6.0 và v5.5

Ngày 20/12/2026 · [Phương pháp](../../../V6.0.md) · [Bảng CSV](comparison.csv) · [Số liệu tập chính](external.json) · [Số liệu dev](dev.json)

## Tập so sánh chính

30,645 hồ sơ, 1,168,710 sự kiện. Hai lượt chạy riêng biệt khớp 674,190/674,190 kết luận kỹ thuật trên 22 quy tắc. V6.0 giữ nguyên bộ kiểm ký hiệu v5.5.

Với cùng quyền P2, có 70,162 lượt SATISFIED trênMã SHA-256 năm quy tắc. Giữ trích dẫn của v5.5 khi toàn bộ đường dẫn được phép cho 46,433 lượt (66.18%). V6.0 trích được 46,485 lượt (66.25%), thêm 52, mất 0.
Mã SHA-256
| Quy tắc | Đạt | Lọc trích dẫn v5.5 | v6.0 | Thêm | Mất | Chênh lệch điểm % [KTC 95%] |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 198 | 61 | 61 | 0 | 0 | +0.000 [0.000, 0.000] |
| R15 | 1,472 | 728 | 780 | 52 | 0 | +3.533 [2.616, 4.508] |
| R17 | 10,192 | 5,030 | 5,030 | 0 | 0 | +0.000 [0.000, 0.000] |
| R20 | 27,655 | 27,655 | 27,655 | 0 | 0 | +0.000 [0.000, 0.000] |
| R21 | 30,645 | 12,959 | 12,959 | 0 | 0 | +0.000 [0.000, 0.000] |
| all | 70,162 | 46,433 | 46,485 | 52 | 0 | +0.074 [0.054, 0.095] |

**Đối chứng chạy lại sau lọc.** Đây là cách tích hợp giả định, không phải hành vi mặc định của v5.5. 21,496/153,225 nhãn thay đổi (14.03%). Trong đó có 1,015 lượt chuyển sang đạt dù bản đầy đủ không đạt trạng thái này. Trong 51,187 lượt cùng báo đạt, 4,702 lượt (9.19%) không giữ đủ đường bằng chứng cho phạm vi ban đầu theo bộ kiểm. Thiếu bao phủ không đồng nghĩa với sai sự kiện.

| Quy tắc | Đổi nhãn | Mới báo đạt | Mất nhãn đạt | Cùng báo đạt | Không đủ căn cứ cho phạm vi gốc |
|---|---:|---:|---:|---:|---:|
| R12 | 1,642 | 0 | 136 | 62 | 1 |
| R15 | 692 | 0 | 692 | 780 | 0 |
| R17 | 6,177 | 1,015 | 5,162 | 5,030 | 0 |
| R20 | 0 | 0 | 0 | 27,655 | 0 |
| R21 | 12,985 | 0 | 12,985 | 17,660 | 4,701 |
| all | 21,496 | 1,015 | 18,975 | 51,187 | 4,702 |

**R15 với quyền P1.** Trong 1,472 lượt đạt, 701 lượt chỉ đích danh được một đường, 73 lượt nêu ít nhất một trong hai, 6 lượt chỉ xác nhận có căn cứ, 692 lượt chỉ nêu trạng thái. Đã từ chối đúng 153,225 yêu cầu R15 ngoài quyền được tạo có chủ đích.

**Cerebras gpt-oss-120b.** Mỗi nhánh nhận một lô gồm các mẫu khác nhau, gộp theo quy tắc, nhãn và mức dẫn chứng. Chấm đầu ra trước khi dùng mẫu dự phòng.

| Thông tin cấp cho mô hình | Đạt mọi kiểm tra | Đúng điều khoản | Đúng nhãn | Đúng mức dẫn chứng | Đúng nguồn cần tra |
|---|---:|---:|---:|---:|---:|
| Mô tả chỉ báo | 3/20 | 3/20 | 20/20 | 20/20 | 20/20 |
| Chỉ báo + tra mã điều khoản | 5/20 | 20/20 | 20/20 | 20/20 | 5/20 |
| Ngữ cảnh đồ thị | 5/20 | 20/20 | 20/20 | 20/20 | 5/20 |

Chạy v5.5 mất 148.3 giây. Thí nghiệm v6.0 mất 382.1 giây, gồm cả chạy lại trên bản lọc và chấm nhiều phạm vi. Thời gian này không so sánh trực tiếp độ trễ suy luận và không bao gồm Cerebras.

### Phân tích độ nhạy bổ sung cho R15

Trên bản đầy đủ có 242/1,472 hồ sơ đạt có nhiều căn cứ cho ít nhất một lần kích hoạt. Thay đổi xác suất hiển thị mỗi nhánh offer và lặp 10 seed cho mỗi mức. Seed 1 ở mức 50% khớp chính xác phép so sánh chính. Đây là phân tích sau khi xem kết quả.

| Xác suất cho xem | Lọc v5.5 trung bình | v6.0 trung bình | Thêm trung bình | Khoảng tăng theo seed |
|---|---:|---:|---:|---:|
| 25% | 361.4 | 410.9 | 49.5 | 32–58 |
| 50% | 737.4 | 798.5 | 61.1 | 52–71 |
| 75% | 1109.2 | 1152.9 | 43.7 | 35–53 |

## Tập dev v5.5

125 hồ sơ, 4,800 sự kiện. Hai lượt chạy riêng biệt khớp 2,750/2,750 kết luận kỹ thuật trên 22 quy tắc. V6.0 giữ nguyên bộ kiểm ký hiệu v5.5.

Với cùng quyền P2, có 279 lượt SATISFIED trên năm quy tắc. Giữ trích dẫn của v5.5 khi toàn bộ đường dẫn được phép cho 174 lượt (62.37%). V6.0 trích được 175 lượt (62.72%), thêm 1, mất 0.

| Quy tắc | Đạt | Lọc trích dẫn v5.5 | v6.0 | Thêm | Mất | Chênh lệch điểm % [KTC 95%] |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 6 | 2 | 2 | 0 | 0 | +0.000 [0.000, 0.000] |
| R15 | 7 | 3 | 4 | 1 | 0 | +14.286 [0.000, 50.000] |
| R17 | 36 | 15 | 15 | 0 | 0 | +0.000 [0.000, 0.000] |
| R20 | 105 | 105 | 105 | 0 | 0 | +0.000 [0.000, 0.000] |
| R21 | 125 | 49 | 49 | 0 | 0 | +0.000 [0.000, 0.000] |
| all | 279 | 174 | 175 | 1 | 0 | +0.358 [0.000, 1.099] |

**Đối chứng chạy lại sau lọc.** Đây là cách tích hợp giả định, không phải hành vi mặc định của v5.5. 90/625 nhãn thay đổi (14.40%). Trong đó có 3 lượt chuyển sang đạt dù bản đầy đủ không đạt trạng thái này. Trong 192 lượt cùng báo đạt, 17 lượt (8.85%) không giữ đủ đường bằng chứng cho phạm vi ban đầu theo bộ kiểm. Thiếu bao phủ không đồng nghĩa với sai sự kiện.

| Quy tắc | Đổi nhãn | Mới báo đạt | Mất nhãn đạt | Cùng báo đạt | Không đủ căn cứ cho phạm vi gốc |
|---|---:|---:|---:|---:|---:|
| R12 | 4 | 0 | 4 | 2 | 0 |
| R15 | 3 | 0 | 3 | 4 | 0 |
| R17 | 24 | 3 | 21 | 15 | 0 |
| R20 | 0 | 0 | 0 | 105 | 0 |
| R21 | 59 | 0 | 59 | 66 | 17 |
| all | 90 | 3 | 87 | 192 | 17 |

**R15 với quyền P1.** Trong 7 lượt đạt, 4 lượt chỉ đích danh được một đường, 0 lượt nêu ít nhất một trong hai, 0 lượt chỉ xác nhận có căn cứ, 3 lượt chỉ nêu trạng thái. Đã từ chối đúng 625 yêu cầu R15 ngoài quyền được tạo có chủ đích.

**Cerebras gpt-oss-120b.** Mỗi nhánh nhận một lô gồm các mẫu khác nhau, gộp theo quy tắc, nhãn và mức dẫn chứng. Chấm đầu ra trước khi dùng mẫu dự phòng.

| Thông tin cấp cho mô hình | Đạt mọi kiểm tra | Đúng điều khoản | Đúng nhãn | Đúng mức dẫn chứng | Đúng nguồn cần tra |
|---|---:|---:|---:|---:|---:|
| Mô tả chỉ báo | 3/17 | 3/17 | 17/17 | 17/17 | 17/17 |
| Ngữ cảnh đồ thị | 17/17 | 17/17 | 17/17 | 17/17 | 17/17 |

Chạy v5.5 mất 9.4 giây. Thí nghiệm v6.0 mất 10.9 giây, gồm cả chạy lại trên bản lọc và chấm nhiều phạm vi. Thời gian này không so sánh trực tiếp độ trễ suy luận và không bao gồm Cerebras.

## Cách đọc và giới hạn

- Sự kiện là thật. Quyền phân công là mô phỏng. Đây là đánh giá hồi cứu. Đã loại riêng 512 hồ sơ dành cho lần mở chính thức và 352 hồ sơ đã dùng cho dữ liệu công khai hoặc nghiên cứu trước khỏi tập chính.
- Độ phủ tính trên các cặp hồ sơ và quy tắc có kết luận SATISFIED. Cùng bộ kiểm, cùng hồ sơ, cùng quyền. Khoảng tin cậy bootstrap 2.000 lượt theo hồ sơ, có điều kiện trên một phương án phân quyền. Đối chứng lọc trích dẫn là lớp bổ sung cho đầu ra nội bộ của v5.5.
- P1 được cấp xác nhận tồn tại trong một phạm vi cố định. P2 được xem tính hợp lệ của từng bằng chứng thuộc phạm vi. Không so hai mức như hai thuật toán có cùng thông tin.
- Thử nghiệm ngôn ngữ dùng các mẫu đã gộp. Mô hình chọn thành phần câu trong danh mục tiếng Việt. Bộ kiểm từ chối đầu ra sai rồi dùng mẫu cục bộ. Mỗi lượt sinh có nhiều mẫu tương quan. Đây không phải hàng chục nghìn lần gọi LLM độc lập.
- Mã điều khoản đã có trong cả tra bảng và ngữ cảnh đồ thị. Điểm cao so với chỉ báo đơn thuần không tách được lợi ích riêng của đồ thị. Chưa đo độ dễ hiểu, bảo mật toàn hệ thống, tính đúng pháp lý hay chất lượng với người chấm độc lập.
- Lần chạy ban đầu dùng JSON thông thường. Sau đó thay cả cấu trúc lô và schema trên dev. Kết quả chính dùng cấu hình nghiêm ngặt. Không coi thay đổi trên dev là ước lượng độc lập.
- Lần đầu trên dev đạt graph 5/17, indicator 0/17.
