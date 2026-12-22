# Việc còn lại của chủ dự án

Ghi ngày 23-12-2026, cho v8.8 đến v9.0. Xong việc nào thì xóa mục đó.

## Theo thứ tự

### 1. Chạy External cho v9.0

```powershell
.\Run-Study90.ps1 -Mode External
```

Offline, ước 20–40 phút, cần khoảng 2,5 GB RAM trống (ít hơn thì thêm `-Workers 2`). Chỉ chạy được một lần. Lượt này chấm cả v8.9 trên cùng hồ sơ, nên **không chạy** `Run-Study89.ps1 -Mode External` nữa. Chạy sau khi nhánh v9.0 đã nằm trên GitHub, để có bằng chứng giả thuyết được chốt trước.

### 2. Quyết định về D4, trước khi mở

D4 là 512 hồ sơ duy nhất chưa ai đụng tới, và **chỉ mở được một lần**. V8.9 và v9.0 chưa được nối vào lượt chạy đó.

- **Nối v9.0 trước (khuyên chọn).** Một lần mở cho số của v8.8, v8.9 và v9.0. Phải sửa `v88/heldout.py`, nên dấu mã v8.8 đổi và phải chạy lại `dev` và `rehearse` của v8.8.
- **Không nối.** Chỉ v8.8 có số trên D4, và về sau không thêm được nữa.

**Đừng chạy `Run-Study88.ps1 -Mode Heldout` hay `Run-Study841.ps1 -Mode Heldout` trước khi quyết định.** Lệnh đầy đủ và cách chuẩn bị máy nằm ở phần D4 của [BPIC88.md](BPIC88.md).

### 3. Chạy Live

```powershell
.\Run-Study90.ps1 -Mode Live -ConfirmExternal
```

Tối đa 140 lượt gọi Cerebras bằng khóa của bạn, khoảng 30 phút. Đây là cách duy nhất để biết LLM có giúp gì không. Không cần chạy thêm Live của v8.9.

### 4. Tìm người

| Cần ai | Làm gì | Vì sao |
|---|---|---|
| 1–2 người am hiểu luật tín dụng | Chấm độc lập một mẫu nhỏ cặp hồ sơ–quy tắc, không xem kết quả của hệ thống | Nhãn chuẩn hiện do chính ta sinh ra |
| Cùng người đó | Trả lời sáu câu về cách hiểu quy tắc, ở bảng dưới | Trên dev chỉ 14/251 vi phạm đúng với mọi cách hiểu |
| Vài người làm nghiệp vụ | Đặt câu hỏi thật; duyệt một số hồ sơ có và không có hệ thống, bấm giờ | 70 câu hỏi thử do tác giả viết; chưa biết tiết kiệm được bao nhiêu thời gian |

| Quy tắc | Câu cần hỏi |
|---|---|
| R05, R07, R09, R15, R16 | Offer chỉ gửi bằng kênh online có tính là đã gửi không? |
| R12 | Cuộc gọi bị bỏ dở có tính là đã gọi không? |
| R15 | Hạn 14 ngày có áp dụng cho hồ sơ hủy trước khi ký không? |
| R16 | Hạn 30 ngày có áp dụng cho offer chưa ai ký không? |
| R17 | Điểm tín dụng 0 của khoản nâng hạn mức có nghĩa là chưa ghi không? |
| R20 | Số tiền yêu cầu 0 của hồ sơ do nhân viên tạo có nghĩa là chưa ghi không? |

### 5. Khi viết bài

- Khi so với kienquang, dùng hàng "cùng quy ước R12" trong [bản so sánh](research/compare_v89/README.md), và luôn nêu độ phủ cùng tỉ lệ sai. V8.9 sai ít hơn nhiều; bộ kiểm của họ kết luận nhiều hơn và tìm được nhiều vi phạm hơn.
- Đưa phần Giới hạn của [BPIC90.md](BPIC90.md) và [BPIC89.md](BPIC89.md) vào bài.
- Báo riêng tám quy tắc có vi phạm thật. Ở 13 quy tắc còn lại, luôn nói "đạt" cũng đúng 100% trên dev.
- Gọi phần "có vi phạm hay không" là **tiết lộ có kiểm soát**, không gọi là không lộ gì. Nêu số bit và nêu rằng kẻ đoán được đo là một mô hình đơn giản.

## Chưa làm được ngay

| Vấn đề | Cần gì |
|---|---|
| Phần còn bỏ ngỏ sau v9.0: mất trọn một offer, mất cả nguồn O, mất phần cuối nhật ký | Thêm nguồn bằng chứng ngoài nhật ký |
| Không phân biệt được vi phạm làm thiếu sự kiện với lỗi làm mất sự kiện đó | Như trên |
| Không tự đọc luật để sinh quy tắc | Một hướng nghiên cứu riêng; kienquang đã làm phần này |
| Chỉ có BPIC2017 | Chọn thêm một nhật ký và viết quy tắc cho nó |
| Quyền truy cập là suy đoán từ hành vi | Dữ liệu quyền thật của một tổ chức |
| Lỗi nhật ký là mô phỏng | Một nhật ký có lỗi thật đã được xác nhận |
| Lệnh `ask` tin tên người gõ vào | Đặt đăng nhập phía trước nếu đem dùng thật |
| Người sửa được cả tệp nhật ký truy cập có thể bỏ trọn một yêu cầu | Định kỳ chép `newest_hash` mà lệnh `audit` in ra sang nơi khác |
| Tên khách viết thường không bị che | Đừng gõ tên khách vào câu hỏi khi bật LLM |

## Để nguyên, không phải lỗi

Ba kiểm thử trong `v52/tests/test_release.py` báo lỗi vì khóa v3.6 băm mọi tệp trong `qa/`, và các bản v6.5–v6.9 đã thêm 7 tệp vào đó, còn `.gitattributes` cũng đã đổi. Sửa thì phải phá khóa của kết quả cũ. Đường chạy D4 dùng bản sao riêng nên không bị ảnh hưởng.
