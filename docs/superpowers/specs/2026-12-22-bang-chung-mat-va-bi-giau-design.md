# v8.9 · Một cơ chế cho bằng chứng bị mất và bằng chứng bị giấu

Ngày 22-12-2026. Hướng B, chủ dự án đã duyệt ("triển khai hướng B"). Nối tiếp [DIRECTION.md](https://github.com/trongnam58/ch-m/blob/v8.9/research/recipient_xref_v83/DIRECTION.md) và [BPIC88.md](https://github.com/trongnam58/ch-m/blob/v8.9/BPIC88.md).

## Vấn đề

1. v8.8 giữ lại mọi kết luận dính một giả định bị bác. Trên lỗi thường gặp F1–F9, nó chặn 5.545 kết luận sai nhưng chặn luôn 17.706 kết luận đúng. Người duyệt chỉ nhận được `UNKNOWN`.
2. Quyền của người nhận đang được đặt tay hoặc mô phỏng ngẫu nhiên, chưa lấy gì từ nhật ký.
3. Lọc nhật ký theo quyền rồi mới kiểm sẽ sinh vi phạm giả. Kiểm trên toàn bộ rồi chỉ đưa nhãn lại làm lộ điều người nhận không được thấy.

## Ý tưởng

Sự kiện bị mất do lỗi và sự kiện bị giấu do quyền đều là thiếu bằng chứng, nên dùng chung tập giả định của v8.8. Điểm khác là **nguồn của giả định**: phần bị giấu được chính sách nói rõ, phần bị lỗi phải suy từ dấu hiệu trong nhật ký.

Ký hiệu: `L` là nhật ký của hồ sơ, `A(u)` là các loại hoạt động mà vai trò của người nhận `u` được xem. Phần được xem là `V = {e ∈ L : loại(e) ∈ A(u) hoặc người thực hiện(e) = u}`.

- **Không lộ thêm (theo thiết kế).** Mọi phản hồi chỉ tính từ `V`, chính sách, văn bản luật công khai và mô hình học từ hồ sơ khác. Hai nhật ký có cùng `V` cho cùng phản hồi.
- **Đúng khi đủ căn cứ.** Nếu nhật ký không lỗi và không giả định cần thiết nào bị giấu, kết luận trên `V` bằng kết luận trên `L`. Kiểm bằng phép thử ngẫu nhiên.
- **Mức sai được hiệu chỉnh.** Khi còn giả định bị giấu hoặc bị nghi, chỉ kết luận nếu xác suất đúng vượt ngưỡng đã đặt trên hồ sơ mô hình chưa thấy. Đây là quy tắc thiết kế, không phải bảo đảm thống kê cho mẫu hữu hạn; tỉ lệ sai thật được đo trên lỗi khác và hồ sơ khác.

## Thành phần

| Phần | Việc | Điều phải đúng |
|---|---|---|
| `rights.py` | Đề xuất vai trò từ hành vi, quản trị viên duyệt, quyết định truy cập | Chính sách chưa duyệt thì từ chối. Người đã xử lý hồ sơ không được kiểm toán độc lập hồ sơ đó |
| `kg.py` | Đồ thị luật, sự kiện, người, vai trò; duyệt có kiểm quyền từng bước | Không nút cấm nào vào tập làm việc. SQL cùng quyền cho cùng kết quả |
| `judge.py` | Kết luận trên `V` kèm giả định bị giấu, bị nghi, còn mở | Không báo "lỗi nhật ký" khi thực ra là thiếu quyền |
| `noise.py` | Phép hỏng ngẫu nhiên, chỉ dùng để huấn luyện | Không học từ bộ F1–F18. Hai bên có chung các phép sửa cơ bản, nên F1–F18 là hỗn hợp lỗi chưa gặp, không phải loại lỗi chưa gặp |
| `gate.py` | Một mô hình cho xác suất đạt, vi phạm và không áp dụng, đọc từ dạng của bằng chứng; ngưỡng kết luận | Ngưỡng đặt trên hồ sơ không dùng để khớp mô hình |
| `explain.py` | Gói dữ kiện, lời mẫu, bộ soát câu | Chỉ nhận dữ kiện chép nguyên văn cùng cụm nối trong danh sách; sai thì dùng lời mẫu |
| `ask.py`, `llm.py` | Hiểu câu hỏi; sắp xếp và nối dữ kiện qua API | LLM không ra kết luận, không cấp quyền, chỉ nhận gói đã lọc |
| `service.py` | Phiên hỏi đáp, nhật ký truy cập | Nhật ký truy cập được kiểm bằng chính bộ sinh SQL của 22 quy tắc, theo đúng hai đường đi hợp lệ, và mỗi quyết định được chạy lại theo chính sách của lúc đó |

Người nhận thấy một trong ba mức: **kết luận**; **nghiêng về** (dự đoán kèm xác suất); **chưa rõ**. Mức nào cũng kèm phần còn thiếu và vai trò có thể xem.

## Các cách đã cân nhắc

- **A. Chỉ nới luật chặn.** Ít việc nhất, nhưng không có phần quyền và giải thích.
- **B. Một cơ chế chung (đã chọn).** Gồm A.
- **C. Dùng LLM mở rộng số quy tắc.** Cần người am hiểu luật duyệt.

Quyết định sau khi đo thử trên dev (22-12-2026):

- **Khai báo thẳng phần bị giấu**, thay vì để bộ phát hiện lỗi tự nhận ra. Độ phủ tương đương, nhưng lời giải thích phân biệt được "bạn không có quyền xem" với "nhật ký có lỗi".
- **Một mô hình**, vì mô hình thứ hai chỉ lệch 0,2 điểm phủ.
- **Học từ phép hỏng ngẫu nhiên**, không học từ F1–F18. Học từ nhóm này rồi thử nhóm kia thì sai 1,49% ở F1–F9 và 2,59% ở F10–F18; học từ phép hỏng ngẫu nhiên thì sai 0,48% và 0,60% ở mức đặt 0,5%.
- **Bộ soát câu so nguyên văn** (sửa sau khi rà soát bảo mật). Bản đầu cho LLM diễn đạt lại và soát từng từ; người rà soát lách được bằng dấu câu và từ nhỏ, ví dụ "R07 không, đạt".

## Không làm trong bản này

- Không để LLM phán quyết, cấp quyền hoặc khôi phục sự kiện.
- Không trả nhãn tính từ phần bị giấu. Nếu quản trị viên muốn cho phép, dùng cơ chế theo dõi chuỗi câu hỏi của v8.4.
- Không mô phỏng quyền theo phòng ban hay cấp bậc, vì BPIC2017 không có dữ liệu đó.
- Không sửa `v88/*.py`, không mở D4.

## Đo

- **Dev:** 125 hồ sơ, học chéo 5 phần theo hồ sơ, bất biến học lồng nhau. Mọi số trên dev là mô tả.
- **Ngoài dev:** ngưỡng và cỡ mẫu chốt trước trong `protocol.py`. Chính sách học từ một phần hồ sơ, đo trên phần khác. Các hồ sơ này đã được v6.0–v6.5 và v8.0 xử lý ở dạng số gộp, nhưng không phần nào của v8.9 được khớp hay chọn trên chúng. Chủ dự án chạy.
- **API:** chủ dự án chạy, có giới hạn số lượt gọi.
- Đối chứng cho kết luận: SQL trên phần được xem; chỉ trả lời khi đủ quyền; đủ quyền và không có dấu hiệu lỗi (mốc đơn giản mạnh nhất); tầng v8.8.
- Đối chứng cho truy xuất: SQL cùng quyền; lọc sau khi duyệt đồ thị. Đối chứng cho hàng đợi: thứ tự tốt nhất chỉ dùng mã quy tắc và kết quả SQL.
