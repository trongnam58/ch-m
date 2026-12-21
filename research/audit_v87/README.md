# Rà soát v8.7 trên BPIC 2017

**Chưa nên dùng v8.7 để khẳng định giảm khối lượng kiểm duyệt hoặc tự động phát hiện vi phạm pháp luật.** Phần có căn cứ nhất hiện nay là sàng lọc và định vị bằng chứng còn thiếu. Cần sửa cách đếm hồ sơ hết việc trước khi chốt chỉ số chính.

## Phạm vi và cách kiểm tra

Đã chạy Verify, 149 kiểm thử của v8.5–v8.7 cùng hai nhóm mô phỏng liên quan và Ruff. Đã tính lại thống kê trên 125 hồ sơ dev, 4.800 sự kiện, 22 quy tắc. Đã phát lại qua hàm dự đoán 226 kịch bản không có tài liệu ngoài, với 6.998 biến thể phân biệt. Số kết luận, số sai và số giữ lại khớp [báo cáo đã lưu](../../results/loan/workflow_v87/dev-702134b32acfafc2/REPORT.md). Kiểm tra bổ sung chỉ xuất số liệu tổng hợp.

Không mở D4, không gọi API mô hình, không thay đổi bộ kiểm hoặc số liệu gốc. Đây là rà soát luồng đang hoạt động và các đối chứng có liên quan. Chưa kiểm định trên hệ thống ngân hàng, không chạy lại toàn bộ các phiên bản lịch sử và chưa thẩm định pháp lý độc lập. Các số nhắc tới nguồn bên ngoài đều là giả định hoặc kiểm thử giả lập.

## 1. Kết quả cần đính chính

| Đại lượng | Log gốc | Giả sử mọi xác nhận về phạm vi, liên kết, cuộc gọi và gửi đều đúng |
|---|---:|---:|
| Kết luận đạt trên 1.457 cặp đạt theo chuẩn nội bộ | 1.029 | 1.457 |
| Kết luận phản ví dụ trên 251 cặp theo chuẩn nội bộ | 0 | 189 |
| Tổng kết luận trên 1.708 cặp có chuẩn | 60,25% | 96,37% |
| Cặp có chuẩn còn chờ | 679 | 62 |
| R06 chờ ngoài chuẩn nhị phân | 64 | 64 |
| Hồ sơ hết UNKNOWN | 0 | 48 |
| Hồ sơ hết cả việc tìm bằng chứng và đối soát khi chưa có sổ tài chính | 0 | 0 |

[Cách tính của v8.7](../../v87/study.py#L29) chỉ giả lập xác nhận thuận lợi theo đúng yêu cầu. Trong kịch bản kết hợp, bộ đo tạo 691 xác nhận giả định ở bộ nhớ. Chưa tính tỷ lệ truy xuất thất bại, chi phí chứng thực, độ trễ, nguồn bị thu hồi hay xác nhận theo chiều ngược lại. Số xác nhận không đồng nhất với lượt tra hoặc phút công.

**48 hồ sơ trống hai hàng vẫn gồm 44 hồ sơ có phản ví dụ kỹ thuật** nếu giả định thêm nguồn tài chính khớp. Kết quả này giống nhau cho R20 + R21 và R14 + R20 + R21. 4 hồ sơ còn lại chỉ có trạng thái đạt hoặc không kích hoạt. Nếu mọi phản ví dụ cần người xử lý, 4/125 (3,2%) là số ứng viên qua thẳng trong mô phỏng, trước yêu cầu chứng nhận khác. Trên log thật có 0 hồ sơ như vậy được đóng. Nếu tổ chức chỉ đo thời gian tìm chứng từ, có thể giữ con số 48 với đúng tên chỉ tiêu.

### Những điểm chặn việc chốt thí nghiệm

| Mức | Phát hiện đã kiểm tra | Hệ quả và việc cần làm |
|---|---|---|
| P0 | [Hàng đợi](../../v87/workflow.py#L79) gỡ nhiệm vụ thu thập sau khi có kết luận. 189/189 phản ví dụ mới rời hàng việc và hàng cờ. [Bộ chọn nguồn](../../v87/finance.py#L232) chỉ xét hai hàng còn trống. | Tách trạng thái đủ bằng chứng, có phát hiện, đã giao xử lý và đã đóng. Giữ phiếu xử lý cho từng phản ví dụ đến khi có phản hồi. Tính lại chi phí và số hồ sơ qua thẳng. |
| P0 | Trong 617 cặp thay đổi, bản gốc trong `operator` vẫn giữ nhãn trước xác minh, phù hợp cho truy vết. Riêng 189 kết luận âm còn giữ nguyên cả `checked.details` cũ. [Nhánh cập nhật](../../v87/evidence.py#L185) đổi quyết định R12 và gửi nhưng không cập nhật diễn giải tương ứng. | Biên nhận vẫn được giữ trong `approved`. Cần tạo bản quyết định cuối có nguồn, phạm vi, mốc thời gian và lý do mới. Thử nghiệm R12 trả VIOLATION, chi tiết vẫn ghi UNKNOWN và phạm vi review. Người xem thấy quyết định nhưng không có thẻ xử lý ở chế độ flags. |
| P0 | [Bộ chấm nhiễu](../../v87/stress.py#L60) chỉ đo lỗi khi có cả nhãn chuẩn và dự đoán nhị phân. Mất sự kiện có thể chuyển nghĩa vụ sang INACTIVE. | Đo riêng lỗi xác định phạm vi, nghĩa vụ biến mất, UNKNOWN, CONFLICT và quyết định sai. Khi bản xuất không khớp, hiển thị chưa xác minh kích hoạt. |
| P0 | [Chuẩn](../../v85/controls.py#L66) lấy từ ledger kỹ thuật. [Một phần quy tắc tham chiếu](../../v40/benchmark.py#L23) dùng chung đặc tả với bộ kiểm. | Có nguy cơ thiên lệch khi đánh giá, chưa có bằng chứng nhãn được đưa trực tiếp vào dự đoán. Tách chuẩn diễn biến log, chuẩn đối tượng và đánh giá của người có chuyên môn. Báo cáo riêng mức nhất trí và bất đồng. |
| P0 | [CLI v8.7](../../v87/__main__.py#L126) và [đầu vào](../../v85/baseline.py) chỉ chạy dev. [Đợt chính](../../BPIC83.md) vẫn theo giao thức v8.3. | Chạy lệnh cũ không kiểm định được cơ chế v8.7. Đăng ký trước phiên bản, đầu vào, định nghĩa kết quả, chi phí và phép so sánh mới. Giữ tập dành riêng đóng cho chủ dự án. |

## 2. Giới hạn theo từng quy tắc

Đơn vị là cặp hồ sơ × quy tắc. Cột kết luận nếu đủ xác nhận tính cả phản ví dụ kỹ thuật. Các con số không đại diện cho việc kiểm tra toàn văn luật.

| Quy tắc | Có chuẩn | Có kết luận từ log | Cờ trên log | Kết luận nếu đủ xác nhận | Còn thiếu trong phần chấm |
|---|---:|---:|---:|---:|---:|
| R01 | 125 | 125 | 0 | 125 | 0 |
| R02 | 20 | 0 | 0 | 20 | 0 |
| R03 | 64 | 0 | 0 | 64 | 0 |
| R04 | 125 | 0 | 0 | 125 | 0 |
| R05 | 125 | 100 | 25 | 118 | 7 |
| R06 | 0 | 0 | 0 | 0 | Ngoài chuẩn, 64 chờ |
| R07 | 64 | 54 | 10 | 61 | 3 |
| R08 | 125 | 125 | 0 | 125 | 0 |
| R09 | 125 | 100 | 25 | 118 | 7 |
| R10 | 105 | 0 | 0 | 105 | 0 |
| R11 | 36 | 0 | 0 | 36 | 0 |
| R12 | 91 | 6 | 85 | 91 | 0 |
| R13 | 21 | 21 | 0 | 21 | 0 |
| R14 | 64 | 50 | 0 | 64 | 0 |
| R15 | 41 | 7 | 34 | 37 | 4 |
| R16 | 56 | 18 | 38 | 49 | 7 |
| R17 | 64 | 36 | 14 | 50 | 14 |
| R18 | 107 | 107 | 0 | 107 | 0 |
| R19 | 64 | 50 | 0 | 64 | 0 |
| R20 | 125 | 105 | 20 | 105 | 20 |
| R21 | 125 | 125 | 0 | 125 | 0 |
| R22 | 36 | 0 | 0 | 36 | 0 |
| **Tổng** | **1.708** | **1.029** | **251** | **1.646** | **62** |

**Toàn bộ 62 cặp còn thiếu trong kịch bản thuận lợi đều thuộc lớp phản ví dụ theo chuẩn nội bộ.** Độ phủ chung 96,37% đi cùng tỷ lệ kết luận được 189/251 phản ví dụ (75,30%). Phần thiếu gồm 28 cặp liên quan tới gửi, 14 R17 và 20 R20. R06 vẫn cần tính khi đo công việc.

Trên log gốc, 251 cờ khớp 251 phản ví dụ trong chuẩn nội bộ, trải trên 121/125 hồ sơ. Kết luận tự động về phản ví dụ là 0. Trong 1.029 cặp đạt, 924 chỉ có bằng chứng theo log quan sát và 105 có bằng chứng ổn định theo phân loại cũ. Không có chứng nhận kỹ thuật v8.3 hoặc cặp qua cổng bản xuất v8.7. Tỷ lệ 60,25% lấy mẫu số 1.708, tương ứng 37,42% trên toàn bộ 2.750 cặp gồm cả không kích hoạt.

## 3. Nhiễu dữ liệu và chi phí đối chiếu

| Chỉ tiêu | 135 kịch bản chung | 90 kịch bản mở rộng |
|---|---:|---:|
| Lượt hồ sơ | 7.705 | 1.878 |
| Cặp có chuẩn, tính cả lặp | 106.144 | 25.723 |
| Kết luận nhị phân trước lọc | 30.557 | 12.263 |
| Trong đó sai | 0 | 290 |
| Có chuẩn nhị phân nhưng dự đoán INACTIVE | 10.404 | 2.486 |
| Kết luận nhị phân còn sau đối chiếu theo quy tắc | 16.304 | 10.919 |
| Sai trong số giữ lại | 0 | 0 |
| Đúng bị tạm giữ | 14.253 | 1.054 |
| Lượt hồ sơ bị giữ ít nhất một kết luận nhị phân | 5.400 | 506 |
| Lượt hồ sơ có ít nhất một phần bản xuất không khớp | 7.705 | 1.878 |

- **290 lượt sai** có 78 lần cho qua sai và 212 lần báo âm sai theo chuẩn nội bộ. Chúng tập trung ở 110 cặp riêng biệt thuộc 85 hồ sơ. F10 ảnh hưởng 13 hồ sơ, F11 ảnh hưởng 80, F15 và F18 mỗi loại ảnh hưởng 3. Các nhóm có giao nhau. Cần ước lượng bất định theo hồ sơ gốc.
- **12.890 lần mất kích hoạt** không được cộng thẳng vào số sai nhị phân. Tất cả đều có phần bản xuất thay đổi khi so với log trước gây nhiễu. Trên ví dụ giả lập bỏ sự kiện xác minh, R12 vẫn hiện INACTIVE và kèm export_mismatch. Không có bản đối chiếu thực, hệ thống không biết lần xác minh bị mất.
- **Chi phí bị đánh giá thiếu.** [Phép đo](../../v87/stress.py#L15) gọi bộ dự đoán trên đồ thị và so trường dữ liệu. [Luồng thật](../../v87/workflow.py#L55) còn tạo việc cho mọi quy tắc có phần bản xuất lệch, kể cả chưa kết luận. Đếm theo điều kiện tạo việc đó có 136.654 và 11.940 lượt cặp không khớp ở hai nhóm. Đây là số ứng viên trước gom và chưa đo thời gian. Trong ví dụ giả lập chỉ mất một xác minh đã phát sinh 19 việc đối chiếu. Cần gom theo sự kiện gốc và chỉ truyền tác động tới quy tắc phụ thuộc.
- **Tính sẵn có của bản đối chiếu.** Thí nghiệm dùng bản cùng nguồn trước gây nhiễu. [Phạm vi so sánh](../../v87/integrity.py#L42) áp dụng cho tập trường lựa chọn. Không phát hiện được mọi sai sót đã có ở bản đầu. Tạm giữ 46,64% kết luận đúng trong nhóm chung mà không giảm lỗi nhị phân ở nhóm này. Nên đo khi chỉ một phần hồ sơ có bản đối chiếu hoặc bản cũ.
- **Thiếu phép thử kết hợp.** [Các họ tài liệu](../../v55/faults.py) F13, F16 và F17 bị bỏ qua trong replay v8.7. 14 ví dụ giả lập mới chưa thay được thử nghiệm toàn luồng khi cùng lúc mất sự kiện, chứng từ trễ, nguồn mâu thuẫn và thay đổi quyền.

## 4. Hạn chế vận hành và bằng chứng

| Mức | Xác minh được | Đề xuất và điều kiện chấp nhận |
|---|---|---|
| P1 | 357/357 mục tiêu tài chính đều thiếu đồng thời tiền tệ, phiên bản và nguồn. Cả 125 hồ sơ có việc tài chính. | Cần dữ liệu xuất xứ thật và nguồn xác nhận độc lập. Không suy diễn tiền tệ, không dùng bản sao làm đối chứng. Cho phép trạng thái không thể thu thập với người chịu trách nhiệm và thời hạn. |
| P1 | 14 điểm tín dụng R17 và 20 số tiền R20 bằng 0. Không cặp nào trong số này sinh yêu cầu chứng thực nghiệp vụ mới ở v8.7. Một số vẫn có yêu cầu tra thủ công. | Cần từ điển nguồn phân biệt số 0 hợp lệ, chưa đánh giá, mã thay thế và thiếu dữ liệu. Thử R20 với sổ xác nhận số 0 cho kết quả trường đã khớp nhưng quy tắc vẫn UNKNOWN và vẫn hỏi sổ. Hãy đổi việc còn lại thành xác minh ý nghĩa giá trị. |
| P1 | [Đối soát](../../v87/finance.py#L110) kiểm theo từng trường. Mô phỏng R14 bằng USD và R21 bằng EUR trên cùng offer vẫn cho hai trường khớp nếu từng cặp nguồn đồng ý. | Bổ sung yêu cầu đồng nhất xuất xứ theo sự kiện khi nghiệp vụ đòi hỏi. Nếu đa tiền tệ hợp lệ cần bằng chứng về quy ước đó. Không tự xem kết quả này là vi phạm. |
| P1 | Có 145 mốc hỏi cuộc gọi trên 85 hồ sơ, 39 hồ sơ có nhiều mốc. [Kiểm tra biên nhận](../../v87/evidence.py#L159) từ chối hai xác nhận khác mốc cùng mã tài liệu, đơn vị và quy tắc. | Tách mã tài liệu và mã mệnh đề. Chặn lặp đúng cùng mệnh đề, cho phép một tài liệu bao gồm nhiều khoảng đã xác thực. Tách lỗi từng hồ sơ trong lô, không bỏ qua lỗi. |
| P1 | 732 lượt tra thủ công + 314 yêu cầu nguồn = 1.046 lượt, bằng v8.6. Có 34 cặp thuộc cả hai hàng. [Lập lịch](../../v86/planning.py#L113) chỉ biết các việc được đưa vào. | Với ngân sách 105, mục tiêu cases xếp đủ việc thủ công cho 30 hồ sơ và 31 cờ. Mục tiêu flags xếp được 100 cờ trên 60 hồ sơ. Cả hai đều chưa xác nhận đã xử lý. Đo cả chi phí tìm nguồn, gọi lại và xử lý phát hiện. |
| P1 | [Bộ chọn nguồn](../../v87/finance.py#L186) chỉ duyệt tổ hợp ba đăng ký, đơn giá giả định, chưa mô hình hóa xác suất truy xuất hoặc chi phí từng hồ sơ. | R20 + R21 và cả ba nguồn đều có 48 hồ sơ trống hai hàng nếu mọi giả định đúng. Chưa đủ để chọn đầu tư. So sánh số phát hiện xử lý đúng trên một giờ, tỷ lệ trả lời và chi phí tích hợp thật. |
| P1 | [Review](../../v87/__main__.py#L97) nhận quyền và ngân sách. Cơ chế nhập chứng từ xác thực nằm ở API Python. [assist](../../v87/workflow.py#L268) cần ứng dụng gọi cấp lại quyền, quản lý lịch sử truy vấn và kết quả sau khi dữ liệu thay đổi. | Cần bộ kết nối thật, kiểm tra thẩm quyền, vòng đời biên nhận, phân biệt lỗi tạm thời với từ chối và nhật ký kiểm duyệt. Việc tin nguồn do ứng dụng chủ cung cấp, tệp JSON không tự chứng minh danh tính. |

## 5. Mức chứng minh cho các đóng góp nghiên cứu

1. **KG pháp lý và tham chiếu chéo.** 22 quy tắc kỹ thuật ánh xạ tới 11 khoản. Chỉ 9/22 quy tắc trả về nhiều nút tham chiếu. [Các cạnh sử dụng](../../v84/legal.py#L37) được chọn trước, tập trung vào Điều 5 và 7. [Thẻ v8.7](../../v86/workflow.py#L118) hiển thị nguồn liên quan. Chưa kiểm tra đầy đủ ngoại lệ theo bối cảnh cho cả 22 quy tắc. Không suy từ sự kiện hủy sang xác nhận quyền rút hay từ điểm tín dụng sang việc đã đánh giá đầy đủ.
2. **SQL và KG.** [Đối chứng v8.7](../../v87/control.py#L54) đồng ý 79/79 lần ở bước ghép thời gian trên ứng viên đã lọc. Có 5 trường hợp bị loại. [Báo cáo v8.4.1](../../results/loan/study_v841/dev/SUMMARY.md) cho cùng kết quả KG và SQL trên cả hai bộ tham chiếu chéo giả lập, 18/18 và 33/33. Cần so sánh với SQL đệ quy cùng thông tin, đo truy vết, thời gian cập nhật khi đổi quy tắc và lỗi bảo trì. Chưa chứng minh KG vượt SQL.
3. **Đối chứng GitHub.** Trong [đợt v8.5](../../results/loan/workflow_v85/dev-76325bca96865e15/REPORT.md), chuẩn hóa lifecycle R12 làm F1 sàng lọc trên nhóm nhiễu chung của đối chứng tăng từ 48,58% lên 65,24%. Bộ sàng lọc dự án đạt 69,89%, SQL đạt 70,01%. Trên log sạch SQL kết luận 1.708/1.708 cặp đúng theo chuẩn nội bộ. Không thể quy toàn bộ khoảng cách với GitHub cho kiến trúc KG. Chưa so sánh toàn bộ v8.7 với cùng quyền, cùng nguồn và cùng chi phí.
4. **Neural và LLM.** [Bộ chọn nguồn v8.6](../../v86/acquisition.py#L18) dùng bảng ước lượng từ các phép che. Với 375 lượt tra ở bài che sự kiện, [báo cáo v8.6](../../results/loan/workflow_v86/dev-ba0f99e69028b2fc/REPORT.md) cho 1.431 lượt phục hồi so với 1.525 của with_link. Thử nghiệm MLP cũ chỉ gồm 49 lượt mơ hồ trên 24 hồ sơ, khoảng tin cậy chênh lệch Top-1 chứa 0. V8.7 không gọi LLM trong quyết định. Không thể quy mức tăng từ 60,25% lên 96,37% cho mô hình học.
5. **Quyền người nhận.** Trong [luồng chi tiết](../../v86/workflow.py#L26), auditor có quyền đầy đủ nhận danh sách, reviewer và operator thử nghiệm đều bị giữ lại. Đây là hành vi giới hạn theo thiết kế. Thử nghiệm lịch sử truy vấn và giải thích từng phần của v8.4 vẫn tách riêng. Chưa có bằng chứng áp dụng kiểm soát chuỗi phản hồi cho cả quyết định mới, lịch tra và thay đổi ngân sách v8.7. Không phát hiện rò dữ liệu thật qua các phép thử này.
6. **Giá trị hỗ trợ con người.** Kết quả hiện hành không dùng nhãn chuyên gia độc lập để xác nhận 22 nghĩa vụ, không đo phút làm việc, thời gian chờ, số lượt sửa và tỷ lệ bỏ sót thực. Các phiếu cũ không tự động là đánh giá cho v8.7. Đo cùng tình huống có/không hỗ trợ, cân bằng thứ tự, chấm độc lập và ước lượng khoảng tin cậy theo hồ sơ và người duyệt.
7. **Tái lập.** Tại thời điểm rà soát, HEAD là `446a260`, v8.6 và v8.7 cùng một số thành phần nghiên cứu còn ngoài Git. Verify khớp tệp hiện có. [Kiểm tra đầu vào](../../research/bpic841/study.py) còn phụ thuộc vào biên nhận riêng trên máy. Cần đóng gói mã, môi trường, chỉ dẫn phục hồi đầu vào và xác minh ở máy thứ hai. Không đẩy dữ liệu nhạy cảm, khóa hoặc phiếu cá nhân lên kho mã.

## 6. Thứ tự xử lý

1. Sửa định nghĩa đóng hồ sơ và luồng chuyển xử lý phát hiện. Chạy lại trường hợp 44 hồ sơ và kiểm tra không mất một phát hiện nào. Ghi lý do và nguồn cho toàn bộ 189 kết luận âm mô phỏng.
2. Bổ sung thước đo mất kích hoạt và công việc phát sinh do đối chiếu. Thử nghiệm cùng dữ liệu cho SQL, KG, KG kèm xếp hạng và đối chứng đã chuẩn hóa với cùng nguồn và cùng ngân sách.
3. Xác định ý nghĩa số 0, điều kiện dùng chung một tài liệu, cách đối chiếu nhiều trường và giới hạn của dữ liệu thật. Chỉ báo cáo các giả định ở nhóm phân tích độ nhạy.
4. Chốt giao thức và bản chạy riêng v8.7 trước khi mở dữ liệu kiểm định. Nếu chỉ có BPIC 2017, chọn sàng lọc, định vị bằng chứng và từ chối có căn cứ làm mục tiêu. Muốn tuyên bố giảm công việc cần thử nghiệm người thật.

## Tái kiểm tra

Các lệnh đọc dev đã có trên máy. Ba tệp rà soát chỉ in thống kê tổng hợp, không ghi đè báo cáo. Phép phát lại dùng lại hàm dự đoán v8.7 để đếm những trạng thái bị bỏ ngoài chỉ số chính, và chưa kiểm chứng độc lập tính đúng đắn của từng quy tắc.

```powershell
.\Run-Study87.ps1 -Mode Verify
.\Run-Study87.ps1 -Mode Test
$pythonAudit = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $pythonAudit -B -X utf8 -m research.audit_v87.probes
& $pythonAudit -B -X utf8 -m research.audit_v87.coverage
& $pythonAudit -B -X utf8 -m research.audit_v87.replay
```
