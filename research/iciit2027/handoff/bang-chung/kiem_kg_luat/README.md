# ĐL02 · Từ văn bản luật đến KG, ngày 24/12/2026

**Nên sửa đường đi của căn cứ trước khi tăng số lần gọi LLM.** Trong lần kiểm này, việc đọc bố cục của bản PDF gốc có thể tái lập được. Các sai lệch quan trọng xuất hiện khi chuyển từ một dẫn chiếu sang đúng điểm, đúng chủ thể, đúng điều kiện và đúng loại quy tắc. Không dùng bản thử này để kết luận tuân thủ.

Mã v10 khi đo là `8fe272c1f9616d146c44ddf732e48ff45c86815dc64ee166443eaeb6af77cdef` trong thư mục làm việc, HEAD `7eeaa3a`. Mã đã thay đổi từ vòng ĐL01. Chỉ thêm bộ nghiên cứu này, không thay lõi hay bảng nghiệm thu chung khi một phiên khác đang sửa. [Số liệu tổng hợp](ket_qua.json) đi kèm [mã đo](audit_kg.py).

## 1. Có ba công việc cần đánh giá riêng

| Công việc | Đã quan sát | Ý nghĩa |
|---|---|---|
| Tách cấu trúc văn bản | [lawkg/source.py](../../../../../lawkg/source.py#L21) nạp `loan_policy_2008_48.json` đã xử lý. Bộ dựng đồ thị cũ từng ở `src/kg/legal_graph_builder.py` trong lịch sử trước `3c4df76`. | Cần một lệnh nhập văn bản có thể tái tạo, ghi rõ phiên bản. |
| Trích xuất quy phạm | [study.cited](../../../../../v10/study.py#L256) chọn mặc định 13 đơn vị từ danh mục và sáu khoản tham chiếu. Nhánh truy vấn và nhánh chọn khoản tường minh có thể đi ngoài 13 đơn vị này. Bản nháp cục bộ của lawkg chỉ có 6 khoản. | 92 đơn vị có nội dung gồm cả 3 phụ lục. Không thể lấy 13/92 làm tỷ lệ nghĩa vụ kiểm được. |
| Kiểm hồ sơ | Liên kết giữa quy phạm và BPIC phải có bằng chứng về đúng chủ thể, dữ kiện, thứ tự và quyền truy cập. | Một quy phạm được đọc đúng vẫn có thể thiếu dữ liệu để đánh giá. Chưa đo thay đổi độ phủ hoặc độ chính xác trên BPIC. |

## 2. Các ca mới để bàn giao

Trên bản đang kiểm, **99 kiểm thử có sẵn của bốn tệp liên quan đều đạt**, 10 ca ĐL01 đạt. [12 ca bổ sung](ca_nghiem_thu.py) trượt trên cùng lượt rà soát. Các ca bổ sung được chọn vì nghi ngờ lỗi, không đại diện cho tần suất lỗi và không phải 12 lỗi sản xuất độc lập. Phân loại dưới đây là đề nghị của phiên kiểm tra.

| Ưu tiên | Nhóm và số ca | Quan sát có thể tái hiện | Cách xử lý và điều kiện đóng |
|---|---|---|---|
| P0 | K1 · 2 | Câu cấm giả lập X trước Y. [Bộ nối cũ](../../../../../lawkg/readings.py#L59) loại điều cấm nên [study.draft](../../../../../v10/study.py#L23) phát sinh `KeyError` do thiếu E1. Thử riêng [compile_norm](../../../../../v10/rules.py#L214) với liên kết giả lập thì X xảy ra trước Y lại cho `SATISFIED`. | Một bảng chung cho loại quy phạm, toán tử, chiều thời gian và khả năng hỗ trợ. Tạm từ chối có lý do cho tổ hợp chưa hỗ trợ. Kiểm hai vế đối lập và thiếu sự kiện trước khi cho phép biên dịch. Chưa có căn cứ kết luận hồ sơ thật bị đảo kết quả. |
| P0 | K2 · 2 | Biến đổi có kiểm soát câu Art8(1). Đổi người có nghĩa vụ thành bên trung gian không hề xuất hiện, hoặc đổi hành động thành cụm danh từ chỉ cơ sở dữ liệu. [Bộ kiểm](../../../../../lawkg/verify.py#L173) trả danh sách vấn đề rỗng ở cả hai ca. | Phải chỉ được đoạn nguồn của chủ thể, động từ và đối tượng. Cho phép `unstated` hoặc đồng tham chiếu có nguồn, yêu cầu duyệt khi chưa phân giải. Tách lỗi thiếu căn cứ khỏi lỗi cú pháp. Việc lọt bộ kiểm bản thảo chưa đồng nghĩa đã được người duyệt chấp nhận. |
| P0 | K3 · 2 | Art2(5) và Art2(6) chỉ liệt kê 9 và 11 điểm của Art10(2). [Bộ đọc](../../../../../v10/references.py#L127) làm rơi danh sách đứng trước tên điều nên không có nhãn áp dụng một phần tương ứng. | Giữ nguyên tập điểm, câu dẫn và yếu tố quyền lựa chọn của quốc gia. Trường hợp chưa biết điều kiện thực thi phải để mở. Đối chứng Art2(3) chỉ tới Art4(2)(a)–(c). |
| P0 | K4 · 2 | [Bộ đọc phụ thuộc](../../../../../v10/references.py#L275) bỏ cả Art6(3) vì một câu cuối chứa danh sách áp dụng. [Đồ thị xuất](../../../../../v10/study.py#L218) cũng thiếu Art6(1) tới Art2(5), Art2(6) dù bộ phân tích nhận ra. | Gắn loại quan hệ trên từng lần dẫn chiếu, phân biệt điều kiện đầu câu và phạm vi liệt kê. Một danh mục cạnh duy nhất dùng cho truy xuất, xuất KG và phiếu duyệt. |
| P0 | K5 · 1 | [find.choose](../../../../../v10/find.py#L118) gửi tối đa 2.500 ký tự mỗi đơn vị, kiểm trích dẫn trên toàn bộ đơn vị. Mô hình giả trả câu cuối Art5(1) không có trong đầu vào vẫn được chấp nhận. Có 8 đơn vị dài hơn giới hạn và 29 điểm cấp đầu bắt đầu ngoài đoạn đầu. | Chia theo điểm, giữ câu dẫn, bắt buộc mã đoạn và khoảng ký tự trong đúng gói đã gửi. Nếu cần câu khác thì truy xuất bổ sung. Đây là giới hạn bước chọn khoản, không phải mọi lệnh gọi LLM. |
| P1 | K6 · 2 | [node](../../../../../v10/references.py#L89) hạ Art8(99) thành Art8. Bộ đọc cũng không giữ 2a trong dẫn chiếu Art2(2a) giả lập để thử phiên bản khác. | Đích không tồn tại phải được đánh dấu chưa phân giải. Chỉ về điều cha khi chính văn dẫn cả điều. Dùng mã văn bản, phiên bản và đường dẫn có chữ. |
| P1 | K7 · 1 | [Bộ kiểm thời hạn](../../../../../lawkg/verify.py#L92) không biểu diễn được cách tính nghĩa vụ hoàn trả của Art14(3)(b) từ hành động gửi thông báo. Nó yêu cầu cách diễn đạt của quyền có thời hạn. | Phân biệt quyền Art14(1), nghĩa vụ Art14(3)(b), sự kiện bắt đầu và ngày lịch. Giữ điều kiện rút lui. Nếu thiếu dấu vết sau ký, chuyển sang yêu cầu chứng từ. Đây là yêu cầu mở rộng khả năng biểu diễn. |

Đối chiếu điểm và câu theo [văn bản gốc tiếng Anh trên EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A32008L0048). [Bản hợp nhất](https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=CELEX%3A02008L0048-20231230) có khoản 2a bổ sung trong Điều 2. Không tính việc thiếu 2a trong PDF năm 2008 là lỗi. Khi nghiên cứu hồ sơ theo thời điểm, cần chốt văn bản, thời điểm áp dụng và luật chuyển hóa quốc gia, tránh tự gán hiệu lực pháp lý cho log.

## 3. Bản thử từ PDF

[pdf_to_candidate.py](pdf_to_candidate.py) đọc trực tiếp PDF từ đối tượng Git `b32a643:datasets/directive_2008_48_EC.pdf`, xác minh SHA-256 trùng nguồn cũ. Có thể truyền `--pdf` nếu lịch sử Git bị rút gọn. Không nạp JSON cũ khi dựng. Có dùng bộ tách chuỗi dẫn chiếu của v10, nên hai bộ phân giải chưa độc lập. Mỗi điểm có chỉ dấu trang, khối và vị trí trong văn bản chuẩn hóa. ID có phạm vi trong tài liệu. Chỉ nhập bản nguồn có đúng dấu đã kiểm.

- Đọc 32 điều, 79 khoản đánh số, 3 phụ lục. Khớp 32 tiêu đề, 92 văn bản không rỗng sau chuẩn hóa khoảng trắng, 127 vị trí điểm với dữ liệu dự án. Đã tách 5 tiểu điểm của phần điều luật, 14 tên thuật ngữ và cấu trúc con của phụ lục I.
- KG thử gồm **300 nút, 625 cạnh** kể cả các nút kỹ thuật. Có 45 cạnh dẫn tới điểm trong phần điều luật, 1 cạnh đến điểm phụ lục, 2 dẫn chiếu chọn câu và 18 lần dẫn ngoài. Sáu đích từ Art25(2) được giữ thuộc quyết định bên ngoài.
- Có 6 danh sách giới hạn phạm vi được phát hiện qua mẫu từ ngữ. Một danh sách trong Art2(6) dùng cụm thay thế cho khoản trước và được gắn cờ chờ xử lý. Đây là số cờ phát hiện được, chưa đo số chỗ bỏ sót. 13 ca [kiểm tra bản thử](kiem_ban_thu.py) đạt.
- Bản thử chỉ định vị điểm, chưa xác định mọi biên kết thúc và nội dung kế thừa. Chưa đọc ngữ nghĩa biểu mẫu, công thức, văn bản được dẫn ngoài, lời nói đầu hay toàn bộ quy phạm. Chưa đồng bộ vào v10. Khớp với dữ liệu cũ chỉ cho thấy khả năng tái tạo, không chứng minh độ chính xác pháp lý độc lập.

## 4. Thử nghiệm truy xuất, giữ nguyên ngân sách top 5

Bộ phân tích tìm 197 cặp nguồn–đích nội bộ khác nhau. Đồ thị ứng viên của v10 giữ 185 cặp sau khi loại 4 cạnh ngoài khỏi 189 cạnh cũ. Có 12 cặp lệch, gồm cả dẫn chiếu phụ lục và các dải bao hàm chính điều cha. Phải phân loại từng cặp trước khi đưa vào suy luận.

Trong 64 cặp dẫn khác điều đến điều cha không có văn bản riêng, 59 cặp không có bất kỳ con nào của điều đích trong tập lân cận xếp hạng. [find._neighbours](../../../../../v10/find.py#L68) giao tập lân cận với các nút có văn bản. Điều này ảnh hưởng biến thể lan điểm KG. [find.rank](../../../../../v10/find.py#L87) vẫn xếp hạng bằng BM25. Lệnh chọn khoản bằng LLM sử dụng danh sách ban đầu của BM25, sau đó mới có bước đóng gói căn cứ.

| Dữ liệu truy vấn | Phương pháp | Đủ đáp án trên 32 câu | Micro-F1 trên 32 | Micro-F1 trên cả 47 |
|---|---|---:|---:|---:|
| Tiêu đề | BM25 | 24 | 0,632 | 0,480 |
| Tiêu đề | KG hiện tại | 24 | 0,583 | 0,447 |
| Tiêu đề | KG nối mọi khoản con | 24 | 0,583 | 0,447 |
| Tiêu đề và đoạn đầu | BM25 | 18 | 0,445 | 0,342 |
| Tiêu đề và đoạn đầu | KG hiện tại | 21 | 0,534 | 0,410 |
| Tiêu đề và đoạn đầu | KG nối mọi khoản con | 21 | 0,502 | 0,385 |

Ba cách này đều trả kết quả cho 15/15 câu có khóa rỗng. Khóa dựa trên bảng tương quan của chỉ thị, câu trống không nhất thiết không có nội dung liên quan. Đây là chẩn đoán trên dữ liệu đã xem, không có kiểm định thắng thua. Không chỉnh `SHARE` hay chọn ngưỡng theo kết quả. Phép đo thử thêm các cạnh con vào bộ xếp hạng cũ, chưa đo toàn bộ KG thử từ PDF.

**Hướng đáng kiểm chứng** là giữ khoản chính trong top 5, truy xuất riêng gói căn cứ gồm định nghĩa, điều kiện, ngoại lệ và điểm liên quan. Không cộng điểm đồng loạt cho mọi khoản con. Đo tỷ lệ đủ căn cứ, số điểm dư và chi phí đọc. So với SQL có cùng quan hệ và cùng ngân sách. [kg_control.py](../../../../../v10/kg_control.py#L78) dùng chính kết quả `limits` để tạo bảng SQL, [nhãn cũ](../../../../../v10/exceptions.json) do mô hình đã thấy kết quả tạo ra. Điểm 34/34 chỉ đánh giá cặp nguồn–đích trên sáu khoản, không đo đúng điểm, điều kiện, chiều ngoại lệ hay lợi ích riêng của đồ thị.

## 5. Triển khai theo thứ tự

1. **Chặn sai nghĩa.** Dùng chung ma trận khả năng từ trích xuất tới biên dịch. Chặn K1, ghi trạng thái `unsupported` thay vì sinh quy tắc. Giữ các ca hợp lệ về nghĩa vụ trước sự kiện. Kiểm K2 bằng thay một thành phần trên cùng trích dẫn, bao gồm đảo chủ thể, đổi hành động và thêm phủ định.
2. **Tạo một đồ thị cấu trúc có phiên bản.** Ưu tiên [FORMEX](https://op.europa.eu/en/web/eu-vocabularies/formex) từ [hướng dẫn lấy tài liệu EUR-Lex](https://eur-lex.europa.eu/content/tools/Retrieval_machine-readable_formats.pdf#page=3). Có thể thử [TULIT](https://github.com/AlessioNar/tulit/blob/main/tulit/parser/registry.py) cho XML/HTML, dùng PDF làm đường đối chiếu. Tách phiên bản ngay tại định danh. Lưu dấu nguồn cùng tọa độ tới chữ gốc. Bản thử hiện tại chỉ dùng PyMuPDF, chưa cài TULIT hay LexRef.
3. **Phân giải một lần.** Mỗi dẫn chiếu có đoạn nguồn, văn bản đích, điểm đích, dấu hiệu quốc gia, tác dụng và người xác nhận. Thử [LexRef](https://github.com/Lexparency/lexref) làm bộ đọc thứ hai. Nếu hai bộ đọc bất đồng, chỉ trình đoạn bất đồng cho người duyệt. Cách tách phát hiện và ý nghĩa tham chiếu tham khảo [Sannier và cộng sự](https://people.svv.lu/sannier/CRSemantics/).
4. **Giới hạn vai trò LLM.** Máy chỉ đề xuất chủ thể, tình thái, hành động, đối tượng, điều kiện, ngoại lệ, mốc và thời hạn kèm vị trí nguồn cho mỗi trường. [LEXDEMOD](https://aclanthology.org/2022.emnlp-main.795/) gợi ý tách tình thái theo chủ thể, dù dữ liệu gốc là hợp đồng. [De Jure](https://arxiv.org/abs/2604.02276) gợi ý sửa lỗi đầu vào trước khi sinh lại quy tắc. Không dùng LLM tự chấm làm chuẩn độc lập. Cấm chuyển từ `candidate` sang quy tắc có hiệu lực nếu chưa qua kiểm tra và duyệt.
5. **Đánh giá độc lập.** Chọn mẫu chưa dùng theo nhóm điều thay vì trộn các điểm cùng khoản, gồm cả trường hợp không có quy phạm. Hai người đọc độc lập đánh dấu vị trí nguồn, đích chính xác, chiều quan hệ, chủ thể và ngoại lệ, phân xử bất đồng. Khóa nhãn trước khi chạy. Đo riêng precision/recall/F1 cho từng tầng, tỷ lệ quy tắc đảo nghĩa lọt qua, bình quân số đoạn cần người sửa và số câu còn thiếu căn cứ. Kiểm riêng một văn bản thứ hai trước khi tuyên bố tổng quát hóa.

## 6. Chạy lại từ gốc repo

Dùng Python của dự án với PyMuPDF. Môi trường đo báo phiên bản PyMuPDF 2.1. Tên hai tệp kiểm thử được gọi trực tiếp để không thay kết quả bộ test thường lệ.

```powershell
$k = 'research/iciit2027/handoff/bang-chung/kiem_kg_luat'
$env:PYTHONHASHSEED = '0'
python -X utf8 -B "$k/pdf_to_candidate.py"
python -X utf8 -B "$k/audit_kg.py"
python -X utf8 -B -m pytest -q -p no:cacheprovider "$k/kiem_ban_thu.py"
python -X utf8 -B -m pytest -q -p no:cacheprovider "$k/ca_nghiem_thu.py"
python -X utf8 -B -m pytest -q -p no:cacheprovider v10/tests/test_references.py lawkg/tests/test_verify.py v10/tests/test_find.py v10/tests/test_study.py
```

Lệnh thứ tư chủ động kiểm các phản ví dụ trên mã sản phẩm. Khi sửa, giữ các đối chứng ban đầu và thêm ca vào bộ kiểm thử chính. Bản thử PDF có tùy chọn `--export` ghi đường dẫn mới, từ chối ghi đè. Không dùng dữ liệu hồ sơ, lượt chính 3.000 hay khóa API trong phép đo KG này.
