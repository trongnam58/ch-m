# Việc còn lại của chủ dự án

Ghi ngày 22-12-2026, cho v8.8 và v8.9. Xong việc nào thì xóa mục đó.

## Theo thứ tự

### 1. Quyết định về D4, trước khi mở

D4 là 512 hồ sơ duy nhất chưa ai đụng tới, và **chỉ mở được một lần**. V8.9 chưa được nối vào lượt chạy đó.

- **Nối v8.9 trước (khuyên chọn).** Một lần mở cho số của cả v8.8 và v8.9. Phải sửa `v88/heldout.py`, nên dấu mã v8.8 đổi và phải chạy lại `dev` và `rehearse` của v8.8.
- **Không nối.** Chỉ v8.8 có số trên D4. V8.9 chỉ có số trên dev và tập ngoài dev, và về sau không thêm được nữa.

**Đừng chạy `Run-Study88.ps1 -Mode Heldout` hay `Run-Study841.ps1 -Mode Heldout` trước khi quyết định.** Lệnh đầy đủ và cách chuẩn bị máy nằm ở phần D4 của [BPIC88.md](BPIC88.md).

### 2. Chạy External

```powershell
.\Run-Study89.ps1 -Mode External
```

Offline, ước 5 phút, cần khoảng 2,5 GB RAM trống. Chỉ chạy được một lần. Chạy sau khi tag `v8.9` đã nằm trên GitHub, để có bằng chứng giả thuyết được chốt trước.

### 3. Chạy Live

```powershell
.\Run-Study89.ps1 -Mode Live -ConfirmExternal
```

Tối đa 140 lượt gọi Cerebras bằng khóa của bạn, khoảng 30 phút. Đây là cách duy nhất để biết LLM có giúp gì không.

### 4. Tìm người

| Cần ai | Làm gì | Vì sao |
|---|---|---|
| 1–2 người am hiểu luật tín dụng | Chấm độc lập một mẫu nhỏ cặp hồ sơ–quy tắc, không xem kết quả của hệ thống | Nhãn chuẩn hiện do chính ta sinh ra |
| Vài người làm nghiệp vụ | Đặt câu hỏi thật; duyệt một số hồ sơ có và không có hệ thống, bấm giờ | 70 câu hỏi thử do tác giả viết; chưa biết tiết kiệm được bao nhiêu thời gian |

### 5. Khi viết bài

- Khi so với kienquang, dùng hàng "cùng quy ước R12" trong [bản so sánh](research/compare_v89/README.md), và luôn nêu độ phủ cùng tỉ lệ sai. V8.9 sai ít hơn nhiều; bộ kiểm của họ kết luận nhiều hơn và tìm được nhiều vi phạm hơn.
- Đưa phần Giới hạn của [BPIC89.md](BPIC89.md) vào bài.

## Chưa làm được ngay

| Vấn đề | Cần gì |
|---|---|
| Độ phủ thấp khi nhật ký lỗi hoặc thiếu quyền | Thêm nguồn bằng chứng ngoài nhật ký. Nới ngưỡng chỉ thêm vài điểm phủ mà sai tăng nhanh |
| Không tự đọc luật để sinh quy tắc | Một hướng nghiên cứu riêng; kienquang đã làm phần này |
| Chỉ có BPIC2017 | Chọn thêm một nhật ký và viết quy tắc cho nó |
| Quyền truy cập là suy đoán từ hành vi | Dữ liệu quyền thật của một tổ chức |
| Lỗi nhật ký là mô phỏng | Một nhật ký có lỗi thật đã được xác nhận |
| Lệnh `ask` tin tên người gõ vào | Đặt đăng nhập phía trước nếu đem dùng thật |
| Người sửa được cả tệp nhật ký truy cập có thể bỏ trọn một yêu cầu | Định kỳ chép `newest_hash` mà lệnh `audit` in ra sang nơi khác |
| Tên khách viết thường không bị che | Đừng gõ tên khách vào câu hỏi khi bật LLM |

## Để nguyên, không phải lỗi

Ba kiểm thử trong `v52/tests/test_release.py` báo lỗi vì khóa v3.6 băm mọi tệp trong `qa/`, và các bản v6.5–v6.9 đã thêm 7 tệp vào đó, còn `.gitattributes` cũng đã đổi. Sửa thì phải phá khóa của kết quả cũ. Đường chạy D4 dùng bản sao riêng nên không bị ảnh hưởng.
