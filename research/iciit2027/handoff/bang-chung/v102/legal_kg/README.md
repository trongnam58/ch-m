# Mục 01 · Legal KG và tích hợp

Người đọc: phiên kiểm độc lập và chủ dự án. Mọi đường dẫn lệnh tính từ gốc repo. Dấu mã của lần đo cuối: [dau_ma.json](dau_ma.json).

`LAW` là thư mục chứa các tệp luật tải từ Văn phòng Xuất bản EU. `LAW2` là thư mục đầu ra của `python -m v10 read <tệp> --law LAW2/<tên tệp>` cho từng tệp. Tệp luật không nằm trong repo; dấu SHA-256 ở mục B7.

    python -B -X utf8 -m pytest -q -p no:cacheprovider lawkg/tests v10/tests/test_lawcheck.py v10/tests/test_import_flow.py v10/tests/test_deadlines.py v10/tests/test_passages.py v10/tests/test_evidence.py
    python -B -X utf8 -m pytest -q -p no:cacheprovider research/iciit2027/handoff/bang-chung/kiem_kg_luat/ca_nghiem_thu.py
    python -B -X utf8 -m pytest -q -p no:cacheprovider research/iciit2027/handoff/bang-chung/kiem_kg_luat/kiem_ban_thu.py
    LAW_FILES=LAW python -B -X utf8 -m pytest -q -s -p no:cacheprovider research/iciit2027/handoff/bang-chung/v102/luong_that/luong_that.py

Mã trước v10.2 có dấu v10 `8fe272c1f961`. Nguyên nhân của từng lỗi K1–K7 nằm trong [báo cáo ĐL02](../../kiem_kg_luat/README.md).

## K1–K7

| Mã | Mốc và nguyên nhân | Chỗ sửa | Kiểm thử giữ lỗi không quay lại | Giới hạn |
|---|---|---|---|---|
| K1 | Câu cấm X trước Y gây `KeyError`, vì mỗi bước tự liệt kê loại quy phạm riêng | `lawkg/capability.py` là bảng duy nhất, `rules.refusal` và `study.draft` đọc từ đó | `lawkg/tests/test_norm_checks.py`: bốn dạng, đảo phủ định, mọi loại không hỗ trợ đều có lý do; `v10/tests/test_deadlines.py`: điều cấm không sinh việc đi làm điều bị cấm | Ba toán tử. Dạng khác được giữ trong `waiting.json` kèm lý do |
| K2 | Art8(1) nhận chủ thể không có trong khoản và danh từ làm hành động | `lawkg/grounds.py` ghi vị trí của từng trường, `faults` để từ chối, `doubts` để hỏi người duyệt | `test_where_each_field_stands`, `test_a_passive_without_an_actor_is_open_and_not_refused`, `lawkg/tests/test_mutants.py` (câu "Member States shall ensure / require / prohibit") | Xem C1: vẫn có trường sai, phần lớn được nêu cho người duyệt |
| K3 | Dải và danh sách điểm bị mở thành toàn khoản | `lawkg/citations.py` | `lawkg/tests/test_citations.py`: Art2(3) 3 điểm, Art2(5) 9 điểm, Art2(6) 11 điểm, giữ lựa chọn quốc gia | Xem điểm F1 cấp điểm ở C1 |
| K4 | Truy xuất, đồ thị và phiếu dùng ba tập cạnh | `lawkg/effects.py`, `lawkg/relations.py`, `v10/references.py` đọc cùng một danh sách | `test_search_graph_and_form_read_one_list`, `test_each_sentence_of_a_paragraph_keeps_its_own_effect`; 12 cặp: [K4_12_cap.md](../K4_12_cap.md) | Lý do của 12 cặp do Claude đọc, không phải luật sư |
| K5 | Trích dẫn được đối chiếu với toàn khoản thay vì đoạn đã gửi | `v10/passages.py`, `find.choose` | `v10/tests/test_passages.py`: từ cuối Art5(1) được gửi; trích từ đoạn chưa gửi bị từ chối; trích bắc qua hai đoạn bị từ chối | Không gọi mô hình thật trong lần này |
| K6 | Art8(99) rút gọn thành Art8 | `lawkg/document.py`, `lawkg/citations.py` | `test_the_exact_place_and_never_the_one_around_it`, `test_an_inserted_paragraph_keeps_its_letter`, `test_the_edition_is_part_of_the_name` | Số câu chỉ có trong mã quy phạm `.N` |
| K7 | Quyền có thời hạn bị đọc thành nghĩa vụ | `lawkg/capability.py`, `v10/rules.py` (`within`, `calendar`, `open_end`, `ban`) | `test_a_duty_to_repay_is_not_the_right_to_withdraw`; `v10/tests/test_deadlines.py`: trước, đúng, sau hạn, thiếu mốc, nhiều mốc, tháng theo lịch | Ngày làm việc không hỗ trợ và bị từ chối có lý do |

Ca gốc `ca_nghiem_thu.py` giữ nguyên. Kết quả: [ca_nghiem_thu.txt](ca_nghiem_thu.txt).

## B1–B7

- **B1.** Bộ đọc ở `lawkg/readers/` cho FORMEX, XHTML và PDF, chung một mô hình tài liệu. `pdf_to_candidate.py` được dùng làm xuất phát điểm. 13 ca của nó đạt 13/13 trên mã v10.1 ([kết quả](kiem_ban_thu_ma_v101.txt)) và **6/13 trên mã hiện tại** ([kết quả](kiem_ban_thu_ma_v102.txt)): bản thử gọi hàm nội bộ `references.citations`, mà vị trí hàm này trả về nay gồm cả danh sách điểm. Các đòi hỏi tương ứng, cùng PDF, cùng đáp án, chạy trên bộ đọc của sản phẩm đạt 15/15 ([mã](kiem_ban_thu_tren_san_pham.py), [đầu ra](kiem_ban_thu_tren_san_pham.txt)). Bản 12 ca trước đó **yếu hơn** bản gốc; viết lại cho đủ thì lộ hai lỗi thật của bộ đọc PDF: mất chỉ số trong công thức ở Phụ lục I và mất dấu chấm của "I.", "II." ([trước sửa](bo_sung/doc_pdf_truoc.txt), [sau sửa](bo_sung/doc_pdf_sau.txt)). **Một chỗ không trùng từng chữ với bản gốc, có chủ ý:** năm đơn vị khác bản cũ, vì sản phẩm bỏ ba dấu chú thích "(1)" và khoảng trắng xuống dòng trong "2006/ 48/EC". Ca thử khóa đúng những chỗ bỏ này và so 127 vị trí điểm sau khi bỏ như nhau. Tệp có dấu lạ bị từ chối, trừ khi người nhập khai `--sha256`. Tệp không phải văn bản luật và XML có thực thể ngoài bị từ chối.
- **B2.** `python -m v10 read` ghi `law.json` (chữ, vị trí nguồn, nội dung kế thừa, phần chưa phân giải). `propose` ghi phiếu và đồ thị ứng viên.
- **B3.** Loại quan hệ ở `lawkg/effects.py`. TULIT và LexRef đã chạy ngoại tuyến, không đưa vào dự án: [thu_vien](../thu_vien/README.md).
- **B4.** Dấu phê duyệt gắn với chữ của khoản, định nghĩa, khoản nó dựa vào và ngoại lệ (`study.law_mark`). Đổi một từ phủ định chỉ làm mất phê duyệt của quy tắc đó: `v10/tests/test_import_flow.py`.
- **B5.** (đo trên các mẫu **đã dùng để sửa bộ đọc**, không phải dữ liệu chưa thấy) [do_can_cu.json](../do_can_cu.json), [do_truy_xuat.json](../do_truy_xuat.json). Bảng SQL cùng quan hệ cho cùng gói. **Đồ thị không hơn bảng.** Gói chọn lọc tìm thêm định nghĩa và ngoại lệ, không tìm thêm khoản chính.
- **B6, I1.** [ket_qua.txt](../luong_that/ket_qua.txt), 8/8 ca đạt, tệp luật thật, hồ sơ tổng hợp, phê duyệt giả lập trong thư mục tạm: 2008/48 Art5(1) tới R07, Art8(1), bản 2019, và 2014/17 Art18(1) (quy phạm không có trong danh mục cũ).
- **B7.** Bảng dưới.

| CELEX, ngôn ngữ, ngày | Định dạng, 8 ký tự đầu của SHA-256 | Phạm vi và lỗi đã gặp | Bước viết tay |
|---|---|---|---|
| 32008L0048, en, 2008-05-22 | FORMEX `bbd45597`, XHTML `9ea51b12`, PDF `ffbfc40c` | Toàn văn | Bảng nối sự kiện với hoạt động |
| 02008L0048-20190726, en, 2019-07-26 | FORMEX `4b6a1255`, XHTML `b4a950d8` | Toàn văn. Art25 đã bãi bỏ, bị bỏ có báo. Art5(1) bản này không tự thay R07 | Như trên |
| 32014L0017, en, 2014-02-28 | FORMEX `418ccef5`, XHTML `35ad8928`, PDF `2db57064` | Toàn văn | Như trên |
| 32023L2225, en, 2023-10-30 | FORMEX `fb363e9e`, XHTML `8039387c` | Toàn văn. Tệp PDF tải về là trang lỗi 404, bị từ chối | Chưa nối |
| 32011L0083, en, 2011-11-22 | FORMEX `1a038e45`, XHTML `6e9c0ddd` | Toàn văn. Dấu do người nhập khai, chưa ở danh mục | Chưa nối |

Bảng nối ở [bang_noi.json](../luong_that/bang_noi.json) do Claude viết tay. Chưa có văn bản nào ngoài tiếng Anh, ngoài EU.

## C1 · Chất lượng trích xuất

Nhãn ngữ nghĩa và dẫn chiếu do **một mô hình, một lượt, gán mù** với đầu ra. Không có luật sư, không có người gán thứ hai.

| Phép đo | Kết quả |
|---|---|
| Khoản và điểm có chữ, đếm bằng thẻ, không qua bộ đọc | 100% ở 2008/48 (89, 132), 2014/17 (173, 167), 2023/2225 (184, 270), 2011/83 (86, 99). Bản 2019: 94/96 khoản, hai khoản thiếu là Art25 đã bãi bỏ. [do_cau_truc.json](../do_cau_truc.json). Khớp mốc của phiếu: 89 điều và khoản có chữ cộng 3 phụ lục là 92; 127 điểm cấp một cộng 5 tiểu điểm là 132; 32 tiêu đề, 79 khoản |
| Đích dẫn chiếu, F1 cấp khoản | 0,972; 0,943; 0,959 trên ba mẫu |
| Đích dẫn chiếu, F1 cấp điểm | 0,924; 0,874; 0,957 |
| Loại quan hệ đúng | 133/213; 195/235; 100/122 |
| Ngoại trừ tìm thấy | 22/46; 97/106; **5/16** |

Dẫn chiếu: [cham_dan_chieu.json](../cham_dan_chieu.json).

Từng trường ngữ nghĩa, 50 quy phạm mỗi mẫu:

| Trường | Mẫu 4, 2011/83, trước sửa | Mẫu 5, 2023/2225, quy phạm chưa gán nhãn | Mẫu 4 và 5 sau sửa, đã thấy |
|---|---|---|---|
| Chủ thể | 42/50 | **34/50** | 42/50; 41/50 |
| Tình thái | 31/50 | **41/50** | 46/50; 43/50 |
| Loại quy phạm | 45/50 | **45/50** | 46/50; 45/50 |
| Tìm ra quy phạm thứ tự | 3/4 | **1/4** | 3/4; **1/4** |
| Tìm ra quy phạm cửa sổ thời gian | 3/4 | **0/2** | 3/4; 0/2 |
| Số ngày của thời hạn | 4/4 | 2/2 | 4/4; 2/2 |
| Câu có điều kiện: ghi thành điều kiện | 16/29 | 11/26 | 16/29; 12/26 |
| Câu có điều kiện: ghi hoặc nêu cho người duyệt | 26/29 | 26/26 | 26/29; 26/26 |
| Sai mà không có cảnh báo | 4 | **6** | 1; 1 |

Cột giữa ([cham_quy_pham.json](../cham_quy_pham.json)) là số để trích dẫn. Cột cuối ([cham_quy_pham_sau_sua.json](../cham_quy_pham_sau_sua.json)) chỉ cho biết các bản sửa làm gì với câu đã thấy. Hai mẫu thuộc hai văn bản và mẫu 4 cố ý lấy mọi quy phạm thứ tự, nên không so trực tiếp hai cột đầu.

**Mẫu 5 không phải văn bản mới.** 2023/2225 đã được dùng để sửa bộ đọc **dẫn chiếu** (mẫu câu 1 và 2). Chỉ 50 quy phạm này là chưa được gán nhãn và chưa được dùng để sửa bộ đọc **ngữ nghĩa** khi đo cột giữa. Không gọi đây là kiểm trên văn bản chưa thấy.

**Kết quả bất lợi.** Ở mẫu 5, bộ đọc gần như không tìm ra quy phạm thứ tự và cửa sổ thời gian, tức là đúng hai loại sinh được quy tắc kiểm. Các bản sửa sau đó từng làm thứ tự tụt từ 1/4 xuống 0/4 ([lần đó](../truoc_bo_sung/cham_quy_pham_sau_sua.json)). Thêm cách đọc câu "Member States shall require that …" thì trở lại 1/4 ([đỏ](bo_sung/cau_yeu_cau_truoc.txt), [xanh](bo_sung/cau_yeu_cau_sau.txt)); chưa hơn lần đo đầu. Bộ đọc dựa trên một số mẫu câu cố định, nên đây là giới hạn của phương pháp chứ không chỉ là lỗi còn sót.

Đảo nghĩa: [do_dot_bien.json](../do_dot_bien.json). Thay đổi lọt qua mà không bị từ chối cũng không được nêu giảm từ 551/7.465 ([lần đầu](../do_dot_bien_lan_dau.json)) xuống 16/7.282. Số thay đổi khác nhau giữa các lần vì bản nháp gốc đã khác. Phần lớn thay đổi "được nêu cho người duyệt", chưa phải tự phát hiện.

Bản nháp có điểm cần người duyệt: 35/50 ở mẫu 5 (37/50 trên mã hiện tại). **Module chưa thay được người đọc luật.**

## C2 · Truy xuất cả câu khóa rỗng

[do_truy_xuat.json](../do_truy_xuat.json), 5 khoản mỗi câu.

| Chữ dùng để tìm | Cách | Đủ đáp án /32 | F1 trên 32 | F1 trên 47 |
|---|---|---|---|---|
| Tiêu đề | BM25 | 24 | 0,632 | 0,480 |
| Tiêu đề | KG | 24 | 0,583 | 0,447 |
| Tiêu đề và đoạn đầu | BM25 | 18 | 0,445 | 0,342 |
| Tiêu đề và đoạn đầu | KG | 21 | 0,534 | 0,410 |
| Tiêu đề và đoạn đầu | KG nối mọi khoản con | 21 | 0,502 | 0,385 |

Khớp mốc cũ 21/32, 0,534 và 0,502. Mọi cách đều trả lời 15/15 câu không có đáp án: tìm theo từ không biết khi nào nên im lặng. Với tiêu đề, BM25 hơn KG.

## C3 · Giao thức nhãn

[C3_giao_thuc_nhan.md](../C3_giao_thuc_nhan.md). Chưa có người gán nhãn thật.

## Việc còn lại ngoài khả năng của phiên này

Nhãn của người có chuyên môn luật; gọi mô hình thật để soạn quy phạm (chủ dự án chạy).

## Các lần đo

Cấu trúc, gói căn cứ, đảo nghĩa, truy xuất và cột "sau sửa" của C1 đo lại ngày 24/12/2026 trên mã `1fbeba19…` ([dau_ma.json](dau_ma.json)); cột giữa của C1 và phép đo dẫn chiếu chấm trên đầu ra đã khóa trước khi gán nhãn, nên giữ nguyên. Kết quả trước đợt bổ sung nằm ở [truoc_bo_sung](../truoc_bo_sung). Cấu trúc, truy xuất và gói căn cứ không đổi số nào; đảo nghĩa vẫn 16 thay đổi lọt.
