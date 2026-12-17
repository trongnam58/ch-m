# Phản biện thiết kế sau kiểm thử BPIC2017 v3.0

Ngày 16/12/2026. Đây là **đề xuất cho phiên bản tiếp theo**. V3.0 vẫn là mốc so sánh đã khóa. Chưa mở tập đánh giá chính thức.

[Báo cáo 13 ca chưa đạt](BPIC2017_V3_POSTLOCK_QA.md) · [Bộ kiểm tra sau khóa](../qa/audit_loan_v3_postlock.py) · [Chương trình kiểm tra ý tưởng](../qa/probe_loan_v31_design.py)

## Quyết định nghiên cứu

Câu hỏi chính đề xuất là **trong cùng ngân sách, việc chọn chứng cứ tiếp theo dựa trên kết quả vừa nhận có giúp người duyệt giải quyết đúng và đủ nhiều hồ sơ hơn, đồng thời kiểm soát khẳng định thiếu căn cứ hay không?**

Đo trên bài toán xác minh offer nào được nhận và dòng tạo trước mốc có tín hiệu điểm nào. Với sáu nghĩa vụ đã mô hình hóa, giữ bảng riêng về từng thành phần quan sát được, điều kiện chưa kiểm chứng và yêu cầu chuyển người duyệt. Điểm bằng 0, thiếu tài liệu và tín hiệu không nhất quán không tự xác lập vi phạm. Nếu log thiếu hẳn thông tin theo dõi sau quyết định, ghi giới hạn đó một lần và chuyển đúng người, không lặp yêu cầu tìm trong cùng log. Báo cả số đơn vị bị loại khỏi phép đo và lý do.

## 1. Những đề xuất đã thay đổi sau phản biện chéo

| Đề xuất đầu | Phản ví dụ từ agent khác | Quyết định |
|---|---|---|
| Đảo thứ tự hai lần trả offer trong log thật | Offer thứ hai có thể chưa được tạo ở thời điểm trả sớm hơn. Điều này xảy ra ở cả 5 hồ sơ dev có hai offer được trả. | Rút phương án trên log thật. Dùng tình huống tổng hợp có cả hai lần gửi trước lần trả đầu tiên. |
| Chỉ kiểm tra các dòng người gán nhãn trích dẫn | Dòng x điểm 700 được trích đúng nhưng một bản cùng EventID, thiếu OfferID ghi 0 có thể bị bỏ qua. | Rà các dòng có thể phản bác kết luận trong toàn bộ phần dữ liệu được phép nhìn thấy. |
| Chọn tập chứng từ cố định nhỏ nhất ngay từ đầu | Giấy nhận có thể cho cả chủ và thời gian, chỉ cho biết chủ hoặc không tìm thấy. | Đề xuất bước kế tiếp, kiểm lại sau mỗi lần mở. Chấm theo dữ kiện đã xác minh và chi phí, cho phép nhiều đường giải. |
| Tính phí tra từng offer để đo lợi ích B6 | Một biên nhận chung có thể trả lời trực tiếp. Khi đó thứ hạng ứng viên không tiết kiệm lượt tra. | Chỉ dùng phí theo offer khi quy trình thực sự phát sinh phí đó. Kịch bản giả định phải báo riêng. |
| Tất cả ứng viên cùng dương thì kết luận dương | Log có thể thiếu một offer khác. Cùng dấu vẫn có thể khác chủ hoặc sai giá trị gốc. | Giữ ba kết quả riêng về chủ, dấu điểm và tính nhất quán. Không xác nhận chủ bằng xếp hạng. |

## 2. Ba kiểm tra khả thi đã chạy

Chạy từ thư mục gốc với môi trường đã có dev. Chương trình chỉ đọc D4 dev và chạy ví dụ nhỏ trong bộ nhớ.

```powershell
& "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe" -X utf8 -m qa.probe_loan_v31_design
```

### Dữ liệu tự nhiên và các biến thể che chủ

Trên 64 tiền tố G1, lần trả cuối trùng chủ được nhận ở cả 64. Có 14 hồ sơ nhiều offer. Cả 14 đều có đúng một offer có điểm dương và chính offer đó được nhận. Có 13 hồ sơ có offer khác dấu chưa thấy hủy hoặc từ chối, 5 có cả hai offer đã trả, 0 có cả hai đã tạo và gửi trước lần trả đầu tiên. Chưa thấy hủy không đủ chứng minh offer còn hiệu lực.

Quy tắc chọn ứng viên duy nhất nếu chỉ có một, nếu có nhiều thì chọn ứng viên duy nhất điểm dương, được thử trên dữ liệu che chủ. Tham chiếu chỉ dùng để tính kết quả và xác định phạm vi chấm. Các truy vấn hai lịch sử G7 và G9 tương ứng tiếp tục bị loại khỏi xếp hạng.

| Phương pháp | 256 truy vấn thuộc 64 hồ sơ | 56 truy vấn nhiều ứng viên thuộc 14 hồ sơ |
|---|---:|---:|
| B5 | 238 | 38 |
| B6 | 240 | 40 |
| Dòng tạo mới nhất | 240 | 40 |
| Quy tắc dùng điểm vừa nêu | 256 | 56 |

Đây là đối chứng thăm dò được nghĩ ra sau khi quan sát dev. Chưa rõ dữ liệu điểm trên dòng tạo có từng được cập nhật hồi tố hay không. Tương quan với hành vi lựa chọn không bảo đảm đồng nhất định danh. Không dùng tiêu chí này làm bằng chứng xác nhận. Không so như cùng đầu vào khi B5 và B6 chủ động bỏ qua điểm lúc xếp hạng.

### Kiểm tra cơ chế bằng 8 cặp tổng hợp

Hai offer x và y đều đã tạo và gửi trước khi một trong hai được trả. Liệt kê bốn cấu hình dấu điểm của x và y, hai thứ tự trả và hai lựa chọn chủ chấp nhận. Trong mỗi cặp, chỉ mã offer tại lần chấp nhận thay đổi. Cùng dấu là trường hợp cần thiết vì đoán đúng dấu vẫn có thể trích sai offer.

| Phương pháp | Đúng trạng thái | Đúng chủ và trạng thái | Đúng cả hai vế |
|---|---:|---:|---:|
| Dùng lần trả cuối | 12/16 | 8/16 | 0/8 |
| SQL có điều kiện kiểm tra | 16/16 | 16/16 | 8/8 |
| B5 | 16/16 | 16/16 | 8/8 |
| B6 | 16/16 | 16/16 | 8/8 |

Phép kiểm nhỏ này chưa chấm đầy đủ dòng chứng cứ, chưa có ca xung đột và không đại diện phân bố thực tế. Nó phân biệt quy tắc lần trả cuối với việc đối chiếu đúng mã. Chưa xác lập lợi thế riêng của KG hoặc Neural.

### Khi nào hỏi theo từng bước có ích?

Mô hình đồ chơi có tám khả năng, gồm hai chủ và hai dấu độc lập cho từng offer. Giả định chỉ có x và y, có ba tài liệu riêng cho chủ, điểm x và điểm y. Mỗi lần mở tốn một đơn vị. Một lời giải chỉ được tính khi tất cả khả năng phù hợp với dữ kiện đã mở đều cho cùng chủ và cùng dấu.

| Giả định | Giải quyết được |
|---|---:|
| Chọn trước hai tài liệu, lấy phương án cố định tốt nhất | 4/8 |
| Xem chủ rồi tra điểm đúng chủ | 8/8 |
| Có biên nhận chung ghi cả chủ lẫn điểm, phương án cố định tốt nhất | 8/8 |
| Không có nguồn nào xác định chủ | 0/8 |

Đây là liệt kê dưới giả định tập đóng, không phải ước lượng hiệu quả trên BPIC. Một checklist biết rẽ nhánh hoặc SQL dùng cùng chính sách cũng có thể đạt 8/8. Trong log thực luôn tính thêm khả năng còn offer chưa quan sát trừ khi có nguồn độc lập bảo đảm đầy đủ.

## 3. Phương án cho đủ 13 ca chưa đạt

| Ca trong bộ kiểm tra | Thay đổi đề xuất | Điều kiện kiểm lại |
|---|---|---|
| 1. Lần trả cuối giải trọn D4 | Thêm cặp đổi chủ, cùng dấu, khác dấu, thiếu và mâu thuẫn, giữ nguyên chứng cứ còn lại. | Báo đúng cả hai vế về chủ, trạng thái và dòng chứng minh. Đối chứng bỏ mã phải thất bại ở vế đòi đổi chủ. |
| 2. Đoán phía can thiệp từ thời gian | Tạo hai lịch sử đối xứng trước khi chọn đích. Gán vai ngẫu nhiên có seed, dùng cùng quy tắc sinh giờ ở cả hai phía. | Trong cặp chỉ đổi chủ, mọi trường ngoài mã tại lần nhận phải giống nhau. Báo độ chính xác đối chứng chỉ nhìn hình dạng ở mức hồ sơ, kiểm trên nhóm khác. |
| 3. Ghép biến thể để lấy lại chủ | Tách kho đối chiếu và tiến trình dự đoán. Mỗi lượt cấp đúng một truy vấn, không cho phép đọc tệp cùng lô hay giữ trạng thái. Nếu phát dữ liệu cả lô, mỗi hồ sơ chỉ có một biến thể công khai. | Thử tìm biến thể anh em **trên dữ liệu thật sự được cấp**. Kiểm tra kết quả khi chạy riêng và đảo lô. Không coi mã giả hoặc dịch giờ là đủ. |
| 4. Thiếu OfferID làm mất xung đột | Giữ từng dòng và nguồn. Đối chiếu theo hồ sơ, nguồn, loại và EventID hợp lệ trước khi tách chủ. Cùng mã chỉ tạo quan hệ cần kiểm tra. | Cặp 700 và 0 cùng bản ghi phải hiện đủ hai dòng, chặn kết luận dứt khoát. Không gộp các dòng khuyết EventID thành một. |
| 5. Yêu cầu lại dòng tạo đã có | Giữ riêng dữ liệu có sẵn chưa thể xếp thời gian. Hỏi giờ nhận trước rồi xét lại dòng tạo. | Với ví dụ đã biết, mở đúng một chứng cứ giờ nhận là đủ. Dòng tạo sau mốc không được dùng để xác nhận. |
| 6. Xác thực bằng giá trị giữ chỗ | Áp dụng chuẩn trường bắt buộc cho reviewer, căn cứ, giao dịch, tài liệu. Giữ mã băm và kiểm tra độc lập ngoài hệ thống. | Từ chối N/A và unknown, vẫn nhận ca chứng thực đầy đủ. |
| 7. Đổi thứ tự dòng cùng giờ làm đổi mẫu | Xét cả nhóm cùng thời điểm, yêu cầu quan hệ trước nghiêm ngặt. Nếu không xác định mốc duy nhất, ghi rõ lý do loại hoặc chuyển rà soát. | Mọi hoán vị cùng giờ cho cùng quyết định chọn mẫu và cùng tập chứng cứ. |
| 8. Lifecycle không đồng nhất | Dùng chung chuẩn trạng thái và lựa chọn mốc. Ghi riêng mốc thiếu lifecycle, loại trường hợp mơ hồ khỏi D4 một mốc trước lúc dự đoán. | Mọi truy vấn sinh ra phải chạy được. Hàng đợi vẫn giữ trường hợp cần rà. |
| 9. Băm mã giả thành mã thật | Chuẩn hóa chuỗi thiếu trước khi gán mã, dùng chung hợp đồng dữ liệu đầu vào. | unknown, N/A và dấu gạch đơn không trở thành định danh khi qua D4. |
| 10. Điểm sai định dạng | Kiểm tra cú pháp số theo nguồn trước chuyển kiểu, chỉ nhận hữu hạn không âm. | Loại `1__2`, giữ điểm 0 và phân biệt thiếu điểm. |
| 11. Đếm trước loại trùng | Loại trùng theo khối hồ sơ. Đếm nhóm còn đủ cặp, bổ sung theo thứ tự đã khóa hoặc báo thiếu. | Hai nhóm trùng hoàn toàn không được tính là hai nhóm độc lập. |
| 12. Chấm vượt Top-3 | Kiểm tra độ dài và trùng mã ngay tại bộ chấm. Thống nhất cách xử lý đồng hạng tại ngưỡng. | Ứng viên ở vị trí 4 không thể ghi điểm Recall@3, kể cả gọi API trực tiếp. |
| 13. Hai người cùng viện sai offer | Kiểm từng phương án dẫn chứng và quét phản chứng chưa trích trong phần được nhìn thấy. Tách kiểm tra cấu trúc khỏi B5/B6. | Không khóa bộ dẫn chứng sai mã. Giao người thứ ba xem lại kể cả khi hai phiếu giống nhau, lưu lý do và lịch sử sửa. |

Giữ bộ QA cũ để tái hiện v3.0. Khi thay giao diện cấp dữ liệu cần viết phép kiểm tương ứng ở ranh giới mới. Việc ghép được các biến thể trong kho riêng của người chấm khác với ghép được từ đầu vào thực tế của người dự đoán.

## 4. Thiết kế thực nghiệm đề xuất để phân biệt nguồn đóng góp

### Ba nhóm dữ liệu, báo kết quả riêng

1. **Hồ sơ tự nhiên.** Báo độ phủ, giới hạn quan sát và số ca có thể rà. Giữ nguyên 61/125 hồ sơ thiếu mốc trong mẫu số độ phủ. Trong 64 hồ sơ còn lại, cả 64 có cùng tín hiệu và cùng tập dòng chứng cứ giữa v2 và v3. Dùng nhóm này để thử lợi ích trình bày.
2. **Che rồi mở dữ kiện có thật.** Cất riêng tài liệu hoặc trường đã quan sát, cho hai nhánh cùng quyền mở. Chỉ che trường gốc khi có thể kiểm tra chính xác việc khôi phục. Gọi rõ đây là mô phỏng khả năng tra cứu lại. Các quyền hay tài liệu không tồn tại trong log không thể được khôi phục bằng cách này.
3. **Tổng hợp có kiểm soát.** Thử các ca hiếm, nhiều thiếu hụt, hai nguồn xung đột, chứng từ đa tác dụng, không tìm thấy và không còn ngân sách. Tách trường hợp có thể giải và không thể giải với các nguồn được phép. Giữ toàn bộ biến thể của một hồ sơ trong một split và tính độ bất định theo hồ sơ gốc.

### Một lượt xử lý hồ sơ

1. Chuẩn hóa trường nhưng giữ giá trị gốc và nguồn. Xác định mốc, quan hệ có căn cứ, ứng viên chưa xác minh và dòng có thể phản bác.
2. Xuất ba trường độc lập gồm chủ đã xác minh hay chưa, dấu điểm và cờ nhất quán. Hai giá trị 700 và 100 cho cùng bản ghi vẫn cần rà sai khác dù cùng dấu dương. Nếu toàn bộ khả năng bị loại bởi nguồn đối lập, trả xung đột. Không suy ra một kết luận từ tập khả năng rỗng.
3. Xác định điều gì còn ngăn kết luận. Ví dụ chưa biết chủ nên tra biên nhận trước. Nếu biên nhận cũng cung cấp giờ, bỏ yêu cầu giờ riêng. Chỉ yêu cầu điểm của offer vừa xác minh nếu vẫn thiếu.
4. Mỗi lần mở lưu nguồn, nội dung được phép thấy, kết quả, thời gian và lý do thay đổi kết luận. Tách kết quả không tìm thấy khỏi bằng chứng phủ định. Khi không còn nguồn phân biệt khả năng hoặc hết ngân sách, dừng và chuyển người duyệt kèm lý do.
5. Với ví dụ nhỏ, dùng bộ liệt kê khả năng độc lập với bảng yêu cầu của hệ thống. Kiểm tra có phương án ít chứng cứ hơn vẫn đủ hay không. Đường ngắn nhất khi biết trước tài liệu nào hữu ích chỉ là cận dưới để phân tích số lượt dư.

### Các so sánh cần giữ công bằng

| Câu hỏi | So sánh đề xuất |
|---|---|
| Xác minh chủ có quan trọng không? | Quy tắc lần trả cuối, lần tạo mới nhất, nối chính xác và SQL có kiểm tra điều kiện. |
| KG có ích ở đâu? | SQL và KG có cùng nguồn, logic, ngân sách, chính sách hỏi và yêu cầu xuất dòng chứng minh. Báo riêng độ đúng, thời gian và khả năng truy vết. Nếu hòa thì chưa có bằng chứng KG hơn SQL về độ đúng. |
| Hỏi thích ứng có ích không? | Danh sách cố định tốt nhất được chọn trước trên dev, checklist biết rẽ nhánh và phương án chọn chứng cứ theo các khả năng chưa phân biệt được. Cùng giao diện và nguồn cho ba nhánh. |
| Neural có đóng góp không? | Xếp hạng mù điểm, gỡ cả giá trị lẫn cờ thiếu điểm trên mọi dòng cho tất cả phương pháp. Khóa thứ hạng trước khi mở điểm. So B5, B6, lần tạo mới nhất và dấu vết trả trên nhiều ứng viên. Chạy riêng nhánh hồi cứu đủ trường có thêm quy tắc điểm dương duy nhất. |
| Người duyệt có được lợi không? | So hai giao diện giữ nguyên nội dung để đo trình bày. So hai chính sách có cùng giao diện và tài liệu để đo tác dụng chọn chứng cứ. Không gộp hai hiệu ứng thành một. |

Giữ B1–B6 làm mốc để đối chiếu. Nếu SQL hiện chưa xuất đủ chứng cứ hoặc chưa hỗ trợ hỏi lại, bổ sung tính năng tương đương trước khi so sánh về hai tiêu chí ấy. Không thêm LLM vào đường quyết định.

### Gold và chỉ số hỗ trợ con người

- Hai người lập tham chiếu độc lập đọc nguồn gốc, người thứ ba phân xử. Không đưa dự đoán của mô hình vào phiếu. Kiểm lỗi trên cả ca đồng thuận và lấy mẫu rà mù. Tách sự thật đầy đủ khỏi phần người tham gia có thể biết tại từng bước.
- Ghép cặp người duyệt theo hồ sơ và cùng một biến thể. Mỗi người chỉ gặp một biến thể của mỗi hồ sơ, cân bằng thứ tự và độ khó. Ghi cả thời gian tra cứu, bỏ dở, không tìm thấy. Không tạo thêm chi phí giả chỉ để làm nổi bật xếp hạng.
- **Chỉ số chính** là 3.600 nhân số hồ sơ giải quyết đúng và đủ chia tổng số giây được cấp. Tất cả mốc phải xác minh đúng chủ, dấu và bằng chứng đã mở, không còn xung đột. Một lần đoán trúng mà thiếu chứng cứ không tính là giải quyết.
- **An toàn** được tính trên cả số hồ sơ được giao và số đã khẳng định. Không có khẳng định thì tỷ lệ trên số khẳng định là không xác định. Chốt trước trần rủi ro và cách xử lý bất định. Chỉ diễn giải tăng năng suất khi đạt yêu cầu an toàn.
- **Chỉ số phụ** gồm chuyển duyệt đúng, ca có thể giải nhưng bỏ lỡ, tỷ lệ giải sau mỗi lượt mở và lượt mở dư. Luôn trả chưa đủ căn cứ có năng suất giải quyết bằng 0, nhưng vẫn được ghi nhận nếu chuyển duyệt đúng.

## 5. Thứ tự triển khai

1. Giữ nguyên v3.0, chốt đặc tả ba trường kết quả và kiểm tra dữ liệu. Sửa xung đột và quy trình khóa tham chiếu trước.
2. Tạo bộ tình huống tối thiểu và bộ chấm độc lập. Chạy đối chứng đơn giản, kiểm tra khả năng ghép biến thể từ đầu vào và kiểm tra lại 13 ca theo giao diện mới.
3. Làm thử kho chứng cứ che rồi mở, thêm phản ví dụ không thể giải. Giữ một checklist thích ứng mạnh. Nếu hai chính sách ngang nhau, báo kết quả ngang nhau và không quy lợi ích cho KG hoặc Neural.
4. Đăng ký trước mục tiêu, tiêu chí an toàn, đơn vị tính, cách lấy mẫu, cách phân xử và phân tích chênh lệch theo hồ sơ. Chỉ sau khi phản biện và khóa bản mới mới dùng tập đánh giá do người nghiên cứu quản lý.

Các con số ở trên phục vụ thiết kế và kiểm thử cơ chế. Chưa chứng minh tính mới so với toàn bộ văn liệu, cải thiện năng suất thực tế, độ chính xác pháp lý hay khả năng khái quát sang tập đánh giá.
