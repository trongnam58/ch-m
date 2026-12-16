# BPIC2017 · Quyết định thiết kế v3 sau phản biện chéo

> Đây là biên bản trước khi triển khai. Xem [phiên bản đã khóa và hướng dẫn thực nghiệm v3](BPIC2017_WORKFLOW_V3.md) để biết kết quả kiểm thử, dữ liệu đối chứng đã bổ sung và phạm vi hiện tại.

**Đề xuất để chốt trước thực nghiệm.** Giữ v2 làm mốc so sánh. Thử nghiệm đầu tiên của v3 chỉ giải quyết câu hỏi bản ghi tạo nào thuộc đề nghị được chấp nhận, khi nào cần hỏi lại, và người duyệt cần tra chứng từ nào. Giữ riêng trạng thái của sáu thành phần pháp lý. Chưa đánh giá tập kiểm tra chính thức.

## 1. Kết quả đối chất giữa ba vai trò

| Đề xuất ban đầu | Phản ví dụ hoặc chất vấn | Quyết định |
|---|---|---|
| Tăng Top-K của MiniLM để tìm đủ bằng chứng | Nhóm kiến trúc chỉ ra B4 lấy giao với danh sách đã có của B3. Khi B3 mất mốc, mọi K đều mất mốc. Đối chứng tên hoạt động cho cùng chỉ số trên dev | Dùng liên kết đã xác minh làm cơ sở. So riêng xếp hạng gợi ý với cách khớp tên và thời gian |
| Tự điền OfferID khi chỉ thấy một offer đã trả | Nhóm kiểm duyệt đặt tình huống log bỏ sót sự kiện trả đúng. Nhóm kiến trúc tìm được 5 mốc trên dev để kiểm tra phản ví dụ này | Chỉ gợi ý. Yêu cầu xác minh định danh khi các khả năng còn lại dẫn đến kết quả khác nhau |
| Dùng D2 làm bằng chứng về suy luận | Nhóm phương pháp tái tạo toàn bộ nhãn dev bằng cấu trúc lô và đặc điểm dữ liệu thiếu | D1 và D2 là phép kiểm hồi quy. D4 cần thử cách đoán nhãn đơn giản trước khi chốt |
| Gộp mọi yêu cầu cùng vai trò | Một tài liệu có thể chỉ áp dụng cho một offer, một sản phẩm hay một giai đoạn | Gộp yêu cầu tìm tài liệu. Lưu phạm vi áp dụng riêng cho từng bằng chứng |
| Đếm số tác vụ xử lý mỗi giờ | Chính hệ thống quyết định cách chia tác vụ nên có thể làm tăng mẫu số tùy ý | Chấm số hồ sơ gốc hoàn thành đúng và đủ mỗi giờ, kèm lỗi có hại và bỏ sót |

## 2. Bằng chứng dev đã kiểm tra lại

Lệnh dưới đây đọc các tệp dev đã chuẩn bị trên máy dự án, kiểm tra mã băm, in số đếm tổng hợp và không ghi dự đoán. Cần thư mục `results/loan/workflow_v2` và `results/loan/qa_v2_dev` của [v2](BPIC2017_WORKFLOW_V2.md). Mã phân tích nằm tại [qa/probe_loan_v3_dev.py](../qa/probe_loan_v3_dev.py).

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -m qa.probe_loan_v3_dev
```

**D2.** Sau khi bỏ mã mẫu và thuộc tính phụ `auxiliary`, giữ biểu thức, chuỗi sự kiện và cờ đầy đủ lịch sử, có 176 nhóm lặp hai lần và 528 mẫu đơn. Cả 352 mẫu lặp đều là ENTAILED. Phép đoán đọc cả lô, so khớp các bản ghi, xét dữ liệu thiếu, loại biểu thức và sự hiện diện của hoạt động, rồi mới đối chiếu với nhãn. Kết quả đúng 352 ENTAILED, 352 BASELESS và 176 CONTRADICTED. Nó có dùng dấu thời gian để so trùng dữ liệu nhưng không tính thứ tự thời gian, khoảng cách hay ngưỡng nghiệp vụ. Đây là phép thử được thiết kế sau khi biết bộ sinh. Không có bằng chứng bộ kiểm v2 đã dùng mẹo này. Kết luận cần giới hạn ở thiết kế D2 dev khi được nhìn cả lô.

**Truy xuất trên 125 application thật.** Chỉ số SQL và KG trùng ở cả 12 kịch bản, gồm nhóm chung và nhóm nhiều offer. Khi thay bảng cosine MiniLM bằng quy tắc ưu tiên đúng tên `O_Create Offer`, giữ nguyên Top-3, thời gian, cách phá hòa và phép giao KG, toàn bộ số liệu theo kịch bản cũng trùng. Kết quả này chỉ áp dụng cho tác vụ truy xuất đang xét. Bảng tổng hợp không chứng minh mọi danh sách sự kiện đều giống từng dòng. Không có cơ sở khẳng định lợi ích của MiniLM trong tác vụ này.

| Phép thử tìm chủ offer đã che mã tại mốc chấp nhận | Một ứng viên | Nhiều ứng viên | Tổng |
|---|---:|---:|---:|
| Chọn dòng tạo mới nhất, riêng các mốc bị che trong E2 | 14/14 | 6/6 | 20/20 |
| Chọn dòng tạo mới nhất, che mã tại toàn bộ mốc dev | 50/50 | 10/14 | 60/64 |
| Chỉ gợi ý khi thấy đúng một chủ trên các dòng O_Returned trước mốc | 50 đúng | 9 đúng, 5 chưa rõ | 59 gợi ý đúng, 5 chưa rõ |

Cả bốn liên kết sai theo thời gian làm đổi tín hiệu điểm. Có 5 mốc với hai chủ O_Returned. Nếu cố tình ẩn mọi dòng trả của chủ đúng thì cả 5 chỉ còn một chủ quan sát được và sẽ bị gán sai nếu tự động tin nó. Đây là phản ví dụ được chọn có chủ đích. Không suy rộng 5/5 thành tần suất lỗi. Không suy rộng 59/59 thành bảo đảm an toàn. Hai phép thử E2 và che toàn bộ dùng chung hồ sơ.

**Khối lượng duyệt.** 1.008 dòng offer–khoản sinh 4.460 phần tử `review_tasks`, gồm 2.184 lượt xác minh ánh xạ cho 11 vai trò. Trong 71 yêu cầu liên kết có 127 lượt dẫn tới 82 cặp hồ sơ–sự kiện phân biệt. Số nhắc lặp cho thấy cơ hội tổ chức lại giao diện. Thời gian thực sự tiết kiệm phải được đo với con người.

## 3. Quy trình đề xuất

1. **Dựng lại KG từ dữ liệu người duyệt thực sự có.** Với phép thử che mã, biến đổi dữ liệu nguồn và cắt theo thời điểm truy vấn trước khi xây cạnh. Tách ID gốc để chấm. Loại mọi cạnh, khóa nút, trường trạng thái cập nhật muộn, tệp phụ và thông tin sau mốc có thể lộ đáp án. SQL và KG nhận cùng trường và cùng thời điểm quan sát.
2. **Tách liên kết đã xác minh và ứng viên.** Giữ điều kiện về nguồn, thời điểm, lifecycle, sở hữu và xung đột. Tín hiệu thời gian, O_Returned và độ tương đồng có thể tạo `CANDIDATE_FOR`. Chỉ xác nhận phạm vi khi có liên kết đáng tin cậy độc lập. Không tự điền liên kết chỉ vì còn một dòng. Khi dữ liệu không đủ phân biệt, hiển thị đồng hạng, cho phép chọn offer khác, chưa xác định hoặc xung đột.
3. **Kiểm tra phần kết luận còn đứng vững.** Với mỗi thành phần, xét những cách gán phù hợp với chứng cứ. Nếu một cách gán cho điểm 0 và một cách khác cho điểm dương, yêu cầu xác minh chủ. Nếu mọi cách gán đều cho cùng tín hiệu, chỉ báo tín hiệu đó dưới giả định tập khả năng đầy đủ đã được xác nhận. Nếu kênh còn thiếu, phải xét cả khả năng bản ghi thật chưa xuất hiện. Nếu dữ liệu mâu thuẫn tới mức không có cách gán hợp lệ, chuyển xử lý xung đột. Không suy ra danh tính, thời điểm giao kết hoặc kết luận pháp lý từ tín hiệu điểm.
4. **Đề xuất yêu cầu chứng cứ có ích.** Cấu hình các nguồn thay thế được chuyên gia chấp nhận bằng các điều kiện AND/OR. Xét các tập tài liệu có thể phân biệt những khả năng dẫn tới kết luận khác nhau. Bỏ tập có tập con đã đủ, giữ các lựa chọn tối thiểu theo bao hàm. Khi chi phí đã được xác định trước, ưu tiên lựa chọn ít tốn công. Nếu chưa biết có nguồn phù hợp, báo giới hạn của nguồn. Nhận tài liệu xong phải kiểm lại thời gian, hiệu lực, tính xác thực và liên kết.
5. **Giảm lặp trên giao diện.** Tách hàng đợi thẩm định ánh xạ theo nguồn, phiên bản, vai trò, sản phẩm và giai đoạn. Hiển thị yêu cầu theo hồ sơ và từng offer có liên quan. Lưu ngược các khoản bị ảnh hưởng, không tự áp dụng phê duyệt sang phạm vi khác. Duy trì kiểm tra ngẫu nhiên các hồ sơ không bị cảnh báo.

### Phiếu minh họa cho người duyệt

> Mốc chấp nhận có thể thuộc hai đề nghị. Dòng tạo của đề nghị A ghi 0, dòng tạo của B ghi điểm dương. Hãy đối chiếu mã giao dịch của lần chấp nhận với mã đề nghị và phiên bản trong hồ sơ nguồn. Nếu chưa đối chiếu được, giữ trạng thái chưa xác định. Ghi nguồn và thời điểm đã tra.

Nếu một bản ghi nguồn có định danh giao dịch đủ xác nhận chủ, không cần hỏi thêm bản ký chỉ để giải quyết chính liên kết đó. Một đánh giá tín dụng có căn cứ, một hợp đồng có hiệu lực và phạm vi áp dụng vẫn là các câu hỏi riêng. Không gọi bộ chứng từ là tối thiểu trước khi định nghĩa rõ mục tiêu, giả định và nguồn thay thế hợp lệ.

### Phạm vi sáu thành phần đang có

| Mục trong cấu hình | Việc có thể làm với log | Việc tiếp tục yêu cầu xác minh |
|---|---|---|
| 5(1), 6(1) | Ghi nhận lần gửi, trả và thứ tự | Chế độ sản phẩm, nội dung tài liệu, giao nhận và mốc ràng buộc |
| 8(1) | Truy dòng tạo đúng offer, đọc tín hiệu điểm, kiểm thứ tự các mốc quan sát | Ý nghĩa và phạm vi đánh giá, bằng chứng giao kết |
| 8(2) | Phát hiện yêu cầu tăng hạn mức | Hạn mức cũ/mới, hiệu lực thay đổi, lần đánh giá tương ứng |
| 11(1) | Báo kênh còn thiếu | Thông báo, thay đổi lãi suất và thời điểm áp dụng |
| 14(1) | Báo giới hạn thời gian quan sát | Chứng từ giao kết, nhận điều khoản và kênh thông báo sau giao kết |

Đây là phạm vi dữ liệu của [cấu hình hiện có](../configs/loan_evidence.json). Nhãn nghiệp vụ, vị trí bản ghi, yêu cầu chứng cứ và nhãn pháp lý là bốn đối tượng khác nhau. Chưa có cơ sở chấm phát hiện vi phạm trên sáu thành phần bằng log gốc.

## 4. Thiết kế D4 và tiêu chí ra quyết định

**D1 và D2** duy trì hồi quy, công bố cả các đối chứng đơn giản. **D3** đo độ phủ, trạng thái chưa xác định và số hồ sơ có cảnh báo. **D4** đề xuất dùng dấu vết thật có biến đổi kiểm soát để đo khả năng truy đúng nguồn, biết từ chối và hỏi đúng chứng cứ. Tách hoàn toàn phần thử nghiệm người dùng và chấm pháp lý.

- Chọn nguồn chưa dùng để phát triển. Loại nhóm dành cho kiểm tra độc lập bằng danh sách loại trừ do người quản lý dữ liệu giữ. Chia theo application trước khi tạo biến thể, giữ tất cả offer và biến thể của một hồ sơ trong cùng tập. Đóng băng tập luật, tập trường khả dụng, tiêu chí, seed, ngân sách và phép biến đổi. Giữ một số kiểu biến đổi chưa dùng khi phát triển.
- Dùng các tình huống mất mã, thiếu đồng thời mã và dòng trả, hoán đổi chủ, mất thời gian, xung đột điểm, nhiễu không liên quan, cắt đuôi lịch sử. Cân bằng nhiễu giữa các nhãn, che dấu hiệu tên tệp và mã gốc. Cấp từng truy vấn riêng. Kiểm tra trùng giữa các tập sau khi bỏ trường phụ. Thử cách đoán qua mã, số sự kiện, trường thiếu, danh mục và mẫu trùng.
- Tạo cặp hai lịch sử gốc có cùng quan sát nhưng chủ đúng khác nhau. Giữ hai lịch sử trong bộ tham chiếu và chỉ phát một đầu vào quan sát. **Đúng danh tính ẩn** và **đủ căn cứ để khẳng định danh tính** có hai nhãn riêng. Khi cả hai khả năng còn hợp lệ, không thưởng cho đoán trúng ngẫu nhiên. Dùng bộ chấm độc lập và kiểm thủ công các trường hợp biên.
- So cùng ngân sách cho các cách chọn theo hồ sơ, thời gian gần nhất, một chủ O_Returned, SQL, KG, KG kèm yêu cầu chứng cứ và tùy chọn neural. Đánh giá riêng ca nhiều offer, ca thiếu mốc, ca không có ứng viên đúng và ca chủ thật là offer cũ. Nếu lấy nhiều ca khó hơn phân bố gốc thì công bố từng tầng và trọng số khi gộp.
- Đo độ chính xác liên kết đã xác nhận, tỷ lệ xác nhận thiếu căn cứ, độ phủ quyết định, khả năng tìm đúng trong K ứng viên và số yêu cầu thừa. Chấm cả nhóm lẽ ra phải từ chối. Kiểm thử đối chứng bắt buộc phát hiện lỗi tự xác nhận ở cặp quan sát giống nhau. Báo riêng kết quả trên dữ liệu tự nhiên và biến đổi, tính bất định theo application gốc.
- Chỉ đưa MiniLM vào đường chạy chính khi có lợi ích đo được so với đối chứng phi neural mạnh ở cùng ngân sách và rủi ro. Nếu chưa có văn bản hay tên hoạt động đa dạng tạo tín hiệu phân biệt, giữ nó là nhánh đối chứng. Không dùng chính tập dev này để tuyên bố ưu thế.
- Lập tham chiếu mù cho đúng sự kiện và nguồn cần hỏi bằng người độc lập, phân xử bất đồng, cho phép nhiều tập chứng từ hợp lệ. Phân công chéo người duyệt, cân bằng độ khó và thứ tự, mỗi người chỉ thấy một phiên bản của một application. So giao diện gốc với v2 và v3 nếu đủ người. Tách người lập tham chiếu khỏi người tham gia thử nghiệm.
- **Chỉ số hỗ trợ chính** là số application giải quyết đúng và đủ mỗi giờ với ngân sách cố định. Tính cả hồ sơ chưa xong khi báo bỏ sót, theo dõi lỗi xác nhận nhầm và kiểm tra cả hồ sơ không gắn cờ. Chốt trước biên rủi ro chấp nhận được. Nếu mẫu nhỏ chỉ báo pilot. Nếu không có người tham gia chỉ báo chất lượng kỹ thuật. Chưa thể quy đổi số nhắc giảm thành năng suất.

## 5. Quyết định ưu tiên

1. Khóa câu hỏi, nguồn tham chiếu và các đối chứng D4 trước khi tối ưu thuật toán.
2. Làm thử liên kết offer cho một mốc chấp nhận, cờ xung đột, đề nghị chứng cứ và giao diện gộp việc. Giữ nguyên v2 và tách đầu ra v3.
3. Kiểm thử cặp quan sát giống nhau và đối chứng đơn giản. Chỉ mở rộng ra vai trò khác khi chứng minh được ích lợi hoặc tính an toàn.
4. Thử nghiệm hỗ trợ con người khi có tham chiếu độc lập. Tách nghiên cứu này khỏi nghiên cứu độ chính xác pháp lý.

## 6. Cơ sở phương pháp

Nghiên cứu của [Pegoraro, Uysal và van der Aalst](https://arxiv.org/abs/2009.14452) xét khả năng đánh giá tuân thủ trên dữ liệu sự kiện bất định bằng các cận. Ý tưởng phân biệt điều có thể xảy ra và điều có thể khẳng định có tiền lệ. [Gururangan và cộng sự](https://aclanthology.org/N18-2017/) minh họa cách dấu vết của quy trình tạo dữ liệu có thể giúp dự đoán nhãn khi thiếu phần đầu vào quan trọng. Đây là động cơ dùng đối chứng đoán nhãn đơn giản. Hướng cần kiểm chứng của dự án là liệu việc chỉ ra chứng cứ phân biệt các khả năng có tăng số hồ sơ xử lý đúng và đủ dưới cùng ngân sách hay không. Chưa xác lập tính mới qua một tổng quan có hệ thống.
