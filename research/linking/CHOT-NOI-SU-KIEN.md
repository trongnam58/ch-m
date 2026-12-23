# Bản chốt: sự kiện nào trong luật để lại dấu vết trong nhật ký

Chốt ngày 23-12-2026 theo quyết định của chủ dự án, vì không tìm được người làm phiếu. Người chốt là Claude Opus 5.6. **Đây không phải ý kiến chuyên gia và không độc lập:** một trong hai file trả lời cũng do Claude Opus 5.6 làm, và Claude đã tham gia xây dựng hệ thống.

Bản này không đổi quy tắc, nhãn hay kết quả của v9.0. Dữ liệu nằm ở [final.json](final.json).

## Cách chốt

1. Chỉ chọn trong những hoạt động mà ít nhất một nguồn đã chọn.
2. Ưu tiên lời giải thích của ban tổ chức BPIC2017 hơn tên hoạt động. Không chốt theo số phiếu.
3. **Rõ**: lời giải thích nói đúng sự kiện đó. **Một phần**: nhật ký thấy hành động nhưng không thấy nội dung mà luật đòi. **Không có dấu vết**: phải xem chứng từ ngoài nhật ký.

## Kết quả

8/36 sự kiện có dấu vết: 4 rõ, 4 một phần. 28 sự kiện không có dấu vết. Bảng dưới gồm 8 sự kiện đó và 9 sự kiện mà có nguồn nối nhưng bản chốt không nối.

| Sự kiện | Khoản | Nội dung | Bản chốt | Mức | Lý do |
|---|---|---|---|---|---|
| E01 | Art5(1) | cung cấp cho khách thông tin cần để so sánh các đề nghị vay | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)` | Một phần | Ban tổ chức giải thích A_Complete là đề nghị đã gửi cho khách. Nhật ký thấy việc gửi, không thấy nội dung có đủ để so sánh hay không. Tính cả hai kênh, vì câu luật này không phân biệt kênh. |
| E02 | Art5(1) | khách bị ràng buộc bởi hợp đồng tín dụng hoặc đề nghị vay | `A_Pending`, `O_Accepted` | Rõ | A_Pending được giải thích là khoản vay chính thức. O_Accepted chỉ có tên, nhưng trên dev luôn đi cùng A_Pending, cách nhau không quá 0,11 giây. |
| E03 | Art5(3) | hợp đồng đã được ký theo yêu cầu của khách (qua phương tiện từ xa) | không có | Không có dấu vết | O_Accepted cho thấy đã ký, không cho thấy ký theo yêu cầu của khách qua phương tiện từ xa. |
| E05 | Art5(4) | khách được đưa miễn phí một bản dự thảo hợp đồng tín dụng | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)` | Một phần | Đề nghị gửi đi là bản khách phải ký và gửi lại, nên có thể coi là bản dự thảo. Nhật ký không ghi khách có yêu cầu bản này hay không. |
| E06 | Art5(4) | bên cho vay không muốn đi tới ký hợp đồng với khách | `A_Denied` | Rõ | A_Denied được giải thích là không thể cho khách vay. Hủy hồ sơ là do khách; đề nghị bị từ chối hoặc bị hủy thì chưa rõ do ai. |
| E07 | Art5(6) | giải thích đầy đủ cho khách | không có | Không có dấu vết | W_Call after offers là việc gọi khách. Nhật ký không ghi có giải thích hay không, và luật không buộc giải thích qua điện thoại. |
| E08 | Art8(1) | bên cho vay đánh giá khả năng trả nợ của khách | `A_Accepted`, `A_Pending` | Một phần | A_Accepted được giải thích là đơn đã hoàn thiện và được đánh giá lại; A_Pending là đánh giá đạt. Bỏ A_Concept: lần đánh giá đó diễn ra khi đơn chưa đủ thông tin, trong khi luật đòi thông tin đầy đủ. Bỏ W_Shortened completion: hoạt động này chỉ nói khách có rủi ro thấp. Bỏ W_Validate application và W_Assess potential fraud: kiểm giấy tờ và gian lận không phải đánh giá khả năng trả nợ. Điểm tín dụng ở O_Create Offer là dữ liệu đi kèm, không phải hoạt động. |
| E09 | Art8(1) | việc ký kết hợp đồng tín dụng | `A_Pending`, `O_Accepted` | Rõ | Như E02. Bỏ A_Accepted: trạng thái này có trước khi tạo đề nghị. |
| E12 | Art8(2) | bên cho vay cập nhật thông tin tài chính về khách | không có | Không có dấu vết | W_Validate application và W_Assess potential fraud thuộc hồ sơ trước khi ký, không phải lần cập nhật thông tin sau khi ký. |
| E13 | Art8(2) | tăng đáng kể tổng số tiền vay | không có | Không có dấu vết | Loại hồ sơ Limit raise nằm ở thuộc tính của hồ sơ, không phải ở một hoạt động. Muốn kiểm Điều 8(2) phải đọc thuộc tính đó. |
| E14 | Art9(2) | đơn vay bị từ chối dựa trên việc tra cứu cơ sở dữ liệu | không có | Không có dấu vết | A_Denied không ghi lý do, nên không biết có phải do tra cứu cơ sở dữ liệu hay không. |
| E21 | Art13(1) | khách chấm dứt một hợp đồng tín dụng không kỳ hạn | không có | Không có dấu vết | O_Cancelled là hủy đề nghị, không phải chấm dứt hợp đồng không kỳ hạn đã ký. |
| E25 | Art14(1) | khách rút khỏi hợp đồng tín dụng (sau khi đã ký) | không có | Không có dấu vết | A_Cancelled và O_Cancelled xảy ra trước khi ký. Quyền rút áp dụng cho hợp đồng đã ký. |
| E26 | Art14(1) | khách nhận được các điều khoản của hợp đồng | `A_Validating` | Một phần | Luật nói khách nhận được, nên gửi đi là chưa đủ. A_Validating được giải thích là đã nhận lại đề nghị khách ký, vậy khách đã cầm văn bản. Không biết ngày nhận. |
| E28 | Art14(3) | khách trả lại vốn và lãi phát sinh | không có | Không có dấu vết | O_Cancelled không cho thấy khách trả lại vốn và lãi. |
| E29 | Art14(3) | khoản vay đã được giải ngân | `A_Pending` | Rõ | A_Pending được giải thích là khách được trả tiền. |
| E30 | Art15(1) | khách đã rút khỏi hợp đồng mua hàng hoặc dịch vụ | không có | Không có dấu vết | A_Cancelled là hủy hồ sơ vay, không phải rút khỏi hợp đồng mua hàng. |

## So bốn nguồn ở 8 sự kiện có dấu vết

| Sự kiện | KG viết tay | KG do module soạn | File 1 (Claude) | File 2 (AI thứ hai) | Bản chốt |
|---|---|---|---|---|---|
| E01 | `O_Sent (mail and online)` | `O_Sent (mail and online)`, `O_Sent (online only)` | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)` | không có | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)` |
| E02 | `O_Accepted` | `O_Accepted` | `A_Pending`, `O_Accepted` | `A_Pending` | `A_Pending`, `O_Accepted` |
| E05 | không có | không có | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)` | không có | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)` |
| E06 | không có | không có | `A_Denied` | `A_Denied` | `A_Denied` |
| E08 | `O_Create Offer` | `W_Validate application`, `W_Assess potential fraud` | `A_Concept`, `A_Accepted`, `A_Pending` | `W_Shortened completion` | `A_Accepted`, `A_Pending` |
| E09 | `A_Pending` | `O_Accepted`, `A_Accepted` | `A_Pending`, `O_Accepted` | `A_Pending` | `A_Pending`, `O_Accepted` |
| E26 | `O_Sent (mail and online)` | không có | `A_Complete`, `O_Sent (mail and online)`, `O_Sent (online only)`, `A_Validating` | không có | `A_Validating` |
| E29 | không có | không có | `A_Pending` | `A_Pending` | `A_Pending` |

Module mới soạn 6 khoản và không có Điều 5(4), 14(3), nên ô trống ở E05, E06 và E29 không phải là lỗi của nó. Ô trống ở E26 là lỗi: bản nháp Điều 14(1) bị bộ kiểm loại. KG viết tay chỉ tính các quy tắc mà bản rà soát quy tắc xếp là đúng một phần hoặc nói việc khác.

| Nguồn | Trùng hoàn toàn với bản chốt | Kappa có hay không có dấu vết [95%] |
|---|---:|---:|
| File 1 (Claude) | 34/36 | 1,00, không có giá trị kiểm chứng vì cùng mô hình với người chốt |
| File 2 (AI thứ hai) | 30/36 | 0,72 [0,37; 1,00] |
| LLM của dự án, chỉ thấy tên | 25/36 | 0,70 [0,38; 0,93] |
| LLM của dự án, thấy cả lời giải thích | 27/36 | 0,77 [0,46; 1,00] |
| KG viết tay | 22/36 | 0,36 [0,00; 0,68] |

Chỉ hàng "thấy cả lời giải thích" là chưa ai xem trước khi chốt. Nó cũng nối E01 với việc gửi đề nghị, và E02 với cả `A_Pending` lẫn `O_Accepted`.

## Các chỗ tranh cãi, đo trên 125 hồ sơ dev

- **Ký hợp đồng là `O_Accepted` hay `A_Pending`?** Không ảnh hưởng tới thứ tự. Cả 64 hồ sơ được vay có đủ hai hoạt động, cách nhau không quá 0,11 giây.
- **`A_Complete` hay `O_Sent`?** Cùng một việc. Ở cả 120 hồ sơ có gửi đề nghị, hai hoạt động cách nhau không quá 60 giây.
- **`W_Shortened completion` là đánh giá khả năng trả nợ?** Hoạt động này không xuất hiện ở hồ sơ dev nào. Theo cách nối đó, cả 64 hồ sơ được vay đều không có dấu vết đánh giá.
- **File 2 nói "không có" ở E01, E05, E26.** Khác nhau ở ngưỡng, không ở sự thật: File 2 đòi thấy nội dung, bản chốt nhận hành động và ghi "một phần".

## Điều này nói gì về KG viết tay

- Trong 22 quy tắc, chỉ **R07** và **R17** dựa trên một thứ tự của luật mà cả hai đầu đều có dấu vết.
- R07 chỉ tính đề nghị gửi qua thư và trực tuyến. Bản chốt tính cả gửi chỉ trực tuyến, đúng với câu hỏi Q1 của lớp cách hiểu.
- R17 dùng điểm tín dụng. Bản chốt cho thêm một dấu vết là `A_Accepted`.
- R11, R12, R13, R15, R16 và R22 gắn sự kiện của luật với hoạt động không cho thấy sự kiện đó.
- Theo bản chốt, cả 64 hồ sơ được vay trên dev đều theo đúng hai thứ tự: gửi đề nghị trước khi ký, đánh giá trước khi ký. Điều này không chứng minh hồ sơ tuân thủ luật, vì hai dấu vết đứng trước chỉ ở mức một phần.

## Cách viết trong bài

- Viết: "mối nối do nhóm chốt sau khi đối chiếu câu trả lời của các mô hình, theo mô tả quy trình đã công bố; không có người gán nhãn độc lập".
- Không viết: "hai người gán nhãn", "chuyên gia xác nhận", "đáp án đúng", hay dùng kappa giữa các mô hình làm độ tin cậy của nhãn.
