# BPIC2017 v3.2 · Phản biện thiết kế và tiêu chí nghiệm thu

**16/12/2026 · Đề xuất sau kiểm thử v3.1.** Ba agent phụ trách phương pháp nghiên cứu, suy luận và người duyệt đã phản biện chéo. [Báo cáo lỗi v3.1](BPIC2017_V31_POSTLOCK_QA.md) ghi nhận 17 ca chưa đạt. [Chương trình thử ý tưởng](../qa/probe_loan_v32_design.py) kiểm tra các giả thuyết dưới đây bằng dữ liệu tổng hợp và tùy chọn đọc hàng đợi dev. Bản chạy và khóa v3.1 giữ nguyên. Chưa thu kết quả từ người thật hay tập đánh giá chính thức.

## 1. Quyết định sau phản biện

**Câu hỏi nghiên cứu đề xuất** là với cùng chứng từ được phép mở và cùng ngân sách, khi nào hệ thống giúp người duyệt giải quyết đúng thêm hồ sơ, khi nào tiết kiệm được lượt tra, và khi nào có đủ lý do để dừng?

Giữ KG để lưu quan hệ, truy vết và phản chứng. Bộ kiểm symbolic kết luận theo dữ kiện được phép thấy. Thành phần neural chỉ đề xuất thứ tự ứng viên. Từng phần có đối chứng riêng. Chưa cần thêm LLM, đổi dataset hoặc đưa UML trở lại để sửa các lỗi đã thấy.

| Ý tưởng được tranh luận | Phản ví dụ hoặc giới hạn | Quyết định |
|---|---|---|
| Dựng hai hồ sơ thiếu thời gian và thiếu điểm để chứng minh phải hỏi khác nhau | Một chứng từ tạo có cả hai trường. Tách ra làm tăng chi phí giả tạo. | Dùng đúng các loại tài liệu mà hệ thống đã hỗ trợ. |
| Nếu tồn tại đường giải trong ngân sách thì hệ thống phải tìm ra | Khi chưa biết nguồn nào vắng, chính sách có thể phải tốn một lượt tìm thất bại. | Tách cận biết trước khỏi mức tối ưu dựa trên thông tin đã thấy. |
| Cứ thử đường dự phòng nếu còn đủ lượt để tìm ra chủ | Tìm được chủ nhưng hết lượt để mở điểm, trong khi điểm bị che trên mọi offer. | Kiểm tra khả năng hoàn tất **toàn bộ** yêu cầu trước khi mở. Báo riêng giá trị của tiến bộ một phần nếu mục tiêu cần nó. |
| Dừng ngay sau lần xác nhận cục bộ đầu tiên | Một nguồn chưa mở có thể phủ định liên kết. V3.1 dừng sớm và có thể từ chối phản hồi tiếp sau đó. | Chốt trước nguồn nào bắt buộc, phân biệt tín hiệu cục bộ với kết quả kiểm đủ phạm vi. |
| Gộp hai dòng cùng dấu để tránh chấm oan | 700 và 701 cùng dấu nhưng khác giá trị. Hai phiên bản hợp lệ cũng có thể phản ánh các thời điểm khác nhau. | Gộp theo nguồn, bản ghi, phiên bản, thời hiệu và giá trị chính xác. Xử lý rõ quan hệ thay thế. |
| Chỉ chặn người duyệt trích dẫn sự kiện tương lai | Dữ kiện tương lai vẫn có thể ảnh hưởng cách họ chọn offer. | Cắt dữ liệu trước khi tạo phiếu, tính tổng hợp và sinh HTML. |

## 2. Các phép thử đã chạy

### 2.1. Đo giới hạn của việc chọn chứng từ

Quy ước R là biên nhận, B là bản ghi nối sự kiện với giao dịch, S là offer đã ký có mã giao dịch, Cx và Cy là hai bản ghi tạo. Mỗi lần hỏi tốn một lượt kể cả khi không tìm thấy. Người chọn chỉ biết danh mục, ngân sách và kết quả các lần mở trước. Trong nhóm mô phỏng này, các nguồn hiện diện đều hợp lệ và nhất quán. Để giải quyết cần có **(R hoặc cả B và S) cùng với C của đúng offer**. Mọi điểm đều bị che ban đầu.

Thử đủ 256 cấu hình gồm hai chủ, bốn tổ hợp điểm 0 hoặc 700 và 32 tổ hợp hiện diện của năm tài liệu. Mỗi cấu hình có cùng trọng số để kiểm cơ chế. Tần suất này không mô tả BPIC2017. Các ô có dấu gạch chéo ghi **số ca giải đúng / tổng lượt mở** trên toàn bộ 256 cấu hình.

| Ngân sách mỗi ca | Lịch cố định tốt nhất, số ca | Checklist có dự phòng | Adaptive v3.1 | Tối ưu theo dữ kiện khả kiến | Biết trước kho, số ca |
|---:|---:|---:|---:|---:|---:|
| 2 | 32 | 64 / 384 | 64 / 384 | 64 / 384 | 64 |
| 3 | 64 | 64 / 384 | 64 / 576 | 64 / 384 | 80 |
| 4 | 64 | 80 / 608 | 80 / 608 | 80 / 608 | 80 |

**Có thể tiết kiệm 192/576 lượt trong hàng ngân sách 3 của mô phỏng**, giữ nguyên 64 ca giải đúng. [Hàm đề xuất v3.1](../src/loan_v31/acquisition.py#L129) sau khi R vắng vẫn thử B và có thể thử S. Lúc này còn hai lượt, trong khi đường B, S, C cần ba. Checklist mới chỉ tiếp tục nếu đủ ngân sách cho cả điểm. Mức giảm một phần ba chỉ áp dụng cho nhóm giả lập và mục tiêu hoàn tất nói trên. Chưa đo thời gian người thật. Phép mô phỏng hai lượt của v3.1 trên dev không tự động hưởng mức giảm này.

**Cách tính cận.** Với mỗi nhóm có lịch sử quan sát giống hệt, liệt kê mọi hành động hợp lệ và phương án dừng. Một hành động tách nhóm theo phản hồi công khai, gồm cả vắng tài liệu. Quy hoạch động chọn cây quyết định giải đúng nhiều nhất, nếu hòa thì ít lượt nhất. Không chọn hành động riêng cho từng kho khi chưa thể phân biệt chúng. Cận biết trước được phép chọn tập tài liệu tốt nhất riêng cho từng kho. Hai cận dùng để phân tích, không đưa nhãn hay phản hồi kín vào chính sách chạy thật.

- **Đối chứng âm** gồm sáu tình huống. Đúng một trong ba tài liệu R, B, S vắng, hai bản ghi tạo luôn có, hai chủ cân bằng. Với ba lượt, biết trước giải được 6/6, tối ưu khả kiến đạt 4/6 với 10 lượt. V3.1 đạt 4/6 với 14 lượt. Với bốn lượt, cả hai phương pháp khả thi giải 6/6 với 16 lượt.
- **Đối chứng dương** gồm tám tình huống. Có hai loại nguồn đã công bố. Loại thứ nhất thiếu R hoặc B, loại thứ hai thiếu R hoặc S. Trong mỗi loại có đủ hai chủ. Với ba lượt, bắt đầu bằng R giải 4/8 với 12 lượt. Bắt buộc cùng hành động đầu, sau đó tối ưu theo kết quả và loại nguồn, đạt tối đa 6/8 với 22 lượt. Bắt đầu bằng B ở loại một, S ở loại hai, rồi dùng R khi bước đầu trượt, giải 8/8 với 24 lượt. Checklist biết loại nguồn cũng làm được. Kết quả chỉ minh họa giá trị của thông tin về nguồn. Chưa xác lập BPIC2017 có sẵn hai loại nguồn như vậy.
- **Kiểm tra phạm vi** dùng hai kho chỉ khác S. Kho thứ nhất có S xác nhận x, kho thứ hai xác nhận y. R và Cx giống nhau. V3.1 dừng sau R và Cx, trả cùng `resolved POSITIVE`. Kết quả cục bộ giống nhau là hợp lý. Khi cần xác minh chéo, phải cho phép mở tiếp B và S, khi đó kho thứ hai cần chuyển xử lý mâu thuẫn.

### 2.2. Loại mẹo đoán vị trí dòng

Tạo 16 cặp. Chỉ hoán đổi EventID của hai dòng tạo, giữ nguyên điểm, thời gian, thứ tự trả và chủ chấp nhận. Sau khi xóa hai EventID, nội dung hiển thị của hai vế giống nhau từng byte. Tám cặp khác dấu phải đổi trạng thái. Tám cặp cùng dấu vẫn phải đổi dòng chứng minh. Một quy tắc tất định chỉ nhìn vị trí không thể trích đúng tập dòng ở cả hai vế một cặp.

B5 và B6 đều đúng 32/32 về chủ, trạng thái và tập dòng. SQL đúng 32/32 về chủ và trạng thái, chưa chấm tập dòng SQL. Phép thử dùng bảng xếp hạng giả lập cố định để kiểm chứng minh, chưa đo năng lực neural. Giữ thêm 40 cặp gốc và bản xen kẽ từ [bộ kiểm thử sau khóa](../qa/audit_loan_v31_postlock.py). Đếm kết quả theo cặp và nhóm biến thể theo hồ sơ gốc.

### 2.3. Dữ kiện sau mốc trên phiếu người duyệt

[Hàm tạo đầu vào cho nghiên cứu](../src/loan_v3/human.py#L158) giữ toàn bộ sự kiện. Trong 125 hồ sơ dev, có 64 hồ sơ đủ điều kiện và cả 64 có sự kiện sau mốc, tổng 151 dòng. Gồm 64 `A_Pending`, 56 `W_Validate application`, 23 `O_Cancelled` và 8 `W_Call incomplete files`. Có 13 hồ sơ hủy offer sau mốc. Với 12/13, lấy tập mã dòng tạo trước mốc rồi loại các mã bị hủy sau đó cho đúng một mã trùng offer được nhận.

Đây là nguy cơ nhìn trước nếu câu hỏi đặt tại mốc chấp nhận. Chưa có bằng chứng người tham gia đã dùng mẹo trên hoặc nhãn D4 bị lộ. Thử chỉ chiếu các trường sự kiện gốc đến mốc, sau đó sửa nội dung mọi dòng tương lai. Dữ liệu chiếu bất biến 64/64 và trạng thái kỹ thuật khớp bản lưu 64/64. Phép thử chưa bao gồm HTML, thông tin tổng hợp hoặc hồ sơ có nhiều mốc. Nếu nguồn không lưu thời điểm cập nhật điểm, chỉ mô tả đây là tái dựng hồi cứu theo thời gian sự kiện.

## 3. Đặc tả cho bản tiếp theo

### Đường đi của một hồ sơ

1. **Nạp dữ liệu.** Giữ bản nguồn bất biến. Tách khóa sự kiện, offer, giao dịch và tài liệu. Lưu ID gốc, nguồn, phiên bản, mốc hiệu lực, hồ sơ và vị trí trường. Phân biệt định danh của một lần ghi với định danh sự kiện nghiệp vụ.
2. **Chọn phạm vi.** Tạo một khung nhìn riêng cho từng mốc. Dùng thời điểm có thể biết dữ kiện nếu nguồn có lưu. Dòng không có giờ cần chính sách riêng, không dùng để chứng minh xảy ra trước. Che cả các bản sao, dòng bắt đầu, alias và thuộc tính suy ra được. Tính lại tổng hợp sau khi lọc. Chỉ cấp cho bên dự đoán phần được phép xem.
3. **Xây KG và kiểm tra symbolic.** Liên kết đã xác minh tách khỏi ứng viên. Lưu các mệnh đề về chủ, thời gian, điểm chính xác, dấu và tính nhất quán. Tách tình trạng thiếu chứng cứ, mâu thuẫn và không có mốc kích hoạt. Mỗi kết quả có tập dòng hoặc trường tài liệu làm cơ sở và danh sách nguồn bắt buộc chưa kiểm.
4. **Chọn lần tra.** Phân biệt tập dữ kiện tối thiểu còn thiếu (MMES), tài liệu có thể cung cấp chúng và cây quyết định khi phản hồi khác dự kiến. Một tài liệu có thể lấp nhiều chỗ trống. Bỏ đường tra khi ngay cả chi phí thấp nhất để hoàn tất cũng vượt ngân sách. Nếu dự kiến chỉ đạt tiến bộ một phần, báo riêng mục đích và lợi ích. Mọi quyết định chỉ dựa trên lịch sử được thấy.
5. **Kiểm lại và dừng.** Không tìm thấy chứng từ không chứng minh phủ định. Lưu lịch sử, kể cả lượt thất bại. Trả trạng thái cục bộ, phạm vi hoàn tất, nguồn chưa mở, phản chứng và lý do dừng. Với chế độ bắt buộc đối chiếu, R→x và B+S→y phải dẫn đến mâu thuẫn có đủ ba nguồn dù thứ tự mở khác nhau. Thiếu nguồn bắt buộc thì chuyển duyệt.
6. **Xuất phiếu và chấm.** Chỉ hiển thị thông tin theo vai trò. Người lập tham chiếu độc lập với gợi ý. Bộ chấm tái lập diễn biến từ dữ liệu bất biến, tính lại chi phí và kiểm tra chứng cứ theo phạm vi khai báo.

### Ma trận sửa và kiểm lại 17 ca

| Ưu tiên và số ca | Phần cần sửa | Điều kiện để coi là đã xử lý |
|---|---|---|
| P0 · 1 | [Thiết kế so sánh](../src/loan_v31/benchmark.py#L172) | Giữ báo cáo tự nhiên kể cả khi hòa. Thêm nhóm có cơ hội phân nhánh, nhóm vô nghiệm và cận tối ưu khả kiến. Không yêu cầu KG phải thắng. Tách `ranking_k` khỏi `read_budget` và thời gian. |
| P1 · 1 | [Sinh tình huống](../src/loan_v31/benchmark.py#L68) | Có cặp hoán đổi EventID, thứ tự xen kẽ, các cặp cùng dấu và khác dấu. Kiểm tra cả chủ và chứng cứ. Đối chứng theo vị trí thất bại khi thiếu thông tin phân biệt. |
| P1 · 3 | [Che theo vòng đời](../src/loan_v31/dataset.py#L38) và [gắn tài liệu](../src/loan_v31/acquisition.py#L59) | Một quy tắc nhận dạng chung cho chọn, che, gắn và kiểm. Dòng `start` không để lộ chủ, không biến `ZERO` thành `CONFLICT`. Nếu thật sự mơ hồ thì loại có lý do hoặc chuyển duyệt. |
| P1 · 2 | [Nối giao dịch](../src/loan_v31/acquisition.py#L95) | Cả hai mã là chuỗi hợp lệ, thuộc đúng hồ sơ, nguồn và bản chụp. Từ chối mảng, object, bool, số, chuỗi trống và mã không thuộc phạm vi. Kiểm tra cả cặp hợp lệ và cặp khác mã. |
| P2 · 3 | [Định danh](../src/loan_v31/evidence.py#L56), [đường tra](../src/loan_v31/acquisition.py#L142) và [cận chi phí](../src/loan_v31/acquisition.py#L267) | Khi EventID=e nối duy nhất đến OfferID=x, truy xuất `creation/e` giải được trong một lượt và cận cũng là một. Chỉ dùng quy ước bằng mã nếu nguồn cho phép. Đánh dấu tái sử dụng ID giữa các hoạt động theo quy ước đó. Dòng làm đổi trạng thái phải truy vết được trong phản chứng. |
| P2 · 1 | [Bộ chấm](../src/loan_v31/benchmark.py#L274) | Tái lập từ câu hỏi gốc, kho và giao thức đã khóa. Từ chối thiếu, thừa, lặp phương pháp, sai UID, lịch sử, chi phí, trạng thái hoặc chứng cứ. Không có ca vừa giải vừa chuyển duyệt. Không nhận số lượt dư âm. |
| P2 · 1 | [Số học](../src/loan_v31/evidence.py#L17) và [SQL](../src/loan_v3/experiment.py#L74) | Chốt miền điểm. Chuẩn hóa thập phân chính xác, lưu dạng văn bản chuẩn trong SQL khi cần, không ép sang REAL. Hai bộ kiểm cùng phân biệt 700 và 701, cùng coi 700 và 700.0 bằng nhau. Cùng xử lý hoặc cùng loại `1e-500` và hai số nguyên liên tiếp từ 2^53. |
| P1 · 2 | [Kiểm gold](../src/loan_v31/study.py#L35) | Đồng thuận sai `uncertain` phải đi phân xử. Thiếu ID không tự cho phép `conflict` chỉ có một dòng. Kiểm cấu trúc của mọi nhãn trước khi khóa. |
| P2 · 1 | [Chứng cứ tương đương](../src/loan_v3/human.py#L485) | Đổi vị trí dòng trùng hoàn toàn vẫn đúng 2/2 nếu cùng nguồn, hồ sơ, phiên bản, lần ghi, thời hiệu và nội dung. Chứng cứ khác nguồn hoặc chưa xác định cần phân xử riêng. |
| P2 · 2 | [Dữ liệu phiếu](../src/loan_v3/human.py#L455) | Thời lượng theo định dạng ASCII đã chốt, dương, hữu hạn và trong ngân sách còn lại. Từ chối `1__0__`. Dùng mã lý do theo nhãn và dẫn chứng. `unknown` không giải thích được một khẳng định chắc chắn. Giữ lại sai sót của người tham gia để phân tích. |

Các ca thiết kế được chuyển thành kiểm tra tính phân biệt của bộ mới. Giữ nguyên [bộ chẩn đoán v3.1](../qa/audit_loan_v31_postlock.py) làm mốc. Không thay đổi kết quả mong đợi của mốc cũ để làm xanh bộ kiểm thử.

### Những yêu cầu ngoài 17 ca

- **Người duyệt.** [Hàng đợi HTML](../src/loan_v3/queue.py#L362) cần mã sự kiện cho người được phép xem, chủ đã xác minh, dấu quan sát, nhất quán, phần thiếu, nguồn đã mở và lý do đề xuất. Trên phiếu mù, không đưa trường bị che vào JSON hoặc HTML, kể cả trong phần ẩn. Đổi phần đuôi tương lai và dữ liệu chưa mở thì toàn bộ nội dung khả kiến phải bất biến, gồm ID hiển thị, số đếm và gợi ý. Kiểm tra tệp sinh ra và thao tác trên trình duyệt.
- **Gold.** Hai người đọc độc lập, người thứ ba phân xử cả bất đồng và lỗi đồng thuận. `positive/zero` cần chủ, mốc và bản tạo hợp lệ trước mốc, đúng dấu và không bỏ qua phản chứng trong phạm vi. `uncertain` chỉ rõ trường thiếu cùng lý do chưa thể xác minh. `conflict` trích các mệnh đề đối lập. Khóa tập nguồn, lớp tương đương và quy tắc xử lý phiên bản trước khi phát phiếu. Không dùng dự đoán B5 để làm nhãn. Chấm riêng câu trả lời có căn cứ tại bước đó và việc hoàn tất toàn phạm vi. Khi có đường chứng minh mới, rà mù và báo phân tích độ nhạy riêng.
- **Đánh giá người thật.** Cùng hồ sơ và điều kiện cho hai nhánh qua người khác nhau. Mỗi người chỉ thấy một biến thể của mỗi hồ sơ gốc. Cân bằng thứ tự AB/BA và độ khó. Một cặp người chỉ đủ thử quy trình. Tách so sánh giao diện khỏi so sánh chính sách tra. Tính số hồ sơ đúng đủ mỗi giờ bằng 3.600 nhân số hồ sơ hoàn tất đúng chia tổng giây đã cấp, kể cả ca dở. Báo cả thời gian thực, số ca dở, mất dữ liệu và số ca bỏ lỡ. Tách đơn vị mốc khỏi đơn vị hồ sơ. Nếu không ai khẳng định, tỷ lệ thiếu căn cứ trên số hồ sơ đã khẳng định là `null`. Không suy ra an toàn từ việc luôn chuyển duyệt.
- **Sáu nghĩa vụ.** Báo riêng khả năng quan sát, điều kiện kích hoạt, nhiệm vụ chuyển duyệt và mẫu số theo từng khoản. Một nguồn hoàn toàn không có trong log được nêu rõ một lần. Điểm 0 hoặc thiếu dữ kiện không tự xác lập vi phạm. Đo độc lập việc xác minh offer và điểm, việc hỗ trợ người duyệt và việc đưa ra kết luận pháp lý.
- **Tái lập.** Bảy tệp v3.1 chưa được theo dõi và năm tệp đã stage khác bản chạy được liệt kê trong [báo cáo QA](BPIC2017_V31_POSTLOCK_QA.md). Đối chiếu danh mục bản phát hành với nội dung thực của Git trước khi khóa, thử cài từ bản sao sạch và chạy kiểm thử lẫn xác minh khóa. Giữ bản ZIP v3.1 riêng. Không thay đổi vùng stage khi thực hiện phản biện.

## 4. Thứ tự triển khai và điều kiện mở thực nghiệm

1. Bảo toàn v3.1. Chốt quy tắc nhận dạng, phạm vi dữ liệu được thấy, nguồn bắt buộc, số học, ngân sách, đơn vị đo và cách tính chuyển duyệt. Tạo bộ kiểm tra hợp đồng và các ví dụ phản bác trước khi sửa bộ chạy.
2. Sửa bước tạo khung nhìn, liên kết và bằng chứng phản bác. Kiểm tra rò thông tin trên cả bảng dữ liệu lẫn phiếu. Hoàn thiện bộ chấm độc lập và quy trình gold trước khi mời người thật.
3. Thêm kiểm tra khả năng hoàn thành theo ngân sách, đối chứng rẽ nhánh, phép so KG với SQL có khả năng giải thích tương đương và phép so B5 với B6 khi ẩn điểm. Giữ mọi tình huống đã quy định, kể cả tình huống hòa và thất bại. Báo chi phí cả lượt tìm không thấy. Không chọn tình huống theo phương pháp thắng.
4. Chạy lại ma trận trên bản mới, kiểm định độc lập khi thay đổi phần đuôi và nguồn chưa mở, kiểm thử giao diện và dựng từ bản sao sạch. Chốt trước chỉ số an toàn, phân tích theo cụm hồ sơ và người duyệt, cách lấy mẫu và quy trình phân xử. Sau khi khóa bản mới, người nghiên cứu mới chạy tập chính thức.

## Chạy lại chương trình thử ý tưởng

Từ thư mục gốc với môi trường Python của dự án. Bỏ `--dev` để chỉ chạy tình huống giả lập.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -m qa.probe_loan_v32_design --dev
```

Chương trình chỉ in số tổng hợp. Không cần gọi API, mô hình neural hoặc mở tập đánh giá chính thức. Các kết quả này là kiểm tra thiết kế, chưa phải bằng chứng về tính mới trên toàn bộ văn liệu hay hiệu quả thực địa.
