# Việc còn lại của chủ dự án

Ghi ngày 23-12-2026, cho v9.0. Xong việc nào thì xóa mục đó.

## Theo thứ tự

### 1. Tìm người

| Cần ai | Làm gì | Vì sao |
|---|---|---|
| 1–2 người am hiểu luật tín dụng | Điền [phiếu đã soạn sẵn](research/expert/README.md): chấm độc lập 35 hồ sơ, không xem kết quả của hệ thống | Nhãn chuẩn hiện do chính ta sinh ra |
| Cùng người đó | Trả lời sáu câu về cách hiểu quy tắc, ở bảng dưới; phần A của cùng phiếu | Trên dev chỉ 14/251 vi phạm đúng với mọi cách hiểu. Tạm dùng [bản chốt do AI soạn](research/expert/CHOT-CACH-HIEU.md), không phải ý kiến chuyên gia |
| Vài người làm nghiệp vụ | Đặt câu hỏi thật; duyệt một số hồ sơ có và không có hệ thống, bấm giờ | 70 câu hỏi thử do tác giả viết; chưa biết tiết kiệm được bao nhiêu thời gian |

| Quy tắc | Câu cần hỏi |
|---|---|
| R05, R07, R09, R15, R16 | Offer chỉ gửi bằng kênh online có tính là đã gửi không? |
| R12 | Cuộc gọi bị bỏ dở có tính là đã gọi không? |
| R15 | Hạn 14 ngày có áp dụng cho hồ sơ hủy trước khi ký không? |
| R16 | Hạn 30 ngày có áp dụng cho offer chưa ai ký không? |
| R17 | Điểm tín dụng 0 của khoản nâng hạn mức có nghĩa là chưa ghi không? |
| R20 | Số tiền yêu cầu 0 của hồ sơ do nhân viên tạo có nghĩa là chưa ghi không? |

### 2. Khi viết bài

- Gọi là "quy tắc vận hành lấy cảm hứng từ Chỉ thị 2008/48/EC". Không viết "phát hiện vi phạm luật" hay "được chuyên gia xác nhận".
- Khi so với kienquang, dùng hàng "cùng quy ước R12" trong [bản so sánh](research/compare_github/README.md), và luôn nêu độ phủ cùng tỉ lệ sai. V9.0 sai ít hơn nhiều; bộ kiểm của họ kết luận nhiều hơn và tìm được nhiều vi phạm hơn.
- Phần Giới hạn đã có [bản nháp tiếng Anh](research/iciit2027/limitations.md), đã dùng số External và D4.
- D4 đã mở một lần ngày 23-12-2026 ([kết quả](BPIC90.md#kết-quả-d4)). Không chạy lại, không chỉnh hệ thống theo số đó. Nêu cả hai giả thuyết không đạt: H3 của v9.0 và L1 của lớp cách hiểu luật.
- Báo riêng tám quy tắc có vi phạm thật. Ở 13 quy tắc còn lại, luôn nói "đạt" cũng đúng 100% trên dev. R05 và R09 có cùng nhãn ở cả 125 hồ sơ: tính một lần, hoặc nói rõ là đếm đôi. Báo R12 riêng.
- Nêu cả ba số ở thiếu quyền + F1–F9 trên D4: vi phạm bị nói đạt hoặc không áp dụng 11 lên 375, cộng cả "nghiêng về đạt" 2.604 xuống 506, kết luận nhầm là không đạt 449 xuống 115.
- Lớp `openlaw` là một phát hiện về quy tắc, không phải một phương pháp: trên log sạch, chỉ nhìn kết luận đạt hay không đạt cũng suy ra được nhãn.
- Nhãn SQL trùng với [bộ kiểm viết lần hai](research/second_check/README.md) sau khi thống nhất hai quy ước. Người viết bản hai là AI, không gọi là độc lập.
- Gọi phần "có vi phạm hay không" là **tiết lộ có kiểm soát**, không gọi là không lộ gì. Nêu số bit và nêu rằng kẻ đoán được đo là một mô hình đơn giản.

### 3. Chạy lại bản nháp luật (tùy chọn)

`lawkg` đã lên bản 0.3 nên bản nháp cũ cần soạn lại: cất `results/loan/lawkg/review.json` sang chỗ khác, rồi chạy `& $py -X utf8 -B -m lawkg draft --confirm-external` (tối đa 36 lượt gọi bằng khóa của bạn). Không bắt buộc cho bài báo.

### 4. Lượt diện rộng

Khi thành viên kia gửi kết quả, đọc theo [cách tách đã ghi trước](research/wide_split/README.md). Hỏi họ chạy xong lúc nào.

### 5. v10.2: phần cần bạn

Làm theo thứ tự. Trạng thái từng mục ở [bảng nghiệm thu](research/iciit2027/handoff/NGHIEM_THU_V102.md).

- **Kiểm độc lập trước.** Mở một phiên khác, đưa cho nó [phiếu giao việc](research/iciit2027/handoff/GIAO_VIEC_V102.md) và bảng nghiệm thu. Chỉ phiên đó được ghi VERIFIED.
- **Duyệt bảng quyền theo trường.** Sáu câu chính sách đã chốt ngày 24/12/2026 theo [cách hiểu suy từ mã của kienquang](research/iciit2027/handoff/bang-chung/v102/ss/cach_hieu_kienquang/README.md), chỉ cho v10.2. Số External và D4 giữ nguyên theo cách hiểu cũ.
- **Trước khi mời người cho E10H:** chốt phiếu mô phỏng lúc trước hay sau khi có câu trả lời chính sách. Phiếu không có câu R12, nhưng một gợi ý R09 còn hỏi lại Q1.
- **Duyệt quy tắc từ luật** trong phiếu mà `python -m v10 law` ghi ra. Hiện chưa mục nào được duyệt.
- **Bốn lượt chạy thật** E08, E2E, EBPIC, E10H: lệnh, điều kiện và rủi ro ở [hướng dẫn](research/iciit2027/handoff/bang-chung/v102/HUONG_DAN_CHU_DU_AN.md). EBPIC còn cần bạn chốt phạm vi.

## Chưa làm được ngay

| Vấn đề | Cần gì |
|---|---|
| Phần còn bỏ ngỏ sau v9.0: mất trọn một offer, mất cả nguồn O, mất phần cuối nhật ký | Thêm nguồn bằng chứng ngoài nhật ký |
| Không phân biệt được vi phạm làm thiếu sự kiện với lỗi làm mất sự kiện đó | Như trên |
| Không tự đọc luật để sinh quy tắc dùng được ngay; [lawkg](lawkg/README.md) và [v10](v10/README.md) chỉ soạn ứng viên cho người duyệt | Người am hiểu luật duyệt ứng viên |
| Chỉ có BPIC2017 | Chọn thêm một nhật ký và viết quy tắc cho nó |
| Quyền truy cập là suy đoán từ hành vi | Dữ liệu quyền thật của một tổ chức |
| Lỗi nhật ký là mô phỏng | Một nhật ký có lỗi thật đã được xác nhận |
| Lệnh `ask` tin tên người gõ vào | Đặt đăng nhập phía trước nếu đem dùng thật |
| Người sửa được cả tệp nhật ký truy cập có thể bỏ trọn một yêu cầu | Định kỳ chép `newest_hash` mà lệnh `audit` in ra sang nơi khác |
| Tên khách viết thường không bị che | Đừng gõ tên khách vào câu hỏi khi bật LLM |
