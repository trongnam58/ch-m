# Kiểm tra tham chiếu chéo và quyền nhận giải thích trong BPIC 2017

Ngày 21-12-2026 · [Phiên bản gốc cdeca49](https://github.com/trongnam58/ch-m/commit/cdeca498d2249852f18045ed94f243ca1c22f7e0) · [Mã đối soát](audit.py) · [Số liệu tổng hợp](summary.json)

Đây là kiểm tra bổ sung sau khi xem dev. Không chỉnh bộ quyết định, mức quyền, kế hoạch chính hoặc D4. Các thử nghiệm bên dưới đo ba việc riêng biệt gồm truy xuất chính sách, kiểm tra hồ sơ và phát hành giải thích.

## 1. Khi nào đồ thị giúp tìm đúng điều khoản?

Phát lại [96 câu có đáp án trong 120 câu mới v6.4](../iciit2027/v64/answers.csv) trên cùng biểu thức dự đoán đã lưu. Mỗi bên được tối đa bốn dòng điều khoản, có cùng điểm bắt đầu và dùng [cùng bộ thực thi](../../v63/engine.py#L79). Chấm đúng cả đáp án lẫn tập nguồn. Không tính 24 câu ngoài phạm vi. Các câu được thiết kế thành cặp nên không coi là 96 thử nghiệm độc lập.

| Dạng câu theo biểu thức chuẩn | Tra cứu phẳng | Duyệt đồ thị | SQL theo quan hệ |
|---|---:|---:|---:|
| Mỗi nhánh chỉ cần một bước | 46/49 | 46/49 | 46/49 |
| RR, dẫn chiếu rồi dẫn chiếu tiếp | 0/20 | 16/20 | 16/20 |
| RM, dẫn chiếu rồi tìm khái niệm | 2/27 | 25/27 | 25/27 |
| Tổng | 48/96 | 87/96 | 87/96 |

Ở Q09b, đường đi trong **bản chụp của dự án** là 10(4) → 10(2) → {14(3), 15}. Bộ thực thi phải đọc hai dòng 10(4) và 10(2). Chỉ tra vị trí xuất phát dễ bỏ sót dòng thứ hai. Kiểm tra này không thẩm định liệu văn bản luật có được trích và diễn giải đúng.

Đối chứng SQLite bổ sung lưu các cạnh của cùng bộ chính sách thành bảng rồi lấy các dòng cần thiết theo quan hệ. Cả 96 câu cho cùng kết quả và vết chứng minh như nhánh đồ thị. Đây là phép kiểm cách truy xuất, không đánh giá tốc độ máy chủ đồ thị, khả năng bảo trì hoặc ưu thế trước mọi hệ SQL. [Bộ tạo đáp án](../../v63/audit.py#L35) cũng đi qua cạnh của cùng bản chụp. So sánh này cho thấy lợi ích khai thác cấu trúc tham chiếu dưới hạn mức nhỏ. Chưa có thẩm định bởi người đọc luật độc lập.

### Ảnh hưởng đến kiểm tra hồ sơ

Tạm bỏ 189 cạnh REFERS_TO trong bản sao ở bộ nhớ của nguồn chính sách mà [chỉ mục điều khoản](../../v5/graph.py#L143) sử dụng. Giữ nguyên nội dung nút, ánh xạ 22 chỉ báo, dữ liệu hồ sơ và bộ kiểm. [Ngữ cảnh công khai](../../v80/explain.py#L19) thay đổi ở 12/22 quy tắc. Kết quả [xử lý v8.3](../../v83/integration.py#L100) trên 125 hồ sơ dev không thay đổi ở bất kỳ cặp nào trong 2.750 cặp, xét riêng quyết định, cờ sàng lọc, bằng chứng và chứng nhận kỹ thuật.

Phép thử chỉ tác động đến các cạnh tham chiếu khi chạy. Nó không xóa đồ thị sự kiện, không loại tri thức đã mã hóa sẵn trong quy tắc và không đánh giá ảnh hưởng khi xây dựng đặc tả ban đầu. Phần hỏi đáp v8.1 có thể nêu tham chiếu trực tiếp, ví dụ R12 gắn 5(6) có liên kết sang 5(1). Chưa thấy bước tự diễn dịch điều kiện, ngoại lệ và phạm vi từ chuỗi đó trong lệnh Assess.

## 2. Ai được biết điều gì?

[Grant](../../v60/policy.py#L15) nhận hồ sơ, vai trò, mục đích, phân công, thu hồi, cờ đã tham gia xử lý và danh sách sự kiện được xem từ bên tin cậy. [Bộ chiếu v8.0](../../v80/explain.py#L78) và [Ask v8.1](../../v81/assistant.py#L131) đã thực thi kiểm tra. Kết quả bên dưới dùng R12 giả lập, v8.1 ở chế độ ký hiệu.

| Tình huống | Bản xem v8.0 | Xin đầy đủ bằng chứng v8.1 |
|---|---|---|
| Vận hành P0, đúng mục đích | Trạng thái và chính sách công khai | Từ chối |
| Đối soát P1, đúng mục đích | Trạng thái và chính sách công khai | Từ chối |
| Kiểm toán P2, được xem trọn đường chứng minh | Hoạt động kèm bí danh | Được xem |
| P2 thiếu quyền với sự kiện gọi | Chỉ trạng thái và chính sách | Từ chối |
| Sai hồ sơ, sai mục đích, thu hồi, chưa phân công, kiểm toán viên đã xử lý | Từ chối cả năm tình huống | Từ chối cả năm tình huống |

Tệp quyền không tự xác thực con người. Cờ acted được bên cấp quyền cung cấp. Thay người thực hiện trong org:resource ở hồ sơ mẫu và giữ nguyên Grant không đổi câu trả lời. Log dev có org:resource nhưng không đi kèm đầy đủ vai trò, quyền, mục đích, danh tính người yêu cầu và tình trạng thu hồi có hiệu lực tại thời điểm truy vấn. Chưa thấy v8.3 tự dựng các thông tin này từ log hoặc duy trì nhật ký mọi lần yêu cầu giải thích để kiểm toán sau đó.

[Các lệnh v8.3](../../v83/__main__.py#L107) xử lý nội bộ. Assess, Compare và Suggest không nhận Grant theo người xem. Không chuyển thẳng tệp vận hành như operator.jsonl hoặc queue.csv tới người nhận cuối. [Phiếu BPIC83](../../v83/study.py#L311) chia theo vai trò nghiên cứu và giới hạn trường hiển thị, đo tác dụng của gợi ý dòng chứng cứ. Vai trò thử nghiệm không thay thế quyền nghiệp vụ.

### Vì sao không chỉ lọc log rồi chạy lại?

Mô phỏng cùng cách gán quyền P2 như [v8.0](../../v80/evaluation.py#L84), cho mỗi sự kiện cơ hội được xem xấp xỉ 50% theo mã băm. Kết quả trên 125 hồ sơ dev có 2.750 cặp quy tắc.

- Tính trên hồ sơ đầy đủ rồi giới hạn đầu ra giữ nguyên trạng thái ở 2.750 cặp. Trong 1.029 kết luận nhị phân, người nhận được xem đầy đủ bằng chứng cho 265 cặp. Với 441 cặp khác, bộ lập kế hoạch xác định cần thêm quyền xem đúng một sự kiện phù hợp để có đủ đường chứng minh. Hệ thống không tự cấp quyền.
- Nếu chỉ tính lại trên những sự kiện được xem, 1.097/2.750 trạng thái thay đổi. Có 738 lượt mất trạng thái đạt và không có lượt mới chuyển sang đạt trong phép thử này. Hai điều kiện sử dụng lượng thông tin khác nhau, do đó không coi 1.097 là số phán quyết sai pháp luật.
- 291 lượt cùng đạt ở cả hai cách tính. Trong đó 26 lượt không có đường chứng minh đầy đủ mà bộ chiếu v8.0 cho phép công bố trên hồ sơ gốc. R05 có 1, R08 có 4, R09 có 2, R18 có 3 và R21 có 18. Trùng nhãn không đủ để chứng minh quyền phát hành căn cứ. Không suy từ đây rằng mọi đường chứng minh khác đều bất khả thi.

### Quyền thấy trạng thái và quyền biết sự kiện ẩn

Trong cặp hồ sơ R12 giả lập, người xem thiếu quyền với cuộc gọi. Các sự kiện họ được xem trùng hệt nhau. Một hồ sơ có cuộc gọi ẩn, hồ sơ kia thiếu dòng đó. Bộ chiếu trả SATISFIED và UNKNOWN. Điều này đúng nếu chính sách cho phép biết trạng thái. Nếu chính sách còn yêu cầu bảo mật việc cuộc gọi có xảy ra hay không, chỉ ẩn dòng sự kiện chưa đạt yêu cầu đó. Đây là kiểm tra có điều kiện trên dữ liệu giả, chưa phải kết luận có vi phạm quyền riêng tư.

## 3. Phần có giá trị nghiên cứu

[RefWalk](https://arxiv.org/abs/2605.29742) đã nghiên cứu truy theo dẫn chiếu và gắn nguồn cho từng quy định. [Dynamic Access Control to Semantics-Aware Streamed Process Logs](https://link.springer.com/article/10.1007/s13740-019-00106-2) đã tạo log phù hợp quyền người dùng. [Access control and view generation for provenance graphs](https://www.sciencedirect.com/science/article/pii/S0167739X1500031X) đã giới hạn đồ thị nguồn gốc theo vai trò. [NIST SP 800-162](https://csrc.nist.gov/pubs/sp/800/162/upd2/final) mô tả quyết định truy cập theo các thuộc tính của chủ thể, tài nguyên, thao tác và bối cảnh.

Câu hỏi có thể thử riêng là liệu hệ thống có thể trả lời đúng kèm đủ các điều khoản phụ thuộc và đủ chứng cứ của đúng offer, đồng thời chỉ tiết lộ những kết luận người nhận được phép biết. Một thiết kế khả thi gồm những bước sau.

1. Người độc lập xác nhận tham chiếu nào thực sự tạo điều kiện, ngoại lệ hoặc nghĩa vụ. Tạo cặp cùng sự kiện nhưng khác điều kiện áp dụng để kiểm tra khi nào phải đổi kết luận. Không tự động diễn giải mọi cạnh REFERS_TO thành nghĩa vụ.
2. Tách quyền đọc trường, xem đường chứng minh và biết mệnh đề suy ra. Dùng nhật ký cấp quyền mô phỏng ghi rõ mục đích và thời điểm. Phân biệt hành vi đã xử lý hồ sơ với lịch sử yêu cầu xem kết quả.
3. So sánh lọc log rồi kiểm, kiểm đầy đủ rồi che trường, chọn lại đường chứng minh hợp lệ và thêm kiểm soát mệnh đề được tiết lộ. Giữ cùng ngân sách, vai trò và quy tắc. Đo kết luận đổi, chứng cứ thiếu dù nhãn trùng, tỷ lệ đủ nguồn và số cặp không được phân biệt nhưng cho câu trả lời khác nhau.
4. Đánh giá riêng trên dữ liệu độc lập. Đối chứng SQL phải có cùng quan hệ và điều kiện. Nếu cần chứng minh lợi ích cho người thật, dùng phiếu đã phê duyệt riêng để đo độ đúng cả kết luận, căn cứ và hành động. Giữ D4 hiện tại theo giao thức gốc.

## Tái hiện

Chạy tại gốc repository với môi trường của dự án có đầu ra dev. Không gọi dịch vụ mô hình. Lệnh chỉ in số tổng hợp và ví dụ giả lập.

```powershell
& "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe" -B -X utf8 -m research.recipient_xref_v83.audit
```

Bộ kiểm thử bổ sung dùng 112 ca từ v6.0, v6.2–6.4, v8.0, v8.1 và phần nghiên cứu người duyệt của v8.3. Môi trường hiện tại thiếu phụ thuộc cryptography 48.0.1 của v6.2 nên cài riêng trong scratch/recipient-check-py311 để chạy kiểm thử cũ. Tệp audit.py không phụ thuộc vào thư mục tạm này.
