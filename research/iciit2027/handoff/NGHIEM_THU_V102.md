# Phiếu nghiệm thu v10.2 · Điền trong khi triển khai

[Prompt chốt](CHOT_V102.md) · [Yêu cầu và ca nghiệm thu](GIAO_VIEC_V102.md)

> **Kiểm chéo mốc `f399c612` và `26dc378f`** · [Biên bản ngày 24/12](bang-chung/v102/kiem_lai_2412/README.md).
> Cần thống nhất nhóm dữ liệu học và chính sách của phép so sánh trước khi đo chính thức.
> Giữ nguyên trạng thái của lần bàn giao để truy vết.

> **Lưu ý sau lần chốt ngày 24/12.** Các trạng thái và số liệu dưới đây gắn với hai dấu mã trong bảng.
> [Bản sửa Legal KG sau lần chốt](SUA_LOI_LEGAL_KG_OFFLINE.md) đã thay đổi bộ đọc, cách chấm và bước lập phiếu.
> Cần đối chiếu lại các mục liên quan trước khi dùng cho bản mới. Giữ nguyên bằng chứng và trạng thái của lần chốt cũ.

**Hồi quy trên mã mới, 24/12/2026.** Phiên sửa phần đọc luật đã xong. Đã chạy lại toàn bộ trên v10 `f399c612…`, lawkg `26dc378f…`: [biên bản](bang-chung/v102/hoi_quy/f399c612/README.md). Các dòng bên dưới vẫn ghi số của mã bàn giao; biên bản nêu chỗ nào đổi. Phép so với kienquang đã sửa hai lỗi về dữ liệu học và đo lại: [ss](bang-chung/v102/ss/README.md). Còn mở: HD5 có cùng hai lỗi đó, và hai ca cài lỗi mới lọt qua ở phần đọc luật.

**Sau bàn giao, 24/12/2026: đã chốt sáu câu chính sách.** Chủ dự án chọn theo [cách hiểu suy từ mã của kienquang](bang-chung/v102/ss/cach_hieu_kienquang/README.md): Q1 không, Q2 có, Q3 có, Q4 có, Q5 không, Q6 không. Chỉ Q2 khác v9.0. Đây là giả định nghiên cứu, không phải ý kiến chuyên gia.

- **Lỗi lộ ra khi ghi đáp án.** `v10/explain.py` bỏ qua câu trả lời chính sách và lấy kết luận của v9.0, nên phiên làm việc nêu nhầm 85 vi phạm R12 trên 125 hồ sơ dev. Các lần thử trước không thấy vì luôn trả lời giống v9.0. Đã sửa: 91 lượt R12 đều đạt, 166 vi phạm còn lại chờ đối chiếu chứng từ.
- **Bằng chứng.** [sau_ban_giao](bang-chung/v102/sau_ban_giao): kiểm thử đỏ khi bỏ bản sửa, xanh sau sửa; `v10/tests` 571 đạt, lawkg, openlaw và so sánh 393 đạt, trên mã v10 `f399c612…`, lawkg `26dc378f…`. Các lượt còn lại đã chạy sau đó, xem biên bản ở trên.
- **Khi kiểm độc lập, xét lại** các mục dựa trên phần giải thích và phiên làm việc (D3, HD4). READY của chúng thuộc mã cũ, có lỗi này.
- **Đính chính về E10H sau khi tái tạo 12 phiếu.** Phiếu diễn tập chỉ có R05, R07, R09, R17 nên Q2 không làm đổi đáp án R12 nào trong bộ này. Nếu diễn tập sau khi chốt chính sách, gợi ý T10/R09 còn hỏi lại Q1. Cần chốt thời điểm và trạng thái chính sách khi lập phiếu.

**Cập nhật 24/12/2026, đã triển khai xong, chờ kiểm độc lập.** OPEN có nghĩa là chưa đối chiếu theo phiếu này. Mốc ban đầu không phản ánh phần trăm mã đã viết. Điền theo từng dòng, lưu báo cáo cũ riêng khi mã thay đổi.

## Thông tin lần kiểm

| Trường | Giá trị |
|---|---|
| Ngày, phiên thực hiện và thư mục bằng chứng | 24/12/2026, một phiên Claude Code cùng các agent phụ. [bang-chung/v102](bang-chung/v102) |
| Nhánh, HEAD và dấu mã thực tế, gồm thay đổi chưa commit | `development/law-module`, HEAD `7eeaa3a`, **mọi thay đổi v10.2 chưa commit**. v10 `1fbeba19226701bbedb4398ae8adc803e074e880b0ddfe6ac2b399884042b8c4`, lawkg `7d1a581a195d9d08b993745d15e070ed31b69587351550aab36f0425a16dfbbb` |
| Phiên bản môi trường, thư viện, nguồn luật, dữ liệu, mô hình, chính sách và phiếu duyệt | Python 3.11.9, numpy 2.4.6, pandas 3.1.0, pymupdf 2.1, pytest 9.2.0, ruff 0.17.4. Dấu của các tệp luật: mục B7 của [legal_kg](bang-chung/v102/legal_kg/README.md). Dữ liệu: 125 hồ sơ dev của BPIC 2017. Không gọi mô hình nào. Chính sách gốc `loan_policy_2008_48.json` không đổi. **Chưa phiếu nào được duyệt**: 0 quy tắc từ luật, 0 trong 6 câu chính sách, bảng quyền trường chưa duyệt (lúc đo). Sau bàn giao, chủ dự án đã chốt cả 6 câu, xem ghi chú đầu tệp |
| Phiên bản đối chứng v9.0 và Kiên Quang | v90 `d7ac7623a9dc7bf54ca6bfe5cf094f67224f4a3c0fd1ec9e404a72d70a044194`. Kiên Quang: commit `1310a41`, bốn tệp có dấu SHA-256 trong `research/compare_github/upstream.py` |
| Phạm vi được chạy, phần giả lập, dữ liệu loại trừ | Văn bản luật công khai và 125 hồ sơ dev, ngoại tuyến. **Giả lập:** lỗi cài vào log, mọi câu trả lời chính sách và chứng từ, người được chuyển việc, người duyệt trong diễn tập, đơn vị chi phí. **Không đụng tới:** D4, External, lượt 3.000 hồ sơ, BPIC đầy đủ, API trả phí |

**Cách ghi.** OPEN → DOING → READY → VERIFIED. Dùng BLOCKED nếu thiếu điều kiện, ghi rõ lý do và ai cung cấp. Thiếu xác minh độc lập thì giữ READY. Chỉ phiên kiểm độc lập được ghi VERIFIED kèm dấu mã, kết quả và tệp biên bản. Nếu phát hiện lỗi, mở lại dòng liên quan và ghi phản ví dụ. Có thể dùng chung một tệp bằng chứng cho nhiều dòng khi có mục riêng cho từng mã.

## Hạng mục kỹ thuật

### [01 · Hoàn thành Legal KG và nối vào giao diện hồ sơ](GIAO_VIEC_V102.md#viec-01) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| K1 | Loại quy phạm và toán tử | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| K2 | Căn cứ của từng trường ngữ nghĩa | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| K3 | Dải và danh sách điểm | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| K4 | Cạnh dẫn chiếu nhất quán | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| K5 | Trích dẫn đúng gói đã cấp | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| K6 | Định danh theo nguồn và phiên bản | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| K7 | Quyền, điều cấm và thời hạn | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B1 | Bộ đọc văn bản | READY | Ba định dạng. 15/15 ca trên sản phẩm; năm đơn vị khác bản gốc có chủ ý ở dấu chú thích và khoảng trắng. Bản thử PDF gốc: 13/13 trên mã v10.1, 6/13 trên mã nay vì gọi hàm nội bộ đã đổi: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B2 | Cấu trúc và nguồn gốc | READY | Khớp mốc của phiếu: 32 tiêu đề, 79 khoản, 3 phụ lục, 92 đơn vị có chữ, 127 vị trí điểm: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B3 | Quan hệ pháp lý | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B4 | Duyệt và vô hiệu hóa đúng phạm vi | READY | Mã, kiểm thử, giới hạn theo từng mã: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B5 | Truy xuất có đối chứng | READY | Đồ thị và bảng SQL cho cùng kết quả; gói chọn lọc không giúp tìm thêm khoản chính; đo trên mẫu đã dùng để sửa bộ đọc: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B6 | Đầu vào mới làm đổi hành động | READY | 8/8 ca, tệp luật thật, thư mục trống: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| B7 | Chuyển nguồn và phiên bản | READY | Ba văn bản khác và một bản hợp nhất, bảng nguồn và bước viết tay: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| C1 | Chất lượng trích xuất | READY | 50 quy phạm chưa gán nhãn trước đó, lấy từ văn bản **đã dùng để sửa bộ đọc dẫn chiếu**: chủ thể 34/50, tình thái 41/50, loại 45/50. Quy phạm thứ tự chỉ tìm ra 1/4, cửa sổ thời gian 0/2: giới hạn thật của bộ đọc theo mẫu câu. Nhãn do một mô hình gán: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| C2 | Đo truy xuất cả câu khóa rỗng | READY | KG 21/32, F1 0,534. BM25 với tiêu đề tốt hơn: 24/32, F1 0,632. Mọi cách đều trả lời 15/15 câu khóa rỗng: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| C3 | Giao thức nhãn độc lập | READY | Giao thức đã viết. Chưa có người gán nhãn thật: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |
| I1 | Từ nguồn luật đến hành động | READY | 8/8 ca từ tệp luật thật tới hành động. Hồ sơ tổng hợp, duyệt giả lập, bảng nối viết tay: [legal_kg](bang-chung/v102/legal_kg/README.md) | — |

### [02 · Sửa 5 nhóm lỗi đã tái hiện](GIAO_VIEC_V102.md#viec-02) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| H1 | Ngăn lẫn hồ sơ | READY | 14/14 ca độc lập đạt, trước sửa 4/14: [h1_h5](bang-chung/v102/h1_h5/README.md) | — |
| H2 | Kích hoạt đồng thời | READY | 14/14 ca độc lập đạt, trước sửa 4/14: [h1_h5](bang-chung/v102/h1_h5/README.md) | — |
| H3 | Ngoại lệ theo đúng offer | READY | 14/14 ca độc lập đạt, trước sửa 4/14: [h1_h5](bang-chung/v102/h1_h5/README.md) | — |
| H4 | Kiểu và giá trị số | READY | 14/14 ca độc lập đạt, trước sửa 4/14: [h1_h5](bang-chung/v102/h1_h5/README.md) | — |
| H5 | Gộp chứng từ, giữ đủ nội dung | READY | 14/14 ca độc lập đạt, trước sửa 4/14: [h1_h5](bang-chung/v102/h1_h5/README.md) | — |

### [03 · Thống nhất kiểm tra chất lượng bằng chứng](GIAO_VIEC_V102.md#viec-03) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| D1 | Kiểm tra trước suy luận | READY | Một bộ kiểm cho CLI, gọi trực tiếp, phiên và lô; hai hồ sơ trùng OfferID; nhập ngoài dev: [ho_so](bang-chung/v102/ho_so/README.md) | — |
| D2 | Đủ căn cứ, độ tin cậy và giải thích | READY | Bốn trạng thái tách riêng, `--explain`. Cả 22 kiểm soát nêu quy tắc, phiên bản và lý do; căn cứ theo từng sự kiện chỉ có khi bộ máy v10 đọc được quy tắc, chỗ khác ghi rõ là chưa đầy đủ: [ho_so](bang-chung/v102/ho_so/README.md) | — |

### [04 · Xử lý các cách diễn giải loại trừ nhau](GIAO_VIEC_V102.md#viec-04) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| D3 | Ràng buộc lựa chọn và thu hồi | READY | Chỉ chạy khi chọn đúng một cách nối; cách cũ giữ làm đối chứng: [ho_so](bang-chung/v102/ho_so/README.md) | — |

### [05 · Phân quyền theo từng thuộc tính](GIAO_VIEC_V102.md#viec-05) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| PQ1 | Quyền sử dụng và tiết lộ | READY | Bảng quyền theo trường, ba quyền tách riêng; chưa xác thực danh tính: [ho_so](bang-chung/v102/ho_so/README.md) | — |
| PQ2 | Không suy lộ thông tin | READY | Ba giá trị bị che cho đầu ra giống hệt qua lệnh thật; đã tìm và sửa một chỗ rò qua thứ tự việc: [ho_so](bang-chung/v102/ho_so/README.md), [ket_qua](bang-chung/v102/giao_dien/ket_qua.json) | — |
| I2 | Kiểm tra qua giao diện người duyệt | READY | Đúng quyền, thiếu quyền, sai mục đích, thu hồi giữa hai lệnh, cấp lại, qua lệnh thật, chính sách giả lập: [ket_qua](bang-chung/v102/giao_dien/ket_qua.json). Chưa có lệnh nào chạy phiên hỏi đáp, nên thu hồi giữa phiên chỉ thử qua hàm: `v10/tests/test_session.py` | — |

### [06 · Chọn hành động tiếp theo và kiểm chứng lại](GIAO_VIEC_V102.md#viec-06) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| HD1 | Ứng viên hợp lệ trước khi xếp hạng | READY | [ho_so](bang-chung/v102/ho_so/README.md) | — |
| HD2 | Lợi ích và chi phí | READY | Chi phí là đơn vị giả định, lợi ích không phải xác suất: [ho_so](bang-chung/v102/ho_so/README.md). Đổi bốn cấu hình chi phí thì thứ tự các cách không đổi, và khoảng hơn "nhiều nghĩa vụ nhất" không quá 0,03; chưa đo độ nhạy cho người bị giới hạn quyền: [hd5](bang-chung/v102/hd5/README.md) | — |
| HD3 | Dùng chung đúng phạm vi | READY | Giả lập: 119 hồ sơ chờ một câu. Dev thật có 6 câu khác nhau: [ho_so](bang-chung/v102/ho_so/README.md), [i3](bang-chung/v102/i3/README.md) | — |
| HD4 | Vòng phản hồi và điều kiện dừng | READY | Vòng hỏi, kiểm lại và năm lý do dừng; phiên lưu được chi phí, điểm, việc đã xét, kết quả và phần còn mở (`session.save`), không chứa dấu băm hay mã offer. Kết quả do người được chuyển trả về chưa tự nhập lại: việc đó ở trạng thái chờ: [ho_so](bang-chung/v102/ho_so/README.md) | — |
| HD5 | Đối chứng và tác dụng thực tế trên dev | READY | Đã đo đủ trên mã đóng băng, trả lời giả lập. Người xem được mọi phần: hơn bộ chọn hiện tại ở ngân sách 2, 4 và 8, gần như không hơn "nhiều nghĩa vụ nhất". **Bất lợi:** người bị giới hạn quyền thì kém bộ chọn hiện tại 0,08–0,11 ở ngân sách 4 và 8: [hd5](bang-chung/v102/hd5/README.md) | — |
| I3 | Số việc ở lượt đầu và khi dừng | READY | Lượt đầu: 0 quy tắc từ luật được duyệt, 80 việc riêng, 6 câu chính sách, 121/125 hồ sơ còn mở. Khi dừng mà không ai trả lời: vẫn 121. Quy tắc thay thế tách khỏi nghĩa vụ đồng thời: [i3](bang-chung/v102/i3/README.md) | — |

### [07 · Đo lợi ích riêng của KG so với bảng quan hệ](GIAO_VIEC_V102.md#viec-07) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| KG1 | Phía luật và tham chiếu chéo | READY | Đồ thị = bảng ở mọi câu. Quan hệ giúp câu dài cách một bước (F1 0,503 lên 0,657), làm kém câu ngắn không cần liên kết (0,400 xuống 0,303), không thấy lợi ở nhóm hai bước trở lên (3 câu): [kg](bang-chung/v102/kg/README.md) | — |
| KG2 | Phía hồ sơ và bằng chứng | READY | R07: đồ thị = bảng ở 750/750 lượt nhìn. Thí nghiệm riêng, v10 không lấy kết luận từ đồ thị: [kg](bang-chung/v102/kg/README.md) | — |

### [08 · So sánh đầu cuối với Kiên Quang](GIAO_VIEC_V102.md#viec-08) · P0

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| SS1 | Bộ chuyển đổi và giao thức chung | READY | [ss](bang-chung/v102/ss/README.md) | — |
| SS2 | Ba điều kiện so sánh tách biệt | READY | Ba chế độ có lệnh riêng. Hai chế độ từ văn bản chưa có số, cần mô hình thật, chờ chủ dự án ở E2E: [ss](bang-chung/v102/ss/README.md) | — |
| SS3 | Đầu ra, chi phí và kiểm tra mẫu số | READY | Chế độ cùng quy tắc có số trên mã đóng băng, gồm log sạch và hai kiểu lỗi: [ss](bang-chung/v102/ss/README.md). Kết quả bất lợi có ghi: trên log sạch F1 của kienquang cùng quy ước R12 cao hơn v10.2. Hai chế độ từ văn bản cần mô hình thật nên chưa có số, chờ E2E | — |

### [09 · Nhận hồ sơ bên ngoài tập dev](GIAO_VIEC_V102.md#viec-09) · P1

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| CLI1 | Nhập mới và cách ly dữ liệu | READY | Lược đồ, lệnh, thông báo lỗi, thư mục trống, không đọc dev: [ho_so](bang-chung/v102/ho_so/README.md), [ket_qua](bang-chung/v102/giao_dien/ket_qua.json) | — |

### [10 · Chuẩn bị thử nghiệm người duyệt thật](GIAO_VIEC_V102.md#viec-10) · P1

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| ND1 | Bộ phiếu, chấm điểm và diễn tập | READY | Gợi ý từ bộ chọn v10.2, diễn tập bằng người bịa; chưa có người thật: [nguoi_duyet](bang-chung/v102/nguoi_duyet/README.md) | — |

### Hồi quy và bàn giao

| Mã | Hạng mục | Trạng thái | Bằng chứng hoặc lý do chặn | Kiểm độc lập |
|---|---|---|---|---|
| R1 | Hồi quy, CLI, lệnh thật, dấu mã và ca bị bỏ qua | READY | Mọi bộ thử của dự án đạt, không ca bỏ qua, dấu mã trước và sau bằng nhau. Hai lệnh thoát mã 1 có nêu lý do: `kiem_ban_thu.py` (7 trượt, gắn với hàm nội bộ v10.1) và `check_v10.py` (bảng cũ). Phần G01 của `sau_sua.py` không chạy tới được: [hoi_quy](bang-chung/v102/hoi_quy/README.md) | — |
| R2 | Hướng dẫn tái hiện, giới hạn, lệnh riêng cho chủ dự án | READY | Bằng chứng theo từng mục trong [bang-chung/v102](bang-chung/v102); hướng dẫn riêng cho bốn lượt của chủ dự án: [hướng dẫn](bang-chung/v102/HUONG_DAN_CHU_DU_AN.md) | — |

## Mẫu bằng chứng cho mỗi mã

Sao chép mẫu vào báo cáo trong `bang-chung/v102/<lan-kiem>/`, dán đường dẫn tương đối vào dòng tương ứng. Giữ dấu mã và đầu vào của từng lần chạy.

| Nội dung | Điền kết quả |
|---|---|
| Mã, yêu cầu, mốc trước sửa, nguyên nhân | — |
| Tệp, hàm, đường gọi và thay đổi thực tế | — |
| Dấu mã, nguồn, điều kiện quyền và dữ liệu thử | — |
| Lệnh từ gốc repo, thư mục đầu ra và mã thoát | — |
| Kỳ vọng và thực tế, đối chứng, ca đúng, sai, thiếu dữ kiện | — |
| Kết quả sau sửa, tử số, mẫu số và sai khác nếu có | — |
| Giới hạn, việc bị chặn, ảnh hưởng tới kết luận và bước còn lại | — |

## Phép đo thật do chủ dự án tổ chức

Ghi hướng dẫn và điều kiện chạy cho từng hàng. Trạng thái chuẩn bị kỹ thuật tách khỏi kết quả thật. Giữ “Chờ chủ dự án” tới khi nhận dữ liệu chạy thật có nguồn gốc rõ ràng. Nếu không thể so sánh được, nêu lý do. Không dùng các dòng này để tự cấp phép chạy.

| Mã | Phạm vi | Điều kiện và lệnh đã chuẩn bị | Kết quả thật |
|---|---|---|---|
| E08 | So sánh có và không có LLM thật | Đủ lệnh; bản chạy thử ngoại tuyến đã chạy. Cần khóa API: [hướng dẫn](bang-chung/v102/HUONG_DAN_CHU_DU_AN.md) | Chờ chủ dự án |
| E2E | Đối chiếu đầu cuối với Kiên Quang theo từng chế độ khả thi | **Đủ một phần.** Phía ta có lệnh; phía kia phải chạy bộ sinh từ repo của họ. Bộ đổi của ta không sinh được điều kiện trên trường, nên 7/22 mục sẽ tính sai cho ta: [hướng dẫn](bang-chung/v102/HUONG_DAN_CHU_DU_AN.md) | Chờ chủ dự án |
| EBPIC | Chạy BPIC chính thức trên phạm vi đã chốt | **Chưa đủ.** Chủ dự án phải chốt và khóa danh sách hồ sơ trước; bộ đo cho phạm vi đó chưa viết: [hướng dẫn](bang-chung/v102/HUONG_DAN_CHU_DU_AN.md) | Chờ chủ dự án |
| E10H | Đánh giá với người duyệt thật | Phiếu, cách chia nhóm và lệnh chấm đã diễn tập bằng người bịa. Cần người thật: [nguoi_duyet](bang-chung/v102/nguoi_duyet/README.md) | Chờ chủ dự án |

## Kết luận cần điền

- **Bàn giao kỹ thuật** — đủ điều kiện để kiểm độc lập. 44/44 mã ở READY, không mã nào BLOCKED, **chưa mã nào VERIFIED**. READY nghĩa là đã làm và có bằng chứng, không có nghĩa là kết quả tốt.
- **Phạm vi đủ điều kiện thực nghiệm** — chỉ xét sau kiểm độc lập. E08: đủ lệnh, chờ khóa API. E2E: đủ một phần, phía Kiên Quang phải chạy bộ sinh từ repo của họ. EBPIC: chưa đủ, chờ chốt danh sách hồ sơ rồi mới viết bộ đo. E10H: đủ phiếu, chờ người thật.
- **Kết quả bất lợi và giới hạn**
  - Chưa có câu trả lời chính sách thì v10.2 gần như không nêu vi phạm nào: recall 0 trên log sạch, 0,008 và 0,017 trên log có lỗi (đã sửa phép đo).
  - Khi giả lập đã trả lời, v10.2 bằng đúng v9.0. Không được nói v10.2 phán chính xác hơn v9.0.
  - Trên log sạch, Kiên Quang cùng quy ước R12 có F1 cao hơn (0,973 so với 0,959, đã sửa phép đo). Ở kiểu mất cả cụm, recall của họ cao hơn và khoảng 95% của F1 chồng lên nhau. Nhãn theo cách hiểu của ta, có lợi cho ta.
  - Bộ chọn có chi phí gần như không hơn cách "nhiều nghĩa vụ nhất", và kém bộ chọn hiện tại khi người dùng bị giới hạn quyền.
  - Đồ thị bằng bảng quan hệ ở mọi phép đo.
  - Trích quy phạm từ luật còn yếu ở mẫu chấm mù cuối: thứ tự 1/4, cửa sổ thời gian 0/2. Đó là đúng hai loại sinh được quy tắc kiểm.
  - Nhãn luật do một mô hình đọc một lần. Mọi trả lời, chi phí và lỗi trong log là giả lập. Dev đã được xem nhiều lần. Chưa có người thật nào tham gia.
  - Sản phẩm chưa có lệnh chạy phiên tương tác; kết quả từ người được chuyển việc chưa tự nhập lại; danh tính tin theo `--person`; tệp nháp, phiếu và luật chỉ được kiểm cấu trúc lớp ngoài.
- **Việc còn cần chủ dự án** — mở phiên kiểm độc lập; duyệt bảng quyền trường (sáu câu chính sách đã chốt); duyệt hoặc từ chối quy tắc từ luật; chốt phạm vi EBPIC; chạy E08, E2E; mời người cho E10H; quyết định commit.
