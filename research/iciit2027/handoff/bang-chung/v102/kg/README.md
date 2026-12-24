# Mục 07 · KG1, KG2: đồ thị so với bảng cùng quan hệ

Người đọc: phiên kiểm độc lập và chủ dự án. Đo trên mã đóng băng `1fbeba19…`, ngoại tuyến.

**Kết luận: đồ thị và bảng cho kết quả bằng nhau ở mọi phép đo.** Lợi ích, khi có, đến từ việc lưu quan hệ, không đến từ việc dùng đồ thị thay cho bảng. Không được viết rằng KG chính xác hơn bảng.

    python -B -X utf8 research/iciit2027/handoff/bang-chung/v102/kg/do_kg_luat.py <tên tệp mới>
    python -B -X utf8 research/iciit2027/handoff/bang-chung/v102/kg/do_kg_ho_so.py <tên tệp mới>

## KG1 · Phía luật

Mỗi câu lấy năm khoản, cùng từ khóa, cùng công thức BM25, cùng ngân sách. Ba cách: chỉ tìm chữ; thêm điểm của láng giềng qua đồ thị; thêm đúng phần đó bằng một phép nối SQL trên cùng quan hệ. Nguồn: `kg_luat_1fbeba19.json`. Năm khoản được chọn trùng nhau giữa đồ thị và bảng ở mọi câu, cả một và hai bước, nên bảng dưới gộp hai cách vào một cột "quan hệ".

F1 của năm khoản, theo số liên kết mà câu hỏi cần:

| Nhóm câu | Số câu | Chỉ có tên điều: tìm chữ | quan hệ, 1 bước | quan hệ, 2 bước | Tên điều và đoạn đầu: tìm chữ | quan hệ, 1 bước | quan hệ, 2 bước |
|---|---:|---:|---:|---:|---:|---:|---:|
| Một khoản, không cần liên kết | 11 | 0,400 | **0,303** | **0,303** | 0,333 | 0,333 | 0,333 |
| Một bước | 17 | 0,727 | 0,713 | 0,713 | 0,503 | 0,657 | 0,685 |
| Hai bước trở lên | 3 | 0,500 | 0,500 | 0,500 | 0,357 | 0,286 | 0,286 |
| Không nối được | 1 | 0,800 | 0,800 | 0,800 | 0,600 | 0,800 | 0,800 |
| Có tham chiếu chéo | 12 | 0,692 | 0,667 | 0,667 | 0,444 | 0,537 | 0,574 |
| Không tham chiếu chéo | 20 | 0,583 | **0,518** | **0,518** | 0,446 | 0,532 | 0,532 |
| Đáp án có ngoại lệ riêng | 5 | 0,596 | 0,596 | 0,596 | 0,468 | 0,553 | 0,553 |

Bốn hàng đầu chia 32 câu có đáp án. Hai hàng "tham chiếu chéo" chia lại chính 32 câu đó. Hàng cuối là một phần của chúng. Mười lăm câu không có đáp án không có F1; kết quả đổi ở 13 và 12 câu khi đi một bước.

- **Có lợi:** câu hỏi dài, đáp án cách một bước. F1 tăng 0,154, khoảng 95% 0,061–0,253; số câu đủ cả đáp án từ 7 lên 10 trong 17.
- **Có hại:** câu chỉ có tên điều và đáp án một khoản. F1 giảm 0,097, khoảng 95% 0,025–0,217.
- **Không thấy lợi ở nhóm hai bước trở lên**, chính là nhóm mà đồ thị được kỳ vọng giúp nhất. Chỉ có 3 câu, nên cũng không kết luận được điều ngược lại.
- Khoảng 95% của chênh lệch không chứa 0 ở: các số in đậm (giảm), nhóm "một bước" với câu hỏi dài (tăng, cả một và hai bước), và nhóm "có tham chiếu chéo" với câu hỏi dài khi đi hai bước (tăng 0,130; 0,037–0,216). Nhóm "không nối được" chỉ có một câu nên không tính. Nhiều nhóm được xem cùng lúc và chưa hiệu chỉnh cho việc đó.

**Ngoại lệ của khoản đã biết.** Sáu khoản, 34 ngoại lệ đọc tay: tìm chữ 12/34, bảng 34/34, đồ thị 34/34. Người đọc là mô hình, đã từng thấy kết quả của máy, nên 34/34 không phải bằng chứng độc lập.

**Giới hạn tới điểm.** Trong 523 quan hệ ngoại lệ, chỉ 3 có ghi tới điểm. Phần lớn chỉ dừng ở khoản.

**Chi phí đọc.** Số ký tự của năm khoản và của gói căn cứ nằm trong tệp, theo từng nhóm. Gói căn cứ đi theo liên kết ở mọi cách, kể cả cách tìm chữ, nên ở mức gói không có đối chứng "không liên kết".

## KG2 · Phía hồ sơ

Nguồn: `kg_ho_so_1fbeba19.json`. Quy tắc R07, 125 hồ sơ, hai người xem khác quyền: 250 lượt nhìn cho mỗi điều kiện. Đây là **thí nghiệm riêng**: v10 không lấy kết luận từ đồ thị này, và chỉ hỏi đồ thị vai trò nào được xem loại sự kiện nào.

| | Log sạch | Lỗi lẻ | Mất cả cụm |
|---|---:|---:|---:|
| Lượt nhìn mà đồ thị và bảng cho cùng bản ghi, cùng offer | 250/250 | 250/250 | 250/250 |
| Lượt chấp nhận offer | 101 | 72 | 72 |
| Đủ căn cứ theo đồ thị | 54 | 31 | 26 |
| v10 cho "đúng thứ tự" | 54 | 31 | 26 |
| Trong đó cùng offer và mọi bản ghi nằm trên đường đồ thị | 54 | 31 | 26 |
| v10 cho "đúng thứ tự" mà đồ thị thiếu căn cứ, và ngược lại | 0 và 0 | 0 và 0 | 0 và 0 |

Đồ thị và bảng là hai chương trình trên cùng quan hệ, không phải hai nguồn tri thức. Bằng nhau là kết quả được mong đợi. Vết đường gọi cho hai ca R07 (một offer; bốn offer) nằm trong tệp, ở mục `vết`. Ở ca bốn offer, bản ghi gửi của offer khác không bị tính cho offer được chấp nhận.

Bộ nhớ đỉnh ở hồ sơ dài nhất: đồ thị khoảng 20 kB, v10 khoảng 52 kB. Không đo được bảng, vì SQLite cấp phát ngoài bộ đếm của Python.

## Thời gian, đo khi máy rảnh

| Mili giây | Đồ thị | Bảng |
|---|---:|---:|
| Phía luật, mỗi câu, 1 bước | 0,067–0,069 | 0,203–0,206 |
| Phía luật, mỗi câu, 2 bước | 0,120–0,129 | 0,457–0,459 |
| Phía hồ sơ, mỗi lượt | 0,055–0,067 | 0,317–0,338 gồm nạp quyền; riêng câu truy vấn cuối 0,017–0,018 |

Dựng bảng phía luật một lần: 1,3 ms. Đồ thị phía luật nhanh hơn khoảng ba lần, nhưng cả hai đều dưới nửa mili giây, nên không đổi gì với người dùng. Phía hồ sơ, cách làm bảng nạp lại quyền ở mỗi lượt còn đồ thị thì không, nên **không được dùng số này để nói đồ thị nhanh hơn**. Mỗi số là một lần đo. Lần đo khi máy bận (`*_khi_may_ban.json`) cho thời gian gấp khoảng hai lần, mọi số khác giống hệt.

## Giới hạn

- Đáp án phía luật là bảng tương quan chính thức. Nó cho biết nội dung chuyển đi đâu, không cho biết người đọc cần dẫn khoản nào.
- Liên kết gồm cả "nằm cạnh nhau trong một điều", nên "một bước" không có nghĩa là cần một tham chiếu chéo.
- Phía hồ sơ chỉ có R07 trên dev, vốn đã được xem nhiều lần.

`kg_luat.json` và `kg_ho_so.json` là lượt cũ trên mã `c822d58b…`, giữ để đối chiếu.
