# BPIC 2017 · Cần lấy thêm bằng chứng nào để giảm việc cho người duyệt?

**Hướng đề xuất** là chọn nguồn bằng chứng có giá trị cao nhất trong giới hạn quyền và chi phí, sau đó kiểm tra lại bằng symbolic. Đo số kết luận khôi phục đúng, cảnh báo bỏ sót, yêu cầu duyệt thừa và công sức của người duyệt. Giữ LLM làm đối chứng tùy chọn cho tác vụ liên quan đến văn bản.

Đây là phân tích thăm dò sau khi xem dev v8.5, trên 125 hồ sơ BPIC 2017 và 4.800 sự kiện. Cách che dữ liệu, nguồn giả định và chi phí do nhóm nghiên cứu đặt. Chuẩn kỹ thuật có chung đặc tả với bộ kiểm. Chưa có xác minh từ sổ độc lập, người duyệt thật hay D4 trong phân tích này.

## 1. Ba phản biện làm thay đổi đề xuất

| Câu hỏi | Kiểm tra chéo | Quyết định đề xuất |
|---|---|---|
| Thêm LLM để tăng độ phủ? | B8 giữ quyết định hiện có theo thiết kế. B7 không đưa ra quyết định mới trên các mẫu đã hỏi. Bảng tra tĩnh chọn được nguồn phù hợp trong mọi trường hợp trên dev. | Ưu tiên phương pháp offline cho danh mục cố định. Đánh giá LLM trên tài liệu chưa có cấu trúc khi có dữ liệu và quyền thích hợp. |
| Xếp lịch được nhiều cảnh báo có đồng nghĩa tiết kiệm thời gian? | Cách ưu tiên việc ngắn bỏ qua toàn bộ 35 cặp cần nhiều lượt ở hai mốc đầu. Xếp đủ cảnh báo vẫn có thể thiếu đối soát tài chính. | Tính chi phí mở hồ sơ, ưu tiên gói hoàn chỉnh và duy trì mức phục vụ nhóm khó. |
| Hàng chờ ngắn đi có luôn tốt? | Che sự kiện có thể làm mất cả điều kiện kích hoạt. Khôi phục dữ liệu có thể làm xuất hiện lại việc vốn cần làm. | Đo riêng việc cần duyệt được khôi phục và việc thừa được loại bỏ. Đặt giới hạn bỏ sót trước khi tối ưu chi phí. |

### Vì sao 125/125 hồ sơ vẫn phải xem?

Trên log gốc, v8.5 tự kết luận 1.029/1.708 cặp hồ sơ × quy tắc có chuẩn kỹ thuật nhị phân, tức 60,25%. Cả 1.029 đều là đạt. Trong 2.750 cặp có 743 chưa xác định, 978 không kích hoạt. Có 251 cờ phản ví dụ theo chuẩn trên log gốc. Chưa cờ nào là kết luận tự động về vi phạm pháp luật.

- Khi mô phỏng xác nhận đủ phạm vi và liên kết hợp lệ mà v8.5 hỗ trợ, 492 cặp chuyển sang đạt. 428 có chuẩn kỹ thuật đạt, 64 không chấm được. Cả 251 cặp có chuẩn phản ví dụ vẫn chưa xác định. Chỉ 4/125 hồ sơ hết trạng thái chưa xác định.
- Có 314 cặp cần đối chiếu nguồn tài chính độc lập trên cả 125 hồ sơ. Trong đó 34 cặp cũng chưa xác định. Tổng cộng có 1.023 cặp cần xem và 1.046 yêu cầu sau gom. Ngay cả ở giả định trên, số hồ sơ hết cả hai loại việc vẫn là 0. Bản sao từ cùng log không đủ để thực hiện đối soát độc lập.
- Chứng nhận phạm vi hiện chỉ nâng trạng thái từ chưa xác định sang đạt trong [policy.py](../../v55/policy.py#L368). Để xác nhận phản ví dụ dạng vắng sự kiện, cần thiết kế phép kiểm đủ nguồn, đúng đối tượng, hết cửa sổ, đủ vòng đời và không có ngoại lệ hay xung đột. Khi thiếu điều kiện, giữ cờ và ghi rõ bằng chứng cần tìm. Phân biệt phản ví dụ kỹ thuật và phán quyết pháp lý.

### Giá trị riêng của LLM

Cùng [danh mục 30 mẫu công khai](../../v85/patterns.py) và [bộ xác minh](../../v85/review.py#L109), có 24 mẫu xuất hiện trên dev. Lần chạy mô hình đã có cho 316 gợi ý nguồn khớp, 53 bị loại và 374 lượt từ chối. [Bảng tra tĩnh](diagnostics.py) theo mã quy tắc và dấu hiệu thiếu liên kết khớp 743/743. Nguồn đó đã nằm trong danh sách yêu cầu symbolic. Bảng tra được viết sau khi đọc đặc tả nên phép so sánh này chỉ kiểm tra nhu cầu gọi API cho tác vụ khép kín. Nó chưa đánh giá nguồn nào có tài liệu thật, hữu ích nhất hoặc dễ lấy nhất. 743 lượt dùng lại 24 mẫu phụ thuộc nhau.

Trong [báo cáo v8.5 tại máy](../../results/loan/workflow_v85/dev-1383baa52024511d/REPORT.md), ở 105 lượt tra, B6 xếp đủ 86 cặp cờ, B8 có gợi ý LLM xếp đủ 91, ưu tiên mô hình trước xếp đủ 80 và ưu tiên việc ngắn xếp đủ 105.

## 2. Lập lịch theo gói và chi phí mở hồ sơ

[Phép tối ưu nguyên hỗn hợp](schedule.py) dùng cờ, hồ sơ, mã quy tắc và danh sách việc. 251 cặp cờ thuộc 121 hồ sơ, có 288 yêu cầu rời nhau. Mã dừng nếu giả định rời nhau sai. Ở từng mốc, giữ lịch đã phân, giữ ít nhất 95% trần số cặp theo chi phí đơn vị, tối đa hóa tỷ lệ được phục vụ thấp nhất giữa tám quy tắc và nhóm cần nhiều lượt. Lần lượt phá hòa bằng số cặp, số hồ sơ được chạm tới và số hồ sơ được xếp đủ cờ. Mức 95% là lựa chọn thăm dò.

| Lượt | Phương pháp | Cặp cờ đủ lịch | Hồ sơ có ít nhất một cờ đủ lịch | Hồ sơ đủ lịch mọi cờ | Cặp nhiều lượt đủ lịch | Cặp dở |
|---:|---|---:|---:|---:|---:|---:|
| 105 | Việc ngắn | 105 | 75 | 32 | 0 | 0 |
| 105 | Cân bằng | 100 | 100 | 52 | 5 | 0 |
| 210 | Việc ngắn | 210 | 119 | 89 | 0 | 0 |
| 210 | Cân bằng | 200 | 121 | 102 | 10 | 0 |
| 240 | Việc ngắn | 222 | 121 | 97 | 6 | 12 |
| 240 | Cân bằng | 217 | 121 | 110 | 23 | 0 |

**Giới hạn thực tế.** Nếu phải xếp đủ *mọi* yêu cầu, gồm cả công việc ngoài cờ, trần lý thuyết chỉ là 21, 35, 38 hồ sơ tại ba ngân sách trên. Trần lấy bằng cách cộng dồn chi phí hồ sơ rẻ nhất, với giả định một lượt có cùng giá, bỏ qua độ khẩn cấp. Đây vẫn là số hồ sơ có thể xếp lịch.

**Khi mở hồ sơ cũng mất công.** Cách cân bằng chạm tới 100 hồ sơ thay vì 75 tại 105 lượt nên có thể đắt hơn. Thử một bài toán độc lập, yêu cầu đủ 105 cặp, ít nhất 52 hồ sơ đủ lịch mọi cờ, giữ mức phục vụ từng quy tắc và nhóm khó tối thiểu bằng lịch cân bằng đầu tiên. Tối thiểu hóa số lượt tra cộng giá mở hồ sơ. Với giá mở bằng 0, 1, 2, 5 lần giá tra, các nghiệm đều có 110 lượt trên 67 hồ sơ và đủ lịch mọi cờ của cả 67. Có 5 cặp nhiều lượt. So với lịch việc ngắn, chi phí lần lượt là 110/105, 177/180, 244/255 và 445/480. Hai cách chọn các cặp khác nhau.

Điểm hòa vốn giữa hai cấu hình là 5/8 = **0,625 lượt tra mỗi lần mở hồ sơ** vì phải tra thêm 5 lượt và mở ít hơn 8 hồ sơ. Khi triển khai cần đo số lần quay lại hồ sơ, thời gian tra theo nguồn và độ khó. Chưa thể suy ra số phút tiết kiệm từ mô hình giá này.

## 3. Truy vấn nào giúp phục hồi đúng kết luận?

[Thí nghiệm](replay.py) che từng sự kiện hoặc che cả nhóm sự kiện theo nguồn giả định, với xác suất 5%, 10%, 20%, 30%, 50% và ba hạt giống 8501–8503. Nhóm nguồn gồm hồ sơ A, tạo offer (O_Create Offer và O_Created), các O còn lại và tác vụ W. Bốn nhóm là cách chia để kiểm thử, chưa có bốn hệ thống nguồn độc lập. Một lượt được phép đọc nhóm đã chọn của một hồ sơ, chỉ hợp nhất các hàng gốc bị che trong nhóm, giữ đúng vị trí, ID và thời điểm rồi chạy lại symbolic. Lượt không thêm dữ liệu vẫn mất chi phí. Mã kiểm tra trả đủ mọi nhóm tái tạo đầu ra ban đầu.

[Chọn truy vấn](study.py) theo năm phần tách bằng hồ sơ, 25 hồ sơ mỗi phần. Mỗi lần chọn 5 hồ sơ mỗi phần, tối đa một nguồn mỗi hồ sơ. Mỗi kiểu che có 375 lượt tra trên 1.875 lượt hồ sơ. Tất cả đều từ cùng 125 hồ sơ. Nhánh học dùng tần suất trên 100 hồ sơ còn lại chỉ với phép che từng sự kiện, làm trơn bằng trung bình nguồn với trọng số 10. Hàm xếp hạng không nhận mức che, kết quả tra hay nhãn chuẩn. Nhánh biết trước kết quả chỉ dùng tính trần. Tổng lượt khôi phục dùng mẫu số trên toàn bộ lượt hồ sơ, kể cả phần chưa được tra.

**Phục hồi** đòi hỏi kết luận nhị phân đúng trên log gốc, mất hoặc sai sau che, lấy lại đúng nhãn và cùng danh sách dẫn chứng sự kiện sau truy vấn. Cặp chỉ mất dẫn chứng trong khi giữ nhãn không nằm trong mẫu số. Cả 1.029 kết luận gốc là đạt, nên phép đo này không đánh giá tự động xác nhận vi phạm. Cờ trong thí nghiệm dùng trace_flag của hàng chờ symbolic. Cờ trên log gốc được kiểm tra khớp tập 251 phản ví dụ kỹ thuật. Cải thiện cờ ròng bằng số cờ bị thiếu được tìm lại cộng số cờ thừa được xóa, trừ các lỗi mới theo cả hai chiều.

| Chính sách chọn nguồn | Phục hồi khi che sự kiện / 5.960 | Cải thiện cờ ròng | Phục hồi khi che nhóm / 5.597 | Cải thiện cờ ròng |
|---|---:|---:|---:|---:|
| Ngẫu nhiên | 289 | 157 | 232 | 108 |
| Theo số yêu cầu tương ứng trong hàng chờ | 388 | 286 | 309 | 220 |
| Ưu tiên quan hệ bị đứt theo quy tắc cố định | 1.193 | 324 | **1.833** | 680 |
| Học trung bình mỗi nguồn | 320 | 56 | 290 | 93 |
| Học từ trạng thái hoạt động | 1.495 | 423 | 1.831 | 748 |
| Thêm tín hiệu offer thiếu sự kiện tạo tương ứng | **1.525** | 423 | 1.832 | 739 |
| Học để giảm sai lệch cờ | 1.045 | **738** | 1.453 | 703 |
| Trọng số bằng nhau cho phục hồi và cải thiện cờ | 1.370 | 598 | 1.810 | **754** |
| Học để khôi phục đúng thành phần hàng chờ | 1.442 | 467 | 1.811 | 749 |
| Biết trước kết quả, tối đa số lượt phục hồi | 1.846 | 587 | 2.241 | 701 |

- Tín hiệu liên kết nâng số lượt phục hồi từ 1.495 lên 1.525 khi che sự kiện, tức 25,59% số bị mất và 82,61% trần cùng ngân sách. Riêng ở mức che 30%, số phục hồi giảm từ 362 xuống 357. Khi che theo nhóm, lợi thế tổng chỉ là một lượt. Tín hiệu này có thể cài bằng phép nối SQL. Chưa có căn cứ quy toàn bộ lợi ích cho KG hay tham chiếu chéo pháp lý.
- Với tín hiệu liên kết và che sự kiện, số lượt đúng nhãn là 1.533 nhưng 8 lượt có dẫn chứng khác. Khôi phục được 298 cờ bị mất, bỏ được 248 cờ thừa, sinh thêm 123 cờ thừa và không làm mất thêm cờ gốc. Số lượt không bổ sung được sự kiện là 22/375. Không quan sát thấy kết luận nhị phân sai mới trên chuẩn chấm được trong hai phép che này. Nguồn trả lại chính xác dữ liệu gốc theo thiết kế, chưa thử nguồn cung cấp thông tin sai.
- **Nghịch lý hàng chờ.** Khi che theo nhóm, dùng tín hiệu liên kết làm hàng chờ symbolic tăng 98 lượt. Có 875 mục vốn phải duyệt xuất hiện trở lại, 782 mục thừa được xóa và 5 mục thừa mới. So với hàng chờ ban đầu trước che, sai lệch giảm 1.652 lượt. Đây là so sánh thành phần hàng chờ symbolic, chưa bao gồm toàn bộ việc đối soát tài chính. Đếm độ dài đơn thuần có thể thưởng cho việc làm mất điều kiện kích hoạt.
- Các mục tiêu không cho cùng một lựa chọn. Nếu ưu tiên giảm cảnh báo sai khi mất sự kiện, nhánh tối ưu cờ chỉ sinh thêm 24 cờ thừa nhưng phục hồi ít hơn 480 lượt so với nhánh tối ưu kết luận. Thời gian đọc cũng có thể khác nhau. Hai nhánh này truy xuất tương ứng 2.291 và 1.501 hàng nguồn dù cùng số lần tra.

Thí nghiệm này đo khả năng khôi phục phần **đã từng có trong log**. Nó không bổ sung 679 cặp chưa xác định có chuẩn kỹ thuật trên log gốc. Các cách che và các mục tiêu được khảo sát trên cùng dev. Chưa có kiểm định độc lập hay bằng chứng về mức tiết kiệm thời gian thực tế.

## 4. Hai điều kiện trước khi đưa vào luồng chính

1. **Kiểm soát phạm vi chứng thực.** Trong mô phỏng, xác nhận liên kết ứng viên của R03 trên 14 hồ sơ làm R14, R17, R19 cùng đổi trên cả 14, trong khi R03 vẫn chưa kết luận. [Cơ chế hiện tại](../../v85/review.py#L240) xét lại toàn bộ đồ thị. Cần định nghĩa xác nhận là sự kiện có thể dùng chung hay chỉ cho một quy tắc. Ràng buộc hồ sơ, phiên bản, đối tượng, mục đích, quy tắc được hưởng, nguồn và hạn dùng. Áp dụng mặc định phạm vi hẹp khi chưa có quyền dùng chung. Tách quyền kiểm tra nội bộ và quyền người nhận xem dẫn chứng.
2. **Kiểm tra quyền cả trên thông tin suy ra.** Trên dữ liệu giả, giữ quyền xem hoạt động, tập sự kiện được phép và mọi kết luận. Đổi điểm tín dụng từ 0 sang thiếu làm thay đổi nội dung thẻ. Đổi vòng đời từ start sang suspend chỉ làm thay đổi thứ tự. Đây là rủi ro nếu chính sách yêu cầu giấu cả thông tin suy ra. Thử nghiệm chưa cho thấy dữ liệu thô bị gửi ra ngoài. Cần kiểm soát hành động, nguồn, vị trí, số lượng và thứ tự thẻ, dùng khóa sắp xếp chỉ dựa trên dữ liệu được phép hiển thị. Khi chỉ cho phép hoạt động, có thể trả danh sách kiểm tra cố định theo quy tắc. Giữ danh sách ưu tiên chi tiết bên trong phạm vi người được phép.

## 5. Hướng nghiên cứu có thể kiểm chứng

Xử lý log không đầy đủ đã có trong [Chesani và cộng sự](https://www.inf.unibz.it/montali/papers/chesani-etal-AIIA2016-incomplete-logs.pdf). Ước lượng cận cho dữ liệu sự kiện bất định đã có trong [Pegoraro và cộng sự](https://arxiv.org/abs/2009.14452). Việc chọn phép thử để phân biệt các quyết định có tiền lệ từ [Javdani và cộng sự](https://proceedings.mlr.press/v33/javdani14.html). Kiểm soát suy luận qua khả năng phân biệt các trạng thái dữ liệu được nghiên cứu bởi [Cima và cộng sự](https://arxiv.org/abs/2004.11870). Chưa có cơ sở tuyên bố phương pháp kết hợp là đầu tiên.

**Giả thuyết chính.** Ở cùng giới hạn bỏ sót phản ví dụ và quyền người nhận, chọn gói bằng chứng dùng chung dựa trên lượng công việc thừa có thể loại bỏ sẽ giảm thời gian kiểm duyệt so với ưu tiên việc ngắn. Ví dụ, xác nhận liên kết và phạm vi có thể chỉ hữu ích khi nhận đủ cả hai. Trong mô phỏng v8.5, hai loại xác nhận riêng lẻ giải quyết 372 và 42 cặp có chuẩn, kết hợp giải quyết 428, vượt tổng riêng lẻ 14. Phải so cả gói với từng nguồn đơn. Không mặc định phương pháp tham lam có bảo đảm tối ưu.

- So sánh cùng danh sách nguồn khả dụng, quyền và ngân sách giữa việc ngắn, lịch theo gói, SQL truy vấn cùng quan hệ, KG, thêm tín hiệu liên kết và LLM. Chỉ giữ LLM nếu chứng minh cải thiện trên tài liệu được phép dùng, ngoài bảng mẫu cố định, sau khi tính kiểm tra trích dẫn, chi phí và thời gian. Nguồn bị từ chối, trống hoặc mâu thuẫn đều tốn lượt.
- Khi kiểm tra riêng lợi ích tham chiếu chéo, tạo nhóm nghĩa vụ cần từ hai bước tham chiếu đã được người đọc xác nhận, đối chứng nhóm không cần tham chiếu. Bỏ từng cạnh dẫn đến định nghĩa hoặc ngoại lệ, so truy vấn đệ quy SQL và KG trên cùng thông tin. Chấm căn cứ bị bỏ sót, sai đối tượng và tiết lộ vượt quyền.
- Đo trên người thật bằng phân công ngẫu nhiên có đối trọng giữa phương pháp và người, tránh để một người gặp lại đúng hồ sơ. Đo thời gian chủ động trên toàn bộ hồ sơ được phân, độ chính xác, bỏ sót, số lần mở lại và căn cứ sai. Xác lập ngưỡng rủi ro trước khi xem kết quả. Không chấp nhận lợi ích thời gian nếu tăng bỏ sót vượt ngưỡng hoặc làm lộ dữ liệu ngoài quyền.
- Đóng băng phương pháp và tiêu chí trước đánh giá độc lập. Lấy mẫu theo hồ sơ gốc khi tính bất định và tính đến khác biệt giữa người duyệt. Kết quả dev ở đây chỉ tạo giả thuyết.

## Tái lập

Chạy từ thư mục gốc, với dữ liệu dev và các tệp kiểm tra phiên bản mà v8.5 yêu cầu. Hai lệnh đầu ghi lại các tệp JSON tổng hợp tại thư mục nghiên cứu. Không có tùy chọn chọn D4 hoặc gọi API.

```powershell
python -m research.bpic85_review.diagnostics
python -m research.bpic85_review.study
python -m pytest research/bpic85_review/test_review.py v85/test_study.py -q
```

[Chẩn đoán và lịch tra cứu](diagnostics.json) · [Kết quả theo kiểu che, mức che và hạt giống](replay.json) · [Kiểm thử](test_review.py)
