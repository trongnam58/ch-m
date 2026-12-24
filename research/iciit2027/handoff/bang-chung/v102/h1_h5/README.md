# H1–H5 · Năm nhóm lỗi hồ sơ

Dấu mã khi đo: [dau_ma.json](dau_ma.json). Trước sửa: [phan_vi_du.txt](../truoc_h1_h5/phan_vi_du.txt), 10 ca trượt, 4 ca đạt, mã v10 `ed07b767a494`. Sau sửa: [phan_vi_du.txt](phan_vi_du.txt), 14/14 ca đạt. Tệp phản ví dụ gốc không đổi (đối chiếu [tep_moc.sha](../truoc_h1_h5/tep_moc.sha)).

| Mã | Nguyên nhân | Chỗ sửa | Kiểm thử thêm trong `v10/tests/test_evidence_quality.py` |
|---|---|---|---|
| H1 | `desk.work` không kiểm mã hồ sơ | `v10/intake.py` `refusal`, `require`; gọi trong `desk._look` và trước khi xét quyền ở `desk.ask` | lẫn hồ sơ, thiếu mã, lẫn nguồn, lẫn phiên bản; người ngoài và người xử lý nhận cùng câu từ chối; chỉ kiểm toán viên có quyền biết hồ sơ bị cách ly |
| H2 | chỉ lấy một hàng trong nhóm cùng thời điểm | `rules.first`, `rules.instances`, `lawcheck._first` | hoán vị, cùng kết quả, khác kết quả, một hàng thiếu giờ, `every=True` |
| H3 | đếm số bản ghi tạo thay vì đối chiếu từng offer | `scope._created`, `scope.state` | hai biên, hai phía, thiếu B, thiếu giờ, trùng bản ghi |
| H4 | ép `float` trước khi kiểm kiểu | `intake.number`, dùng chung ở `rules._filled`, `scope._amount`, `actions.faulty` | boolean, NaN, vô cực, thiếu, số 0, số âm |
| H5 | khi gộp chỉ giữ lý do đầu tiên | `actions._joined`, thêm `Step.parts` | đảo thứ tự, xác nhận rA vẫn còn rB, xác nhận cả hai thì hết việc |

## Lệnh

    python -B -X utf8 -m pytest -q -p no:cacheprovider research/iciit2027/handoff/bang-chung/kiem_ho_so/phan_vi_du.py
    python -B -X utf8 -m pytest -q -p no:cacheprovider v10/tests/test_evidence_quality.py
    python -B -X utf8 research/iciit2027/handoff/bang-chung/kiem_ho_so/do_dev.py

## Đo trên 125 hồ sơ dev

[do_dev.txt](do_dev.txt): 283 bước, 80 bước riêng (0 quy tắc đã duyệt); 769 và 566 khi bật thử cả 7 biến thể. Bằng đúng số trước khi sửa. Bộ dev không có lần chấp nhận cùng giờ hay số không hữu hạn, nên phép đo này chỉ cho thấy hồ sơ sạch không bị ảnh hưởng, không cho thấy lỗi hay gặp đến đâu.

## Giới hạn

- Hai bản ghi giống hệt nhau vẫn bị coi là hai bản, nên kết quả giữ mở. Đây là lựa chọn thận trọng.
- Việc cách ly dựa trên toàn bộ hồ sơ. Người xử lý thấy câu từ chối chung khi hồ sơ lẫn, kể cả khi phần lẫn nằm ngoài quyền của họ.
- Tên người vẫn được tin theo tham số `--person`, chưa có xác thực danh tính.
