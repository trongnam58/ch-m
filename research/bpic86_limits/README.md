# BPIC 2017 · Khi nào có thể bỏ một bước duyệt?

Ba nhóm đã kiểm tra độc lập rồi phản biện chéo về logic symbolic, nguồn tài chính và rủi ro đánh giá. Phân tích chỉ dùng 125 hồ sơ dev, 4.800 sự kiện và các biến thể của chúng. Không thay đổi luồng v8.6. Không mở D4 hay dùng API mô hình. Các kết luận bên dưới thuộc đặc tả kỹ thuật nội bộ có dùng chung quy tắc với hệ thống. Chưa có xác nhận độc lập về tuân thủ pháp lý.

## 1. Hai vấn đề phải đo riêng

| Đại lượng trên dev | Kết quả |
|---|---:|
| Cặp hồ sơ × quy tắc có chuẩn nhị phân | 1.708 |
| Cặp có kết luận nhị phân, toàn bộ là đạt | 1.029 (60,25%) |
| Trong số đó, cặp không còn lý do rà soát | 749 (43,85% trên 1.708) |
| Cặp có trường technical_certificate khác rỗng | 0 |
| Cặp có chuẩn nhị phân còn chờ | 679 |
| Cặp R06 chờ ngoài chuẩn nhị phân | 64 |
| Hồ sơ có ít nhất một việc tài chính | 125/125 |

[Cổng cấp chứng nhận](../../v83/integration.py#L165) đòi hỏi bằng chứng ổn định và không còn lý do rà soát. 749 cặp trên chỉ chứng minh theo các kích hoạt trong tập sự kiện đã quan sát. 105 cặp R20 có bằng chứng ổn định nhưng còn thiếu nguồn tài chính. Hệ thống vẫn có dẫn chứng nội bộ dù chưa xuất chứng nhận. Đừng gộp ba chỉ số này.

## 2. Mỗi nhóm bằng chứng mang lại gì?

[Phân tích theo hồ sơ](bottlenecks.json) giả định nguồn thực sự xác nhận đầy đủ, đúng đối tượng, đúng thời hạn, không mâu thuẫn và được phép dùng cho từng quy tắc. Đây là ước lượng có điều kiện trên cùng mẫu. Không có chứng từ thật nào được tạo.

| Giả định riêng hoặc kết hợp | Cặp có chuẩn được giải quyết thêm | Độ phủ kỹ thuật giả định | Hồ sơ không còn UNKNOWN nếu giữ 64 R06 để duyệt |
|---|---:|---:|---:|
| V8.6 hiện tại | 0 | 60,25% | 0 |
| Chỉ xác nhận liên kết | 42 | 62,70% | 0 |
| Chỉ chứng thực phủ định R12 theo đề xuất | 85 | 65,22% | 0 |
| Chỉ xác nhận đủ phạm vi | 372 | 82,03% | 4 |
| Phạm vi và liên kết | 428 | 85,30% | 4 |
| Phạm vi, liên kết và R12 | 513 | 90,28% | 20 |

**Kết luận để chọn hạng mục.** Thêm 428 cặp có chuẩn đều chuyển sang đạt, chỉ 4 hồ sơ hết UNKNOWN. Giá trị của R12 rõ nhất khi đã có các xác nhận khác. Ở kịch bản cuối, 55 hồ sơ hết UNKNOWN trên phần chấm được, song chỉ 20 hồ sơ hết UNKNOWN nếu tiếp tục giữ R06 ngoài chuẩn để duyệt. Khi ba nguồn tài chính cũng khớp cho mọi cặp đã đủ điều kiện ở v8.6, 20 hồ sơ này không còn hai loại việc đang xét. Đây là phép đếm không còn yêu cầu theo mô hình, chưa chứng minh được miễn kiểm duyệt pháp lý. Còn 230 cặp chờ gồm 64 R06, 132 cặp gửi, 14 cặp điểm tín dụng và 20 cặp số tiền yêu cầu.

### Cách lấy xác nhận tối thiểu

- R04 (125 cặp, 168 kích hoạt) và R03 (50 cặp trực tiếp, thêm 14 khi có liên kết) đòi kiểm tra tính liền kề. Xin nguồn có thứ tự đầy đủ xác nhận đoạn giữa hai sự kiện cụ thể của hồ sơ, gồm quy ước xử lý trùng thời gian. Số thứ tự sinh lại sau khi xuất log không có giá trị này.
- R10 (105) và R02 (20) cần bằng chứng trạng thái đối nghịch không xuất hiện đến mốc đóng đã xác minh. R11 và R22 (36 mỗi quy tắc) cần danh sách offer đầy đủ theo hồ sơ, lịch sử hủy và thời hạn tương ứng. Tổng tăng riêng từ xác nhận phạm vi là 372. Nếu chỉ xác nhận một đoạn, phải chứng minh đoạn đó đủ cho mệnh đề được kiểm tra trước khi thay thế chứng nhận toàn phạm vi.
- 14 liên kết đã được xác minh và cấp quyền riêng cho từng quy tắc có thể mở thêm 42 kết luận R14, R17, R19. Không dùng Selected để suy ra liên kết rồi lấy chính liên kết đó chứng minh R19.
- Cách tiếp cận có tiền lệ trong nghiên cứu [kiểm tra độ đầy đủ của truy vấn theo trạng thái quy trình](https://arxiv.org/abs/1306.1689). Giả thuyết nghiên cứu là có thể chọn các xác nhận ngắn, được phép tái sử dụng, để giảm số việc còn lại trên **toàn hồ sơ** với cùng ngân sách.

### R12 có lỗi thực thi cần sửa trước thí điểm

[Cửa sổ cuộc gọi](../../v86/evidence.py#L73) gọi [Graph.issue](../../v5/graph.py#L326) trước khi phân loại các trạng thái trung gian. Mọi trạng thái khác complete đều bị đánh dấu missing_completion. Cả 145 yêu cầu trên 85 hồ sơ đều bị chặn. [Mã thử](bottlenecks.py) loại trừ riêng các trạng thái trung gian đã biết khỏi lỗi này, vẫn chặn thiếu giờ, trùng định danh, vòng đời lạ và cuộc gọi hoàn tất trong khoảng. Kết quả có 145 cửa sổ ứng viên cho 85 quyết định, chưa có thêm kết luận thực tế.

Cần xác minh mốc bắt đầu bằng lịch sử gửi đầy đủ hoặc yêu cầu nguồn xác nhận vắng cuộc gọi hoàn tất từ đầu hồ sơ đã xác thực đến lần xác minh liên quan. Mốc gửi sớm nhất nhìn thấy có thể bị đẩy về sau khi log thiếu sự kiện. Nếu một cuộc gọi hợp lệ xảy ra giữa lần gửi bị ẩn và mốc nhìn thấy, một giấy xác nhận chỉ cho đoạn ngắn sau mốc có thể dẫn tới kết luận sai. Phải kiểm tra ngoại lệ và thời hạn sử dụng. [Thử nghiệm hai lịch sử](twins.json) chèn một tác vụ gọi hoàn tất giả định ngay trước xác minh làm đảo 85/85 nhãn kỹ thuật khi tác vụ này bị ẩn khỏi phần người dùng quan sát. Không suy ra vi phạm từ ate_abort.

## 3. Giảm đối soát tài chính

Cả 357 đích trường dữ liệu trên 293 sự kiện đều thiếu nguồn, phiên bản và tiền tệ theo biểu diễn hiện hành. 314 cặp tài chính gồm 280 đã đạt nhưng thiếu xác nhận và 34 chưa xác định trên 32 hồ sơ. [Offer log do TU/e công bố](https://research.tue.nl/en/datasets/bpi-challenge-2017-offer-log-2/) có các sự kiện nằm trong log chính, hữu ích cho kiểm tra phép nối nhưng không đáp ứng tính độc lập của nguồn.

| Nguồn đã xác thực, giả định khớp mọi giá trị đủ điều kiện | Cặp bỏ được bước hỏi nguồn | Hồ sơ hết việc tài chính |
|---|---:|---:|
| Số tiền yêu cầu R20 | 105 | 0 |
| Chi phí tháng R21 | 125 | 0 |
| Số tiền chào R14 | 50 | 0 |
| R20 và R21 | 230 | 53 |
| R14, R20 và R21 | 280 | 93 |

[Phân tích tám tổ hợp](bottlenecks.json) giữ nguyên trạng thái và vết chứng minh. Xác nhận 280 cặp vốn đã đạt không làm tăng 60,25%. 93 hồ sơ có thể hết việc tài chính nếu khớp đủ 239 trường cho chính các hồ sơ này. Riêng 32 hồ sơ còn có 20 trường yêu cầu bằng 0 và 14 liên kết đa offer, hai nhóm trùng nhau ở hai hồ sơ. Số 0 cần xác nhận ý nghĩa trong hệ thống gốc.

1. Chuyển vấn đề thiếu metadata chung thành một yêu cầu gửi đơn vị quản lý nguồn theo từng lô dữ liệu. Vẫn giữ đủ 314 nghĩa vụ. Xác nhận cấp lô phải có phạm vi, định danh phiên bản, tiền tệ hoặc ánh xạ ngoại lệ rõ ràng. Không tự điền mặc định.
2. Đối soát theo lô với sổ độc lập R20 và R21 trước, sau đó R14. So khớp từng trường theo hồ sơ, offer, sự kiện, thời điểm, phiên bản, tiền tệ và họ nguồn. Giữ riêng bất đồng, thiếu hoặc quá hạn. Đưa sự cố nguồn đến đúng đơn vị có khả năng xử lý. Chỉ giảm số hồ sơ cần mở nếu công việc thực sự được tự động hóa. Báo cả công xử lý nguồn.
3. [Cổng đối soát](../../v82/finance.py#L115) hiện cần quyết định nhị phân. [Luồng v8.6](../../v86/workflow.py) gọi đối soát trước khi kiểm chứng lại liên kết. Tách chức năng phát hiện sai lệch trường khỏi cấp chứng nhận. Sau xác minh liên kết, phải dựng lại dẫn chứng đúng phạm vi, chạy lại đối soát và cập nhật hàng chờ. Lập lịch theo lô cũng cần nhận các xác nhận đã xác thực.
4. Nếu triển khai trên BPIC mà không có sổ độc lập, chỉ báo kết quả theo log, đánh dấu không thể đối chiếu và đo số yêu cầu người duyệt thực sự có thể xử lý. Thí nghiệm sổ giả lập có thể chứng minh hành vi bộ kiểm, không được dùng để công bố đã khớp với ngân hàng.

## 4. Kiểm tra độ bền của kết luận có điều kiện

[Phép thử thứ nhất](probe.py) xem xét 6 quy tắc. R05, R07, R09, R16 giả định có đúng một lần gửi có thẩm quyền cho offer, kênh và thời gian chính xác. R15 cần thêm danh sách offer đủ. R14 chỉ xét dấu dương khi có đúng một lần chấp nhận, một quyết định và mọi offer ứng viên trước lúc chấp nhận đều có số tiền dương. Điều kiện bắt buộc là tập ứng viên đầy đủ. Việc các offer cùng dương không cho biết số tiền đúng hoặc định danh đúng.

**Kết quả thăm dò ban đầu.** Trên log gốc có thêm 123 cặp khớp chuẩn, tức 1.152/1.708 = 67,45% nếu chấp nhận các giả định. Trong đó có 79 cặp từ bốn quy tắc gửi theo offer, 30 cặp R15, 14 cặp R14. Khi chấp nhận cả kênh online-only làm bằng chứng gửi thì chỉ còn 70 đề xuất vượt qua phép lọc tương ứng. Đây là phân tích độ nhạy. Khi đổi ngữ nghĩa kênh gửi phải lập lại chuẩn tương ứng.

**Phản biện.** Trong [lịch sử giả định](twins.py), thêm 50 lần gửi lại vào 43 hồ sơ rồi che chúng khỏi quan sát. Có 74/79 nhãn kỹ thuật theo bộ tham chiếu thay đổi. Đặc tả kiểm tra lịch sử trùng giai đoạn trong KG và cách chấm theo tồn tại lần gửi có thể không đồng nhất. Không dùng tỷ số 74/79 làm ước lượng tỷ lệ sai thực tế. Nó chứng minh dữ liệu nhìn thấy có thể giống nhau trong khi nhãn khác nhau.

**Phép thử thứ hai sau khi quan sát lỗi.** [Mã kiểm tra ghép cặp](robust.py) bỏ ràng buộc OfferID của lần gửi trong bốn quy tắc theo offer, giữ kênh và điều kiện thời gian. Với mỗi quy tắc, mỗi kích hoạt phải là một offer riêng và một lần gửi chỉ làm chứng cho một offer. Nếu ngay cả khi nới lỏng cách nối vẫn không tồn tại phép ghép đủ, việc chỉ sửa liên kết gửi không thể khắc phục thiếu hụt này. Nếu ghép được, chuyển sang kiểm tra liên kết. Với cùng độ dài cửa sổ, các cận tăng theo thời gian kích hoạt nên có thể lấy lần gửi hợp lệ sớm nhất còn lại. Đã đối chiếu với tìm kiếm vét cạn trên tập nhỏ. R14 và R15 giữ phép xét theo tập. Phép lọc này **không bảo vệ trước thiếu lần gửi, sai đồng hồ, sai kênh, thiếu đối tượng hoặc hai kích hoạt thực ra là cùng một offer**. Nó là cách thu hẹp phạm vi cần xác nhận liên kết. Ý tưởng liên quan đến [các kết luận bất biến qua nhiều cách hoàn tất dữ liệu](https://ijcai.org/proceedings/2018/233).

| Phạm vi | Cặp đề xuất mới trước lọc | Sai trước lọc | Cặp giữ sau lọc | Sai trong phần giữ | Sai vốn có của v8.6 |
|---|---:|---:|---:|---:|---:|
| Log gốc | 123 | 0 | 118 | 0 | 0 |
| 135 kịch bản nhiễu chung | 2.097 | 0 | 1.992 | 0 | 0 |
| 90 kịch bản mở rộng | 1.566 | 4 | 1.493 | 0 | 290 |
| Riêng F18, nằm trong nhóm mở rộng | 112 | 4 | 98 | 0 | 7 |

[Trước lọc](conditional.json) và [sau lọc](robust.json) cùng bao gồm 6.998 biến thể phân biệt theo khóa, với các lượt lặp của 125 hồ sơ. Bốn lượt sai R16 do hoán đổi một phần lịch sử offer ở F18 chỉ thuộc hai hồ sơ. Sau lọc, log gốc còn 118 cặp gồm R05 18, R07 7, R09 18, R14 14, R15 30 và R16 31. Nếu có đủ điều kiện thì 1.147/1.708 = 67,15%. Không cộng dồn 118 với các kịch bản ở phần 2 vì có 14 cặp R14 trùng nhau. Không dùng kết quả sau khi sửa bộ lọc trên cùng dev làm kết luận xác nhận.

290 kết luận sai có sẵn trên các lượt nhiễu mở rộng gồm F10 sửa điểm tín dụng 49, F11 sửa trường tài chính 212, F15 mất cả offer 22 và F18 hoán đổi lịch sử 7. Đây là lý do phải giữ đối soát độc lập. Việc xóa yêu cầu xác minh khỏi hàng chờ không khắc phục lỗi.

## 5. Thứ tự đề xuất và tiêu chí bác bỏ

1. Sửa cổng R12 và kiểm tra lại bằng chứng sau xác minh liên kết. Kiểm thử bắt buộc gồm mốc gửi đầu tiên bị ẩn, lifecycle trung gian, đồng hồ lỗi, chứng nhận sai phạm vi và chứng từ đến muộn.
2. Ưu tiên chứng nhận từng đoạn R04 và trạng thái R10/R02 nếu mục tiêu là số quyết định. Ưu tiên kết hợp R20 và R21, rồi R14 cho đối soát tài chính, đồng thời theo dõi các cờ cần can thiệp. So sánh với từng nguồn riêng lẻ, tính cả chi phí đồng bộ nguồn và xử lý ngoại lệ.
3. Đưa phép ghép vào nhánh thăm dò, có quyền từ chối. So sánh SQL và KG cùng thông tin, với và không có xác nhận lịch sử. Đánh giá trên hồ sơ độc lập và nguồn đối chiếu thất bại hoặc mâu thuẫn. Không đưa kết luận thiếu điều kiện sang hàng được chứng nhận.
4. Đo số hồ sơ hết việc có thể xử lý, số nghĩa vụ thiếu nguồn, lỗi bỏ sót, thời gian thực tế của cả người duyệt và quản trị dữ liệu. Bác bỏ giả thuyết tiết kiệm nếu chỉ chuyển công việc sang bộ phận khác, hoặc nếu mức bỏ sót vượt ngưỡng đã chốt trước thử nghiệm.

## Tái lập

Chạy trong môi trường v8.6 từ thư mục gốc. Các lệnh ghi lại số liệu tổng hợp tại thư mục này và không sửa log hay kết quả v8.6.

```powershell
python -m research.bpic86_limits.bottlenecks
python -m research.bpic86_limits.probe
python -m research.bpic86_limits.robust
python -m research.bpic86_limits.twins
python -m pytest -q research/bpic86_limits v85 v86 research/bpic85_review
```
