# BPIC2017 · So sánh v6.1 và v6.0

[Phương pháp và giới hạn](../../../V6.1.md) · [CSV](comparison.csv) · [Tập chính](external.json) · [Dev](dev.json)

Số đếm dùng dấu phẩy phân nhóm hàng nghìn. Đơn vị là lượt hồ sơ × quy tắc, trừ khi ghi khác. Các quyền là mô phỏng trên nhật ký thật. Các khoảng 95% dùng 2.000 mẫu bootstrap theo hồ sơ.

## Tập chính · 30,645 hồ sơ và 1,168,710 sự kiện

Đã khớp 674,190 quyết định trên 22 quy tắc với bản lưu v6.0. Đã đối chiếu phân bố đầu ra P0, P1, P2 và từng đầu ra trước khi thêm trích dẫn.

### Cùng kiểm toán viên P2, cùng quyền xem

| Quy tắc | Kích hoạt | Đạt | Đầy đủ v6.0 | Đầy đủ v6.1 | Mốc đối soát mới | Một phần mới | Có dẫn chứng v6.1 | Tăng điểm % [KTC 95%] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R12 | 21,258 | 198 | 61 | 61 | 20,861 | 96 | 21,018 | +98.58 [98.42, 98.74] |
| R15 | 10,153 | 1,472 | 780 | 780 | 0 | 0 | 780 | +0.00 [0.00, 0.00] |
| R17 | 16,770 | 10,192 | 5,030 | 5,030 | 3,303 | 0 | 8,333 | +19.70 [19.14, 20.31] |
| R20 | 30,645 | 27,655 | 27,655 | 27,655 | 2,990 | 0 | 30,645 | +9.76 [9.42, 10.09] |
| R21 | 30,645 | 30,645 | 12,959 | 12,959 | 0 | 4,701 | 17,660 | +15.34 [14.93, 15.75] |
| all | 109,471 | 70,162 | 46,485 | 46,485 | 27,154 | 4,797 | 78,436 | +29.19 [28.94, 29.43] |

- **Bằng chứng đầy đủ** vẫn là 46,485/70,162 (66.25%) trên các lượt SATISFIED.
- **Có ít nhất một trích dẫn** tăng từ 46,485/109,471 (42.46%) lên 78,436/109,471 (71.65%). Cột cuối dùng mẫu số kích hoạt, bao gồm UNKNOWN và CONFLICT.
- Có 27,154/27,154 lượt chẩn đoán dẫn ít nhất một sự kiện trùng với tác vụ đối soát nội bộ của v5.5. Đây là phép kiểm nhất quán nội bộ.
- Từ chối 766,125 yêu cầu sai quyền có chủ đích. Bộ kiểm từ chối 61,209 lần bỏ một trích dẫn. Đây là kiểm thử cấu trúc và phân quyền đã mô phỏng.

#### Độ nhạy theo quyền xem

| Xác suất hiện mỗi nhánh | Đầy đủ | Mốc đối soát | Một phần | Tổng có trích dẫn |
|---|---:|---:|---:|---:|
| 25% | 36,591 | 22,778 | 3,621 | 62,990 |
| 50% | 46,485 | 27,154 | 4,797 | 78,436 |
| 75% | 57,769 | 28,998 | 3,608 | 90,375 |

### Kịch bản riêng với hai kiểm toán viên P2 đã có quyền

Cả ba chính sách giao 15,322 hồ sơ cho B, còn lại cho A. Mỗi hồ sơ chỉ giao một người. Chấm số lượt có bằng chứng đầy đủ trên cùng số lượt SATISFIED.

| Quy tắc | Đạt | Lịch cố định | Ưu tiên số sự kiện xem được | Ưu tiên bằng chứng | So với cố định, điểm % | So với số sự kiện, điểm % |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 198 | 53 | 87 | 91 | +19.19 [13.85, 24.71] | +2.02 [0.47, 4.33] |
| R15 | 1,472 | 792 | 1,121 | 1,131 | +23.03 [20.88, 25.33] | +0.68 [0.28, 1.13] |
| R17 | 10,192 | 5,044 | 7,597 | 7,605 | +25.13 [24.26, 25.97] | +0.08 [0.03, 0.14] |
| R20 | 27,655 | 27,655 | 27,655 | 27,655 | +0.00 [0.00, 0.00] | +0.00 [0.00, 0.00] |
| R21 | 30,645 | 13,033 | 19,882 | 19,956 | +22.59 [22.13, 23.06] | +0.24 [0.19, 0.30] |
| all | 70,162 | 46,577 | 56,342 | 56,438 | +14.05 [13.76, 14.37] | +0.14 [0.11, 0.17] |

Tỷ lệ đầy đủ lần lượt là 66.38%, 80.30% và 80.44%. Đổi người so với lịch cố định ở 8,492 hồ sơ. Giới hạn khi bỏ ràng buộc khối lượng là 56,438 lượt. Khoảng tin cậy lấy mẫu lại các hồ sơ sau khi cố định phân công, chưa phản ánh biến động khi tối ưu lại lịch.

### Cerebras · gpt-oss-120b

Các số đếm là số mẫu đạt trước khi áp dụng văn bản dự phòng. Mỗi dòng là một lô. Mỗi tập dùng lại cùng các mẫu công khai.

| Thử nghiệm | Ngữ cảnh | Đạt | Nguồn | Điều khoản | Nhãn | Mức | Định dạng | Token vào + ra |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| v6.0 lưu | graph | 5/20 | 5 | 20 | 20 | 20 | 20 | 2253 + 870 |
| v6.0 lưu | indicator | 3/20 | 20 | 3 | 20 | 20 | 20 | 1500 + 729 |
| v6.0 lưu | lookup | 5/20 | 5 | 20 | 20 | 20 | 20 | 1550 + 717 |
| Lô mảng | graph | 0/20 | 0 | 0 | 0 | 0 | 0 | 2406 + 784 |
| Lô mảng | graph_reverse | 20/20 | 20 | 20 | 20 | 20 | 20 | 2406 + 867 |
| Lô mảng | graph_rotate | 0/20 | 0 | 0 | 0 | 0 | 0 | 2406 + 823 |
| Lô mảng | indicator | 3/20 | 20 | 3 | 20 | 20 | 20 | 1553 + 875 |
| Lô mảng | lookup | 0/20 | 0 | 0 | 0 | 0 | 0 | 1603 + 814 |
| Lô mảng | lookup_reverse | 0/20 | 0 | 0 | 0 | 0 | 0 | 1603 + 816 |
| Lô mảng | lookup_rotate | 0/20 | 0 | 0 | 0 | 0 | 0 | 1603 + 968 |
| Lô mảng | v60_graph | 5/20 | 5 | 20 | 20 | 20 | 20 | 2253 + 870 |
| Lô mảng | v60_graph_repeat | 5/20 | 5 | 20 | 20 | 20 | 20 | 2253 + 870 |
| Theo mã câu hỏi | graph | 20/20 | 20 | 20 | 20 | 20 | 20 | 2786 + 804 |
| Theo mã câu hỏi | graph_reverse | 20/20 | 20 | 20 | 20 | 20 | 20 | 2786 + 1217 |
| Theo mã câu hỏi | graph_rotate | 20/20 | 20 | 20 | 20 | 20 | 20 | 2786 + 1247 |
| Theo mã câu hỏi | indicator | 3/20 | 20 | 3 | 20 | 20 | 20 | 1933 + 974 |
| Theo mã câu hỏi | lookup | 20/20 | 20 | 20 | 20 | 20 | 20 | 1983 + 903 |
| Theo mã câu hỏi | lookup_reverse | 20/20 | 20 | 20 | 20 | 20 | 20 | 1983 + 1062 |
| Theo mã câu hỏi | lookup_rotate | 20/20 | 20 | 20 | 20 | 20 | 20 | 1983 + 1072 |
| Theo mã câu hỏi | v60_graph | 20/20 | 20 | 20 | 20 | 20 | 20 | 2672 + 1029 |

## Tập phát triển · 125 hồ sơ và 4,800 sự kiện

Đã khớp 2,750 quyết định trên 22 quy tắc với bản lưu v6.0. Đã đối chiếu phân bố đầu ra P0, P1, P2 và từng đầu ra trước khi thêm trích dẫn.

### Cùng kiểm toán viên P2, cùng quyền xem

| Quy tắc | Kích hoạt | Đạt | Đầy đủ v6.0 | Đầy đủ v6.1 | Mốc đối soát mới | Một phần mới | Có dẫn chứng v6.1 | Tăng điểm % [KTC 95%] |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R12 | 91 | 6 | 2 | 2 | 85 | 4 | 91 | +97.80 [94.38, 100.00] |
| R15 | 41 | 7 | 4 | 4 | 0 | 0 | 4 | +0.00 [0.00, 0.00] |
| R17 | 64 | 36 | 15 | 15 | 20 | 0 | 35 | +31.25 [20.34, 42.65] |
| R20 | 125 | 105 | 105 | 105 | 20 | 0 | 125 | +16.00 [9.60, 22.40] |
| R21 | 125 | 125 | 49 | 49 | 0 | 17 | 66 | +13.60 [8.00, 20.00] |
| all | 446 | 279 | 175 | 175 | 125 | 21 | 321 | +32.74 [28.83, 36.83] |

- **Bằng chứng đầy đủ** vẫn là 175/279 (62.72%) trên các lượt SATISFIED.
- **Có ít nhất một trích dẫn** tăng từ 175/446 (39.24%) lên 321/446 (71.97%). Cột cuối dùng mẫu số kích hoạt, bao gồm UNKNOWN và CONFLICT.
- Có 125/125 lượt chẩn đoán dẫn ít nhất một sự kiện trùng với tác vụ đối soát nội bộ của v5.5. Đây là phép kiểm nhất quán nội bộ.
- Từ chối 3,125 yêu cầu sai quyền có chủ đích. Bộ kiểm từ chối 284 lần bỏ một trích dẫn. Đây là kiểm thử cấu trúc và phân quyền đã mô phỏng.

#### Độ nhạy theo quyền xem

| Xác suất hiện mỗi nhánh | Đầy đủ | Mốc đối soát | Một phần | Tổng có trích dẫn |
|---|---:|---:|---:|---:|
| 25% | 141 | 99 | 18 | 258 |
| 50% | 175 | 125 | 21 | 321 |
| 75% | 232 | 130 | 14 | 376 |

### Kịch bản riêng với hai kiểm toán viên P2 đã có quyền

Cả ba chính sách giao 62 hồ sơ cho B, còn lại cho A. Mỗi hồ sơ chỉ giao một người. Chấm số lượt có bằng chứng đầy đủ trên cùng số lượt SATISFIED.

| Quy tắc | Đạt | Lịch cố định | Ưu tiên số sự kiện xem được | Ưu tiên bằng chứng | So với cố định, điểm % | So với số sự kiện, điểm % |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 6 | 2 | 4 | 5 | +50.00 [0.00, 100.00] | +16.67 [0.00, 57.14] |
| R15 | 7 | 4 | 5 | 5 | +14.29 [0.00, 50.00] | +0.00 [0.00, 0.00] |
| R17 | 36 | 16 | 27 | 27 | +30.56 [16.22, 46.88] | +0.00 [0.00, 0.00] |
| R20 | 105 | 105 | 105 | 105 | +0.00 [0.00, 0.00] | +0.00 [0.00, 0.00] |
| R21 | 125 | 50 | 85 | 85 | +28.00 [20.00, 36.00] | +0.00 [0.00, 0.00] |
| all | 279 | 177 | 226 | 227 | +17.92 [12.73, 23.35] | +0.36 [0.00, 1.10] |

Tỷ lệ đầy đủ lần lượt là 63.44%, 81.00% và 81.36%. Đổi người so với lịch cố định ở 44 hồ sơ. Giới hạn khi bỏ ràng buộc khối lượng là 227 lượt. Khoảng tin cậy lấy mẫu lại các hồ sơ sau khi cố định phân công, chưa phản ánh biến động khi tối ưu lại lịch.

### Cerebras · gpt-oss-120b

Các số đếm là số mẫu đạt trước khi áp dụng văn bản dự phòng. Mỗi dòng là một lô. Mỗi tập dùng lại cùng các mẫu công khai.

| Thử nghiệm | Ngữ cảnh | Đạt | Nguồn | Điều khoản | Nhãn | Mức | Định dạng | Token vào + ra |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| v6.0 lưu | graph | 17/17 | 17 | 17 | 17 | 17 | 17 | 2189 + 686 |
| v6.0 lưu | indicator | 3/17 | 17 | 3 | 17 | 17 | 17 | 1436 + 751 |
| Lô mảng | graph | 17/17 | 17 | 17 | 17 | 17 | 17 | 2342 + 723 |
| Lô mảng | lookup | 17/17 | 17 | 17 | 17 | 17 | 17 | 1539 + 638 |
| Lô mảng | v60_graph | 17/17 | 17 | 17 | 17 | 17 | 17 | 2189 + 686 |
| Theo mã câu hỏi | graph | 17/17 | 17 | 17 | 17 | 17 | 17 | 2656 + 866 |
| Theo mã câu hỏi | lookup | 17/17 | 17 | 17 | 17 | 17 | 17 | 1853 + 865 |

## Cách đọc thử nghiệm ngôn ngữ

Trong lô mảng, v60_graph và v60_graph_repeat chạy lại prompt cũ. Các nhánh còn lại dùng mã nguồn có nghĩa. Nếu danh sách không đọc được hoặc sai số phần tử thì cả lô bị từ chối và mọi cột đều bằng 0. Không thể suy ra mô hình đã chọn sai từng điều khoản trong các lô này.

Trong lô theo mã câu hỏi, v60_graph dùng ngữ cảnh và mã nguồn số của v6.0 trong khuôn mới. graph thêm hoạt động và tên thuộc tính từ đồ thị. lookup chỉ tra ánh xạ điều khoản. indicator chỉ có chỉ báo. reverse đảo thứ tự nguồn và rotate dịch hai vị trí. Các mẫu theo mã vẫn cho chọn đủ năm nguồn và bốn điều khoản. Không coi các hoán vị hoặc số lần sử dụng lại một mẫu là quan sát độc lập.
