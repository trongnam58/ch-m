# 22 quy tắc viết tay có kiểm đúng điều khoản luật mà chúng trích không?

Bảng này đọc từng quy tắc của v9.0 bên cạnh nguyên văn khoản luật được trích. Mã chỉ kiểm rằng câu trích có thật trong khoản đó. Phần nhận xét là cách đọc của nhóm dự án, **chưa có luật sư xem**. Không nhãn, quy tắc hay kết quả nào của v9.0 bị sửa.

```powershell
& $py -X utf8 -B -m research.rule_audit.audit
```

## Kết quả

| Nhóm | Số quy tắc | Quy tắc |
|---|---|---|
| Luật có nghĩa vụ này, quy tắc chỉ kiểm được một dấu vết | 6 | R07, R12, R14, R17, R18, R21 |
| Luật không nói, đây là nề nếp của quy trình | 10 | R01, R02, R03, R04, R05, R06, R08, R09, R19, R20 |
| Khoản được trích nói việc khác | 6 | R10, R11, R13, R15, R16, R22 |

Trên 125 hồ sơ dev, ba nhóm có lần lượt 109, 70 và 72 vi phạm. Vậy 142 trong 251 vi phạm (57%) đến từ quy tắc mà khoản được trích không nói tới.

## Dùng thế nào

- "Vi phạm" trong BPIC2017 của dự án nghĩa là **lệch quy tắc đã đặt ra**, không phải đã phạm Chỉ thị 2008/48/EC. Bài báo phải nói rõ điều này.
- Gọi các quy tắc là "kiểm soát quy trình có dẫn chiếu tới Chỉ thị". Không gọi là "nghĩa vụ rút ra từ Chỉ thị".
- Kết quả **có** đổi khi tách theo bảng này (dev, v9.0 so với v8.9):

  | Tình huống | R07, R12, R17 (khớp một phần): độ phủ | Năm quy tắc còn lại: độ phủ |
  |---|---|---|
  | lỗi F1–F9 | 54,6% lên 77,9%, sai 1,48% và 1,45% | 59,2% lên 77,1%, sai 1,06% và 0,68% |
  | chỉ thiếu quyền | 31,1%, **không tăng** | 51,5% lên 60,3%, không sai |
  | thiếu quyền + F1–F9 | 17,4% lên 24,7%, **sai tăng từ 0,25% lên 3,35%** | 32,9% lên 48,8%, sai 1,44% và 0,37% |

  R12 gây ra 115 trong 116 kết luận sai ở ô xấu nhất. Bảng tách này làm sau khi đã biết kết quả, chỉ trên dev.
- R07 là quy tắc duy nhất có thứ tự khớp với chữ "before" của luật và cả hai đầu đều có dấu vết trong log. R17 cũng theo một chữ "before", nhưng chỉ thấy điểm tín dụng.

## Từng quy tắc

| Quy tắc | Khoản | Kết quả | Quy tắc kiểm gì | Khác luật ở đâu | Câu luật |
|---|---|---|---|---|---|
| R01 | Art8(1) | luật không nói | Tạo hồ sơ phải đứng trước trạng thái Concept. | Đây là thứ tự của phần mềm. Hai bước đó không phải đánh giá khả năng trả nợ, cũng không phải ký hợp đồng. | “before the conclusion of the credit agreement, the creditor assesses the consumer's creditworthiness” |
| R02 | Art5(1) | luật không nói | Hồ sơ đã bị từ chối thì không được giải ngân. | Khoản này buộc cung cấp thông tin, không nói gì về hồ sơ bị từ chối. | “In good time before the consumer is bound by any credit agreement or offer” |
| R03 | Art10(1) | luật không nói | Ngay sau khi khách nhận offer phải là trạng thái Pending. | Khoản này nói về giấy tờ của hợp đồng, không nói bước nào phải liền sau bước nào. | “All the contracting parties shall receive a copy of the credit agreement.” |
| R04 | Art5(1) | luật không nói | Ngay trước O_Created phải là O_Create Offer. | Đây là thứ tự ghi nhật ký của phần mềm. | “provide the consumer with the information needed to compare different offers” |
| R05 | Art5(1) | luật không nói | Offer nào đã tạo cũng phải được gửi. | Luật chỉ buộc cung cấp thông tin trước khi khách bị ràng buộc, không buộc gửi mọi offer đã tạo. | “In good time before the consumer is bound by any credit agreement or offer” |
| R06 | Art8(1) | luật không nói | Không giải ngân sau khi offer bị từ chối. | Khoản này nói về đánh giá khả năng trả nợ, không nói về offer bị từ chối. | “before the conclusion of the credit agreement, the creditor assesses the consumer's creditworthiness” |
| R07 | Art5(1) | một phần | Offer phải được gửi trước khi khách nhận offer. | Đúng thứ tự của luật. Gửi offer chưa chứng minh nội dung thông tin và chữ "in good time". Quy tắc còn loại offer chỉ gửi online, trong khi luật cho phép "on paper or on another durable medium". | “In good time before the consumer is bound by any credit agreement or offer” |
| R08 | Art5(1) | luật không nói | Hồ sơ được chấp nhận thì phải có offer sau đó. | Luật không buộc bên cho vay phải đưa ra offer. | “provide the consumer with the information needed to compare different offers” |
| R09 | Art10(1) | luật không nói | Offer nào đã tạo cũng phải được gửi. | Luật nói về bản sao của hợp đồng đã lập, không nói về mọi offer đã tạo. | “All the contracting parties shall receive a copy of the credit agreement.” |
| R10 | Art14(4) | việc khác | Hồ sơ không được vừa bị hủy vừa giải ngân. | Khoản này nói về hợp đồng dịch vụ kèm theo khi khách rút khỏi hợp đồng tín dụng. | “the consumer shall no longer be bound by the ancillary service contract if the consumer exercises his right of withdrawal” |
| R11 | Art15(1) | việc khác | Hồ sơ bị hủy thì offer phải bị hủy theo. | Khoản này nói về khoản vay gắn với hợp đồng mua hàng mà khách đã rút. | “Where the consumer has exercised a right of withdrawal, based on Community law, concerning a contract for the supply of goods or services, he shall no longer be bound by a linked credit agreement.” |
| R12 | Art5(6) | một phần | Phải gọi cho khách trước khi kiểm hồ sơ. | Luật buộc giải thích nhưng không buộc gọi điện và không đặt mốc này. Cuộc gọi không chứng minh nội dung giải thích. | “provide adequate explanations to the consumer” |
| R13 | Art8(2) | việc khác | Hồ sơ nâng hạn mức đã tạo thì phải được chấp nhận sau đó. | Luật buộc đánh giá lại trước khi nâng. Quy tắc lại buộc phải chấp nhận hồ sơ, nên từ chối đúng cũng thành vi phạm. | “assesses the consumer's creditworthiness before any significant increase in the total amount of credit” |
| R14 | Art10(2) | một phần | Số tiền của offer phải lớn hơn 0 trước khi giải ngân. | Chỉ thấy số tiền có trong nhật ký, không thấy hợp đồng có ghi hay không. | “(d) the total amount of credit and the conditions governing the drawdown” |
| R15 | Art14(1) | việc khác | Hủy hồ sơ phải trong 14 ngày kể từ khi gửi offer. | Đây là quyền của khách, tính từ ngày ký hợp đồng. Dùng quyền muộn không phải là vi phạm, và hủy hồ sơ trước khi ký không phải là rút khỏi hợp đồng. | “The consumer shall have a period of 14 calendar days in which to withdraw from the credit agreement without giving any reason.” |
| R16 | Art13(1) | việc khác | Hủy offer phải trong 30 ngày kể từ khi gửi. | Khoản này nói về chấm dứt hợp đồng tín dụng không kỳ hạn đã ký, và giới hạn thời hạn báo trước. | “The consumer may effect standard termination of an open-end credit agreement free of charge at any time unless the parties have agreed on a period of notice. Such a period may not exceed one month.” |
| R17 | Art8(1) | một phần | Điểm tín dụng phải lớn hơn 0 trước khi giải ngân. | Điểm tín dụng là dấu vết của việc đánh giá, không chứng minh thông tin đã đủ. Giải ngân cũng không phải lúc ký. | “before the conclusion of the credit agreement, the creditor assesses the consumer's creditworthiness” |
| R18 | Art5(1) | một phần | Số kỳ trả phải lớn hơn 0 trước khi gửi offer. | Chỉ thấy số kỳ có trong nhật ký, không thấy khách đã nhận thông tin đó. | “(d) the duration of the credit agreement” |
| R19 | Art5(1) | luật không nói | Offer được giải ngân phải là offer được chọn. | Luật không nói về việc đánh dấu offer được chọn. | “provide the consumer with the information needed to compare different offers” |
| R20 | Art8(1) | luật không nói | Số tiền yêu cầu vay phải lớn hơn 0. | Đây là kiểm dữ liệu nhập. Luật không nói số tiền yêu cầu phải được ghi. | “the creditor assesses the consumer's creditworthiness on the basis of sufficient information” |
| R21 | Art5(1) | một phần | Số tiền trả hằng tháng phải lớn hơn 0. | Chỉ thấy số tiền có trong nhật ký, không thấy khách đã nhận thông tin đó. | “(h) the amount, number and frequency of payments to be made by the consumer” |
| R22 | Art14(3) | việc khác | Hồ sơ bị hủy thì offer phải bị hủy trong 30 ngày. | Đây là nghĩa vụ trả tiền của khách sau khi rút khỏi hợp đồng, không phải nghĩa vụ hủy offer của ngân hàng. | “pay to the creditor the capital and the interest accrued thereon from the date the credit was drawn down until the date the capital is repaid, without any undue delay and no later than 30 calendar days” |
