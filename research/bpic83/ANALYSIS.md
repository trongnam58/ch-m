# Kế hoạch phân tích BPIC 2017 v8.3

Chốt ngày 21-12-2026 sau khi đã xem dev. Phiên bản Git công bố trước lần mở D4 của chủ dự án là mốc đối chiếu. Đây là kế hoạch nội bộ. Việc đăng lên Git không chứng minh các bản sao khác chưa từng mở D4 và cũng không thay thế đăng ký nghiên cứu độc lập.

Căn cứ triển khai gồm [giao thức v8.3](../../v83/protocol.json), [quy ước chấm](../../v82/BENCHMARK.md), [pilot](../../v83/STUDY.md) và [hướng dẫn chủ dự án](../../BPIC83.md). Mã thực nghiệm tại `f4418980fb07d734c3657254c4ef8453cf66e0d1`. Giữ nguyên tất cả quy tắc, ngưỡng, trường quan sát, phương pháp, seed và loại trừ. Bất đồng giữa tài liệu bổ sung và mã đã khóa phải được ghi nhận trước khi diễn giải.

## Đối tượng và lần chạy

- 22 chỉ báo kỹ thuật R01–R22 trên nhật ký hồ sơ vay. Một đơn vị quan sát cơ sở là một cặp hồ sơ × quy tắc. Một hồ sơ có thể xuất hiện trong nhiều kịch bản. Đơn vị lấy mẫu lại là hồ sơ.
- 125 hồ sơ dev đã dùng khi phát triển. D4 chọn ban đầu 512 hồ sơ. Ghi các trường `sampled`, `eligible`, `shifted_aliases_removed`, `evaluated_cases` trong manifest chính thức. Chỉ dùng số cuối cho cỡ mẫu phân tích. Kiểm tra giao với dev, bản sao lệch thời gian và danh sách huấn luyện theo [bộ nạp](../../v52/release.py) khi chủ dự án mở tập.
- Lỗi mô phỏng dùng 5%, 10%, 20%, 30%, 50% và seed 401, 402, 403. Tách log sạch, 135 kịch bản chung F1–F9 và 90 kịch bản bổ sung. Độ nhiễu danh nghĩa không phải tỷ lệ lỗi thực. Giữ hồ sơ có danh tính mất toàn bộ sự kiện trong đánh giá. Khi không có cờ, phản ví dụ có nhãn xác định vẫn là bỏ sót.
- Chuẩn được suy ra bằng thuật toán trên log sạch, dùng chung một phần đặc tả với bộ kiểm. Việc so khớp đặc tả có thể làm kết quả cao hơn đánh giá bằng nhãn độc lập. Không suy từ đây ra tỷ lệ vi phạm pháp luật, số hợp đồng trái luật hoặc mức an toàn trong sản xuất.

## RQ1 · Sàng lọc có cải thiện khi mất dữ liệu?

**Chỉ số xác nhận chính duy nhất** là F1 của `screen` trừ F1 của `flag`, tính gộp các cặp chịu tác động có chuẩn nhị phân xác định trên F1–F9. `flag` gồm vi phạm kỹ thuật hoặc cờ gốc. `screen` bổ sung trường hợp R12 và R15 cần thẩm tra theo dấu hiệu của KG. Không đổi quyết định gốc. Tính phản ví dụ là lớp dương. TP là cờ trúng, FP là cờ lệch, FN là phản ví dụ bị bỏ sót.

F1 = 2TP / (2TP + FP + FN). Báo TP, FP, FN, precision, recall, cờ ngoài mẫu chấm, số hồ sơ riêng biệt và số lượt lặp. Mẫu số bằng 0 để trống. Gộp lượt khiến hồ sơ bị tác động thường xuyên đóng góp nhiều hơn. Báo theo quy tắc, mức, họ lỗi và lần lượt bỏ từng họ để thấy sự phụ thuộc này.

Bootstrap ghép 3.000 lượt, seed 601. Giữ cùng hồ sơ với toàn bộ quy tắc, lượt, dự đoán và đối chứng. Dùng phân vị 2,5% và 97,5% trên lượt hợp lệ. Chênh lệch nhân 100 ra điểm phần trăm. Ghi số lượt hợp lệ. Cận dưới dương ủng hộ cải thiện trên phép đo chính. Cận trên âm cho thấy giảm. Khoảng chứa 0 hoặc không ước lượng được thì chưa đủ bằng chứng cải thiện. Không đổi chỉ số chính sang nhánh tốt nhất sau khi xem D4.

Báo cả `github`, `kg_trace`, `sql_object`, `decision`, `hybrid`. Bộ phân loại GitHub của [repo đối chứng](https://github.com/kienquang/neuron_symbolic_MDE/tree/1310a415d62762b0df2e1bc46ebd0692ad97dd23) nhận AST quy tắc cho sẵn. Không thử khâu LLM sinh luật hoặc toàn bộ workflow của tác giả. Quy ước vòng đời và phạm vi đối tượng khác nhau. Hybrid dùng SQL khi KG mâu thuẫn và được đánh dấu thăm dò. Báo kiểm tra bỏ R12, bỏ R15 và bỏ cả hai dù kết quả thuận lợi hay bất lợi.

## RQ2 · Các bộ kiểm có phân biệt đúng offer?

Dùng bảng đối soát KG và SQL ghép cặp trên 8 quy tắc, SQL riêng cho 14 quy tắc còn lại. Tách sai khác kích hoạt, phạm vi, bằng chứng và trạng thái. Kiểm tra tổng mỗi nhóm lần lượt bằng 8 và 14 nhân số hồ sơ. Đây là phép đo nhất quán. Hai bộ kiểm có thể cùng sai khi chia sẻ giả định.

Dùng thêm 4 cặp mô phỏng R05, R07, R09, R16. Mỗi cặp có cùng hoạt động và thời điểm, chỉ chuyển liên kết một sự kiện gửi giữa hai offer. Công bố cả hai đầu cặp của từng bộ kiểm. Đây là kiểm thử cơ chế với đầu ra mong đợi theo đặc tả, không ước lượng độ chính xác ngoài thực tế. Không dùng riêng mức cải thiện của RQ1 để kết luận ưu thế của KG.

## RQ3 · Neural giúp gì ngoài lọc ký hiệu?

Che một liên kết, chỉ dùng sự kiện sớm hơn truy vấn và phiên bản truy vấn đã ẩn đối tượng. So sánh Top-1 trước ngưỡng từ chối giữa MLP và cách chọn offer gần nhất trên cùng tập ứng viên khả thi. Phân tích chính của câu hỏi phụ này là nhóm còn ít nhất hai ứng viên (`one_ambiguous`). Mẫu số gồm cả lượt có đích thật bị bộ lọc loại. Báo đích bị loại, tập rỗng, chỉ một ứng viên, lượt MLP thắng và thua. Dùng chuẩn OfferID ghi trong log và bootstrap theo hồ sơ có truy vấn đủ điều kiện, 2.000 lượt, seed 8001.

Đối chiếu thêm toàn bộ truy vấn, xếp hạng trước lọc, hoạt động cuối và bậc nhỏ nhất. Phép che chuỗi phụ thuộc đích thật chỉ dùng chẩn đoán. Với mất mã, mất lần tạo, mất hỗn hợp và mất đồng thời, báo số đúng, sai và từ chối trước và sau hai chính sách hoãn. Tách nhóm mất đích và còn đích. Tính tỷ lệ sai trong số đã gợi ý, số sai tránh được và số đúng bị hoãn trên mọi truy vấn. Không ghi gợi ý vào KG, thay đổi phán quyết hoặc điều chỉnh trọng số.

## RQ4 · Hệ thống nhận trách nhiệm đến đâu?

Báo số kết luận nhị phân chia cho mọi cặp trên log sạch và độ phủ trên tập có chuẩn xác định. Báo số quyết định sai chia số quyết định có thể chấm, số cho qua sai, số vi phạm tự động, chứng nhận đủ điều kiện và khối lượng đối soát. Khi không có quyết định, sai số có điều kiện là không xác định. Không tính trạng thái ngoài phạm vi là đạt.

Đếm mỗi cặp cần duyệt một lần theo hợp của hai nhóm cần tra cứu và cần đối soát nguồn. Tính chi phí mô phỏng trên cùng tập có giá ở từng ngân sách. Báo riêng yêu cầu tài chính chưa xác minh. Không quy lượt tra cứu ra tiền hay thời gian thực tế. Không đồng nhất cờ, phản ví dụ quan sát, kết luận, chứng nhận và hành động người duyệt.

## RQ5 · Người duyệt có làm tốt hơn khi nhận gợi ý?

Pilot BPIC83 tách hẳn D4. Chỉ số chính của pilot là `strata.dev.delta_equal_task.exact` nhân 100. Tính hiệu hỗ trợ trừ chỉ đọc log sau khi cho mỗi nhiệm vụ trọng số bằng nhau. Đúng trọn bộ đòi đúng trạng thái và một phương án bằng chứng, offer, hành động trọn vẹn. Giữ cả lượt sai và hết giờ (120 giây). Tách 16 câu dev và 4 câu mô phỏng. Báo thêm trọng số đều theo người, thời gian, năng suất, lỗi cho qua, bất đồng hai người đọc và tín hiệu chất lượng phiếu. Không điền thay người rút lui.

Ba người thử là quy mô thăm dò. Không coi 48 lượt dev là 48 người độc lập. Nghiên cứu xác nhận cần người và hồ sơ mới, tính cỡ mẫu theo biến thiên giữa người và nhiệm vụ, cùng tiêu chí an toàn được chấp thuận trước.

## Đối soát và báo cáo sai lệch

Chỉ RQ1 có quy tắc kết luận xác nhận. Các phân tích khác mô tả cơ chế, độ nhạy hoặc khả dụng, không điều chỉnh đa kiểm định để tuyên bố thắng nhiều phương pháp. Báo cả kết quả âm và bất định.

[Bộ đối soát dev](audit.py) phát lại đối chứng sạch, kiểm tra phân fold và tiền tố, tính lại 21 bộ TP/FP/FN và khoảng chính từ dự đoán. Dùng lại bộ sinh nhiễu, máy dự đoán, dữ liệu và nhãn nội bộ. Cách tính riêng giúp phát hiện lỗi chấm. Nó không cung cấp nhãn độc lập hay chứng minh cách ly vật lý giữa nhãn và dự đoán. Dữ liệu lịch sử có sổ lưu chung. Cần khai báo mọi tiếp xúc D4 trước đó.

Giữ mọi biên nhận kể cả khi lỗi. Ghi lý do, thời điểm và tác động của mọi thay đổi sau khi chốt. Nếu đã xem D4 để lựa chọn phương pháp, chuyển kết quả tương ứng sang thăm dò và dùng tập độc lập mới cho xác nhận. Lưu bản Git đã công bố và dấu SHA-256 riêng. Tệp `analysis.lock.json` kiểm tra thay đổi nội dung sau chuẩn hóa LF, không xác minh danh tính người công bố.
