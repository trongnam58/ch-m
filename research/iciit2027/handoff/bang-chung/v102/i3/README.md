# I3 · Việc còn lại trên 125 hồ sơ dev

Người đọc: phiên kiểm độc lập và chủ dự án.

Lệnh, chạy từ gốc repo, ngoại tuyến, dưới hai phút; từ chối ghi đè tệp đã có:

```
PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 python -X utf8 -B research/iciit2027/handoff/bang-chung/v102/i3/do_viec_con_lai.py <tệp mới>.json
```

**Giả định.** Người xem là kiểm toán viên giả lập, thấy mọi bản ghi. Nhật ký sạch, không cài lỗi. Chưa câu chính sách nào có trả lời, chưa giấy tờ nào được xem.

| | Như cấu hình trên máy | Giả lập: mỗi nghĩa vụ một cách nối | Giả lập: mọi cách nối cùng lúc, như v10.1 |
|---|---:|---:|---:|
| Quy tắc từ luật được dùng | 0 | 3 | 7 |
| Nghĩa vụ mà chúng đại diện | 0 | 3 | 3 |
| Nghĩa vụ còn mở, tính theo lượt | 356 | 538 | 916 |
| Việc riêng, bộ chọn cũ chỉ giữ bước đầu | 80 | 272 | 566 |
| Việc riêng làm được ngay | 80 | 352 | 646 |
| Câu chính sách khác nhau | 6 | 6 | 6 |
| Hồ sơ có việc riêng | 80 | 93 | 125 |
| Hồ sơ chờ câu chính sách | 119 | 119 | 119 |
| Ghi chú | 125 | 125 | 125 |
| Hồ sơ còn mở | 121 | 121 | 125 |

Sáu câu chính sách phục vụ 85, 34, 32, 20, 18 và 14 hồ sơ. Một hồ sơ có thể chờ nhiều câu, nên không cộng các số này.

**Cách đọc**

- Chưa quy tắc nào từ luật được duyệt. Hai cột giả lập không phải trạng thái thật của hệ thống.
- Cột cuối đếm cả các cách nối loại trừ nhau: 7 quy tắc chỉ là 3 nghĩa vụ, vì một nghĩa vụ có 5 cách nối. Số 566 của lần rà soát trước nằm ở cột này, số 80 nằm ở cột đầu. Không so hai số đó với nhau.
- Các số đếm yêu cầu. Chúng không phải thời gian tiết kiệm và không phải ngưỡng đạt.

## Khi phiên dừng, như cấu hình trên máy

Không giới hạn chi phí, một kiểm toán viên giả lập, cả 125 hồ sơ.

| | Không ai trả lời | Phản hồi giả lập, lấy từ chính nhật ký sạch |
|---|---:|---:|
| Lý do dừng | chờ người có thẩm quyền | hoàn tất |
| Yêu cầu riêng | 80 | 342 (91 tra bản ghi, 251 đối chiếu chứng từ) |
| Yêu cầu dùng chung | 6 | 6 |
| Nghĩa vụ còn mở | 356 | 0 |
| Hồ sơ còn mở | 121 | 0 |

Cột phải hết việc **theo cách dựng**: mọi câu đều có người trả lời và câu trả lời luôn khớp đáp án. Nó chỉ cho biết cần bao nhiêu yêu cầu để đi hết, không nói rằng ngoài đời sẽ đi hết. Từ 80 lên 342 việc riêng vì khi câu chính sách có trả lời, các vi phạm lộ ra và cần đối chiếu chứng từ.

**Các lần chạy.** `ket_qua.json` đo trên mã `c822d58b…`, `ket_qua_ba01e96e.json` trên `ba01e96e…`, `ket_qua_1fbeba19.json` trên mã đóng băng `1fbeba19…`. Ba tệp trùng mọi số ở bảng đầu; phần "khi dừng" chỉ có ở tệp cuối.
