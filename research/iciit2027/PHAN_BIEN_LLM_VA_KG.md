# Giảm phụ thuộc quy tắc viết tay mà vẫn kiểm chứng được kết luận

Biên bản phản biện và đề xuất thử nghiệm trên nhánh `development/law-module`, mốc `46fee51` cùng các thay đổi LawKG và linking đang có trên máy. Các mục “đề xuất” bên dưới chưa được tích hợp. Không cần mở lại D4.

## Quyết định kiến trúc

Đưa LLM vào lúc chuẩn bị luật và từ điển quy trình. Mỗi lần đổi phiên bản, LLM soạn các phương án có trích dẫn. Mã xác minh cấu trúc, liên kết và hành vi trên ca thử. Người có thẩm quyền duyệt phần diễn giải. Khi kiểm hồ sơ, bộ máy dùng bản đã duyệt, lọc quyền và chạy cục bộ. LLM diễn đạt câu trả lời vẫn là tùy chọn. Một gợi ý chưa duyệt chỉ được chạy thử riêng.

Tách hai bài toán. Khi một quy tắc đã được duyệt, giữ liên kết cố định về nguồn để giải trình. Khi nhận yêu cầu nghiệp vụ mới, đánh giá hệ thống tìm căn cứ từ đầu. Chỉ bài toán sau mới đo được lợi ích tự truy xuất điều khoản.

## Các ý kiến đã làm thay đổi phương án

| Đề xuất ban đầu | Phản biện | Quyết định |
|---|---|---|
| Chọn vài khoản gần nhất rồi đi 1–2 bước trên đồ thị | Trượt khoản gốc thì không tìm lại được. Tham chiếu cấp điều và cạnh sai có thể vừa làm thiếu vừa làm thừa | Lập chỉ mục toàn văn, dùng xếp hạng để ưu tiên đọc. Theo hết các phụ thuộc bắt buộc đã duyệt của kết luận, phát hiện chu trình |
| Nhờ LLM sinh quy tắc chạy ngay | Câu trích đúng vẫn có thể đảo chủ thể, đổi quyền thành nghĩa vụ hay bỏ điều kiện | LLM chỉ sinh dữ liệu có kiểu trong danh sách phép toán cho phép. Bộ biên dịch và ca kiểm thử kỳ vọng được xây độc lập |
| Gắn nhãn trực tiếp hay một phần cho mỗi loại hoạt động | Gửi A có thể chứng minh việc gửi A, chỉ gián tiếp liên quan nội dung A và không chứng minh gì cho B | Gắn mức bằng chứng vào từng mệnh đề, hoạt động và đối tượng. Kiểm tra mã, nguồn, lifecycle, thời gian |
| Mỗi cách đọc mới phải có phản ví dụ tối thiểu | Tìm không thấy trong ngân sách hữu hạn chưa chứng minh hai cách đọc giống nhau | Một ca hợp lệ là đủ để chỉ ra khác biệt. Nếu chưa tìm thấy, giữ nguồn và ghi chưa phân biệt được |
| Xin chứng từ rẻ nhất trước | Biên nhận của A không giải quyết được câu hỏi về B. Một yêu cầu còn có thể tiết lộ sự kiện ẩn | Lọc theo quyền, đối tượng và khả năng thay đổi quyết định trước. Sau đó mới tối ưu chi phí |

## Bằng chứng kiểm tra trực tiếp

- [Đồ thị luật](../../data/processed/loan_policy_2008_48.json) có 92 đơn vị có nội dung trực tiếp gồm 79 khoản, 10 điều và ba phụ lục. Có 64/189 cạnh `REFERS_TO` đi tới nút không có văn bản trực tiếp. Đó có thể là điều cha hợp lệ, cần tìm các khoản con. Không nên coi cả 64 cạnh là lỗi.
- [Nguồn của LawKG](../../lawkg/source.py#L29) đưa Art25(2) vào danh sách dẫn đến Art5(1). Trong văn bản, số 5a ở đây thuộc Quyết định 1999/468/EC. Đồ thị nối nhầm về Art5 nội bộ và cũng nối Art8 nội bộ. Ngược lại, Art7 dẫn Điều 5, 6 ở cấp cha và giới hạn theo chủ thể. Cần giữ cả điều kiện và phần trách nhiệm còn lại khi xét phạm vi. Đây là ca kiểm thử truy vết văn bản. [Chỉ thị trong EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=celex%3A32008L0048), [Điều 7](https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX%3A02008L0048-20180101#page=12).
- [Bước rút quy phạm](../../lawkg/extract.py#L120) và [bước nối](../../lawkg/extract.py#L155) chưa truyền các khoản dẫn ngược vào yêu cầu. [Đồ thị](../../lawkg/graph.py#L28) chỉ gắn quan hệ có thể giới hạn. Cần phân biệt “tham chiếu” với “ngoại lệ đã xác minh”.
- [Lời nhắc nối sự kiện](../linking/llm.py#L21) đòi hoạt động tự chứng minh sự kiện. [Bản chốt AI](../linking/CHOT-NOI-SU-KIEN.md) nhận cả dấu vết một phần. Khi cho mô hình xem mô tả, bốn mục rõ khớp 4/6 liên kết tham chiếu, bốn mục một phần khớp 5/9, 28 mục trống phát sinh hai liên kết. F1 46,15% chỉ mô tả mức khớp theo hai tiêu chí chưa đồng nhất. Nhãn hiện ở cấp sự kiện, chưa đủ để chấm độ mạnh từng liên kết.
- Trên bản nháp cục bộ, `review.every_reading` tạo sáu cách đọc chạy được từ ba quy phạm. Cả sáu đều có `gaps`. [Hàm trả kết quả](../../lawkg/readings.py#L127) chưa tách “đúng thứ tự hoạt động” khỏi “đủ bằng chứng cho nghĩa vụ”. [Lệnh join](../../lawkg/__main__.py#L85) chỉ in đối chiếu một câu cho R07.

## Sáu phần cần xây

| Việc | Đầu ra của LLM khi cần | Phần kiểm chứng và điều kiện dừng |
|---|---|---|
| Tìm căn cứ | Xếp lại ứng viên, trả ID và đoạn hỗ trợ cho từng mệnh đề | Đầu vào mù không có mã quy tắc, số điều, đoạn đáp án, cạnh nối thủ công hay nhãn. Cho phép không có căn cứ. Cùng ngôn ngữ hoặc cùng bản dịch giữa các đối chứng |
| Đọc ngoại lệ | Đề xuất quan hệ định nghĩa, điều kiện, giới hạn, ngoại lệ và chủ thể | Định danh gồm văn bản, phiên bản, điều, khoản, đoạn. Tách cạnh nháp và đã duyệt. Không suy ra ngoại lệ chỉ từ cạnh dẫn. Nếu phụ thuộc bắt buộc chưa xác định, chỉ để ngỏ kết luận liên quan |
| Đề xuất cách hiểu | Nêu giả định thay đổi, căn cứ và dự đoán ca phân biệt | Giữ dữ kiện cố định khi so cách đọc. Giữ cách đọc cố định khi thay bằng chứng. Tách chưa biết, không áp dụng, đạt và vi phạm. Có thể tồn tại nhiều nguyên nhân cùng lúc |
| Soạn quy tắc | Khai báo chủ thể, loại quyền hoặc nghĩa vụ, phạm vi, kích hoạt, điều kiện, ngoại lệ, thứ tự, thời hạn và bằng chứng cần có | Hỗ trợ trước hai dạng sẵn có của LawKG. Từ chối dạng ngoài khả năng. Kiểm bằng ca độc lập, người duyệt phê chuẩn, lưu phiên bản. Không thực thi SQL hay Python do LLM viết |
| Nối sự kiện | Đề xuất bằng chứng trực tiếp, một phần, không quan sát được hoặc chưa rõ cho từng mệnh đề | Mã offer phải hợp lệ và có nguồn duy nhất. Thiếu mã không được nối. Thiếu mốc không mặc định có thứ tự. Mệnh đề về nội dung cần nguồn xác minh riêng |
| Xin thêm bằng chứng | Soạn mẫu yêu cầu cho từng loại thiếu và căn cứ liên quan | Lúc chạy chỉ điền mẫu đã duyệt bằng dữ kiện được xem. Chọn tập yêu cầu đủ phân biệt các kết quả còn khả dĩ nếu có. Khi không đủ quyền, đề xuất đầu mối phù hợp, giữ kín sự kiện ẩn |

**Chi phí duyệt.** Với tập phương án nhỏ, thử lần lượt các tập chứng từ được phép. Loại yêu cầu trùng hoặc không thể làm thay đổi kết quả. Chọn tập đủ có chi phí thấp nhất theo chi phí thực đo, hoặc đếm số yêu cầu khi chưa có chi phí thực. Nếu không có tập đủ, báo phần còn thiếu. Không dùng số lượng yêu cầu thay cho số phút tiết kiệm.

## Thử trước ở R07

Đã chạy trực tiếp với hai offer có nguồn A và B, sự kiện gửi xảy ra trước chấp nhận, mọi hoạt động hoàn tất. So [SQL](../../v90/core/sql.py#L90), [biến thể Q1](../../openlaw/questions.py#L46) và bản nháp `Art5(1).N1.C1`. Kết quả chỉ mô tả quy ước kỹ thuật của từng bộ kiểm.

| Dữ liệu giả lập | SQL mặc định | SQL với Q1 nhận online | LawKG hiện tại | Hành động đề xuất |
|---|---|---|---|---|
| A gửi online, B gửi thư, A được nhận | Vi phạm | Đạt | Đạt | Hỏi về kênh gửi của A một lần ở cấp chính sách |
| A và B đều gửi thư, A được nhận | Đạt | Đạt | Đạt | Xác nhận thứ tự, vẫn cần tài liệu nếu hỏi về nội dung |
| Chỉ B gửi thư, A được nhận | Vi phạm | Vi phạm | Vi phạm | Không mượn B. Chỉ báo thiếu dấu vết của A nếu chưa xác minh độ đầy đủ |
| Mã của lần gửi và lần nhận đều thiếu | Chưa rõ | Chưa rõ | Đạt | Chặn ghép mã thiếu, xin nguồn đối chiếu mã |

Các ca bổ sung cần khóa trước khi sửa:

1. Ẩn lần gửi online của A. Không được biến thiếu quyền thành lời khẳng định vi phạm. Đổi sự kiện ẩn, giữ phần nhìn thấy giống nhau thì gợi ý thông thường phải giống nhau.
2. Đổi nội dung, thời gian và số lần gửi của B. Kết luận về A không đổi khi các sự kiện liên quan tới A giữ nguyên.
3. Thêm biên nhận gửi A nhưng vẫn thiếu nội dung tài liệu. Không xin lại biên nhận, không xác nhận đủ thông tin.
4. Bỏ cạnh Art7 nhưng giữ văn bản. Quét nguồn độc lập phải báo thiếu phụ thuộc. Thêm liên kết giả từ Art25(2) không được đổi phán đoán về Art5.
5. Có hai cách đọc nhưng chỉ khác nhau ở lịch sử thời gian bị thiếu. Nếu không có lịch sử cố định nào phân biệt, ưu tiên xin mốc thời gian.
6. Xóa nguyên offer và mọi dấu vết của nó. Không tự tạo offer. Nếu không có danh mục độc lập, chỉ phát biểu trong phạm vi log quan sát được.

## Thiết kế quyết định giữ hay bỏ LLM

1. So truy xuất BM25, BM25 + KG, BM25 + LLM và BM25 + KG + LLM. Thêm quét toàn bộ 92 đơn vị với bảng quan hệ cùng thông tin. Giữ cùng đầu vào, số ứng viên cuối và ngân sách người đọc. So thêm đồ thị bị bỏ cạnh quan trọng để kiểm tra sự phụ thuộc. Nhãn khoản chuẩn chỉ đi vào bước chấm và nhánh được cấp sẵn căn cứ để xác định nơi phát sinh lỗi.
2. Chia theo nhóm nghĩa vụ có chung điều kiện thiết yếu, không chia ngẫu nhiên các câu diễn đạt tương tự. Gồm cả tình huống không có khoản liên quan. Đánh giá tìm khoản bằng Recall@k, F1 theo vai trò và tỉ lệ tìm đủ toàn bộ căn cứ bắt buộc. Cho phép nhiều bộ căn cứ tương đương do người duyệt xác nhận.
3. Chấm khâu sinh quy tắc bằng số nghĩa vụ có thể chạy đúng mà không sửa mã trên tổng số nghĩa vụ thử, tính cả trường hợp không biên dịch. So bộ mẫu, LLM soạn thô và LLM có kiểm chứng. Dùng ca sai có chủ ý về chủ thể, điều kiện, chiều thời gian và ID. Chấm riêng chi phí duyệt và lỗi khẳng định vượt bằng chứng.
4. Chấm gợi ý bằng số lượt cần duyệt, số yêu cầu vô ích, số trường hợp làm rõ được và sai sót còn lại ở cùng ngân sách. So với mẫu cố định. Dừng phát hành nếu có ca ghép sai đối tượng hoặc gợi ý thường thay đổi do dữ liệu ẩn. Các cổng này là kiểm thử hồi quy hữu hạn.
5. Thử kỹ thuật trên dev và tình huống giả lập. Khóa giả thuyết trước khi dùng bộ tình huống độc lập mới. D4 đã mở. Không dùng lại D4 làm xác nhận mù. Khi chưa có người duyệt độc lập, chỉ báo tính chất kỹ thuật và mức khớp tham khảo.

**Điểm dừng.** Sau R07, thử một quy tắc khác về loại bằng chứng như R17. Nếu muốn xác nhận khả năng mở rộng, chọn thêm nghĩa vụ chưa dùng để thiết kế, có ca ngoài phạm vi log. Chỉ giữ LLM tại bước cho lợi ích đo được ở cùng ngân sách và rủi ro. Nếu bảng quan hệ cho cùng kết quả, mô tả KG như công cụ truy vết và bảo trì, chưa tuyên bố ưu thế về độ chính xác.

## Vị trí của đóng góp khoa học

Truy xuất điều luật tận dụng cấu trúc đồ thị đã có tiền lệ. [Finding the Law, EACL 2023](https://aclanthology.org/2023.eacl-main.203/). Việc dùng các tình huống khiến hai bản hình thức hóa cho quyết định khác nhau đã được nghiên cứu trên các quy định EU. [By Their Fruits You Will Know Them, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.2011/). Việc hỏi bổ sung khi áp dụng quy tắc thiếu dữ kiện cũng có nghiên cứu trước. [ShARC, EMNLP 2018](https://aclanthology.org/D18-1233/).

Câu hỏi nên kiểm định là liệu có thể chọn đúng giữa hỏi về quy tắc, xin bằng chứng và chuyển người đủ quyền để giảm số việc người duyệt phải làm, trong khi kiểm soát bỏ qua vi phạm và thông tin người nhận có thể suy ra. Chưa có kết quả xác nhận cho giả thuyết này.
