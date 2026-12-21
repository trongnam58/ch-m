# Đã đủ viết bài hội nghị về quyền nhận giải thích chưa?

Đánh giá ngày 21-12-2026 · [Hướng đã chốt](DIRECTION.md) · [22 công trình đối chiếu](related_work.csv) · [Nhật ký tìm kiếm](search_log.csv) · [Đối chứng mới](proof_comparison.json)

**Đủ để viết bài nghiên cứu đang triển khai hoặc poster. Chưa đủ bằng chứng cho bài nghiên cứu đầy đủ tuyên bố giải pháp tốt hơn các phương pháp hiện có.** Đề tài có một vấn đề đo được. Một người có thể được xem kết quả nhưng thiếu quyền xem đủ căn cứ. Ngay cả việc cho biết kết quả cũng có thể tiết lộ một dữ kiện được bảo vệ. Cần đặc tả chính sách trước khi gọi tình huống thứ hai là vi phạm.

## Những nhóm đã làm gần nhất

| Nhóm và nguồn | Đã làm được gì | Hệ quả cho dự án |
|---|---|---|
| [Dinesh, Joshi, Lee & Sokolsky, DEON 2008](https://link.springer.com/chapter/10.1007/978-3-540-70525-3_10) | Kiểm tra quy định trên vết thực thi bằng logic thời gian mở rộng, có dẫn chiếu điều kiện và ngoại lệ. | Đã có tiền lệ trực tiếp cho đóng góp A. Cần đo khi nào dẫn chiếu thay đổi nghĩa vụ hoặc bằng chứng được phép công bố. |
| [Ju & Lee, Findings of EMNLP 2026](https://aclanthology.org/2026.findings-emnlp.776/) và [Chung và cộng sự, GraphCompliance v2, arXiv](https://arxiv.org/abs/2510.26309v2) | RefWalk truy xuất qua dẫn chiếu và gán nguồn từng quy định. GraphCompliance ghép đồ thị chính sách với đồ thị ngữ cảnh. | Nêu hai công trình làm tiền lệ kiến trúc. So sánh truy xuất riêng với phán quyết trên hồ sơ. |
| [Huynh, Tsakalakis, Helal, Stalla-Bourdillon & Moreau, 2021](https://doi.org/10.1145/3436897) và [hệ thống minh họa](https://explain.openprovenance.org/) | Ghi nguồn gốc quyết định cho vay, phân loại giải thích theo đối tượng nhận và mục đích quản lý, có nguyên mẫu. | Gần nhất về miền ứng dụng. Đóng góp B cần vượt qua việc tạo nội dung theo vai trò. Công trình này giải thích quyết định cho vay, dự án giải thích kết quả kiểm tra quy trình. |
| [Leida và cộng sự, 2019](https://link.springer.com/article/10.1007/s13740-019-00106-2) và [Danger và cộng sự, 2015](https://doi.org/10.1016/j.future.2015.01.014) | Lần lượt lọc luồng sự kiện theo quyền và lịch sử từng hồ sơ, tạo bản xem đồ thị nguồn gốc theo giới hạn truy cập. | Phải có đối chứng mạnh hơn chỉ che tên hoặc trường nhạy cảm. |
| [Alrabbaa và cộng sự, LPAR 2020](https://arxiv.org/abs/2004.08311) và [Hu & Sintos, ICDT 2024](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.ICDT.2024.24) | Tìm chứng minh nhỏ trong logic mô tả và cơ sở dữ liệu con nhỏ nhất bảo toàn kết quả truy vấn. | Phải nêu rõ tối thiểu theo số sự kiện phân biệt, số quyền xin thêm hay rủi ro tiết lộ. Ba mục tiêu này có thể cho ba đáp án khác nhau. |
| [Cima và cộng sự, IJCAI 2020](https://www.ijcai.org/proceedings/2020/248), [IJCAI 2024](https://ijcai.org/proceedings/2024/366) và [Bonatti và cộng sự, Artificial Intelligence 2025](https://doi.org/10.1016/j.artint.2025.104402) | Kiểm soát truy vấn để hạn chế suy luận, xét khả năng phân biệt dữ liệu, điều người dùng được biết và chuỗi câu trả lời. | Đây là họ phương pháp đối chứng gần nhất cho đóng góp C. Cần so sánh cả quyền biết nhãn và quyền biết căn cứ, kể cả qua lịch sử truy vấn. |
| [Mozafari Mehr, de Carvalho & van Dongen, 2023](https://www.tdp.cat/issues21/tdp.a456a22.pdf) và [Nguyen, Sei, Tahara & Ohsuga, Journal of Computer Security 2026](https://doi.org/10.1177/0926227X261421496) | Kiểm tra việc xử lý dữ liệu trong quy trình đã diễn ra, gồm mục đích hoặc chính sách ABAC. | Tách quyền của người đã thao tác trong log khỏi quyền của người đang yêu cầu giải thích. |

Trong các nguồn đối chiếu, chưa xác minh được một công trình bao trọn cùng loại quyết định trên event log, đầy đủ căn cứ qua điều khoản phụ thuộc, lựa chọn lại bằng chứng theo quyền và kiểm soát suy luận từ cả chuỗi phản hồi. **Chưa thể suy ra tuyên bố “đầu tiên”.** Độ tin cậy cao về tiền lệ từng phần, hạn chế về tính duy nhất của tổ hợp.

## Kiểm tra sức nặng của số liệu hiện tại

Các số sau thuộc [phép thăm dò cũ](README.md) và [phép so sánh mới](proof_comparison.py). Dữ liệu gồm 125 hồ sơ dev, 22 chỉ báo kỹ thuật và quyền mô phỏng. Không mở D4.

### A. Tham chiếu chéo

Khi chấm đúng cả đáp án và nguồn trên 47 câu cần hai bước, KG và SQL cùng đạt 41/47, tra cứu phẳng đạt 2/47. Đây là câu hỏi v6.4, dùng đáp án phụ thuộc cùng bản đồ thị. Bỏ 189 cạnh tham chiếu lúc chạy làm đổi ngữ cảnh của 12/22 quy tắc nhưng không đổi quyết định nào trên 2.750 cặp hồ sơ và quy tắc. Tri thức có sẵn trong đặc tả vẫn còn. Chưa có bằng chứng tăng độ đúng của phán quyết nhờ suy luận động qua điều khoản.

### B. Chọn bằng chứng theo quyền

So sánh ghép cặp trên 1.029 kết luận kỹ thuật đạt hoặc vi phạm. Cách cố định chọn chứng minh khi có toàn quyền rồi chỉ phát hành nếu người nhận được xem toàn bộ. Cách chọn lại dùng [bộ chiếu v8.0](../../v80/explain.py#L78) trên cùng hồ sơ với cùng quyền. Mỗi ô đếm số kết luận được công bố kèm đầy đủ bằng chứng theo bộ kiểm hiện tại.

| Xác suất cho xem mỗi sự kiện | Chọn cố định | Chọn lại theo quyền | Số lượt tăng thêm |
|---|---:|---:|---:|
| 25% | 79 | 79 | 0 |
| 50% | 265 | 265 | 0 |
| 75% | 596 | 596 | 0 |

Chỉ **2/1.029** cặp có nhiều đường trong ít nhất một nhóm bằng chứng do [bộ sinh hiện tại](../../v80/core.py#L163) trả về. Cả hai thuộc R15, ở hai hồ sơ khác nhau. Với phạm vi đường hiện có, mức cải thiện tối đa của việc chọn lại cho một chính sách trên toàn mẫu chỉ khoảng **0,19 điểm phần trăm**. Giới hạn này có thể do dữ liệu hoặc cách liệt kê đường. R21 chiếm 18 trong 26 lượt cùng đạt nhưng thiếu căn cứ công bố. [Mỗi sự kiện kích hoạt R21 chỉ tự làm chứng cho mình](../../v62/proof.py#L53), nên R21 phù hợp để thử tình huống phải giữ lại bằng chứng, R15 phù hợp để thử tìm đường thay thế.

**Kiểm thử có chủ đích.** Trên hai hồ sơ R15, lần lượt ẩn một sự kiện thuộc chứng minh cố định. Bộ chọn tìm được chứng minh mới ở 4/6 lượt, có ít nhất một lần thành công trên mỗi hồ sơ. Không dùng 4/6 làm ước lượng hiệu quả triển khai. Một lần liệt kê hết các tổ hợp được cho phép ở ba mức trên chưa tìm thấy trường hợp có thể giảm thêm số sự kiện so với bộ chọn. Đây là kiểm tra trên tập ứng viên nội bộ, chưa bảo đảm tối ưu toàn cục cho mọi hồ sơ.

### C. Bảo vệ thông tin suy ra

Lọc log rồi tính lại làm đổi 1.097/2.750 trạng thái ở mức 50%. Trong 291 cặp cùng đạt ở hai cách tính, 26 cặp thiếu căn cứ trọn vẹn được phép công bố. Hai số đó phản ánh sự khác biệt giữa tính quyết định và quyền giải thích. Không thể quy chúng thành số lần rò rỉ.

Cặp R12 giả lập cho hai nhãn khác nhau khi thay đổi một cuộc gọi bị ẩn. Nếu quyền cho xem nhãn đã được cấp, đây có thể là hành vi hợp lệ. Nếu cần giữ kín sự tồn tại của cuộc gọi, hệ thống phải giới hạn cả nhãn, lý do từ chối, số lượng và gợi ý. Chỉ một cặp R12 chưa đo được hiệu quả của cơ chế bảo vệ mới.

## Đề xuất cho bài đầu tiên

**Tên làm việc** — *When a Compliance Verdict Is Visible but Its Evidence Is Restricted: A Study of Event-Log Explanations.*

Một câu hỏi xuyên suốt là với cùng chính sách bảo vệ, có thể tăng bao nhiêu câu trả lời đúng và đủ căn cứ cho người được phép biết? Dùng quan hệ pháp lý để xác định căn cứ bắt buộc. Đặt việc chọn và kiểm soát công bố bằng chứng ở trung tâm.

**Một kết quả có thể hình thức hóa.** Xét một nhóm hữu hạn các hồ sơ mà chính sách yêu cầu người nhận không được phân biệt, với cùng lịch sử quan sát và cùng câu hỏi. Với mỗi hồ sơ, liệt kê những phản hồi công khai vừa trung thực, vừa đủ căn cứ, vừa được phép. Với bộ trả lời tất định, muốn trả lời đầy đủ cho cả nhóm và giữ các phản hồi giống nhau thì phải có ít nhất một phản hồi chung cho mọi hồ sơ. Điều kiện cũng đủ trong mô hình một lượt này vì có thể chọn cùng một phần tử từ giao theo thứ tự cố định. Nếu giao rỗng, cần xét mức công bố thấp hơn trên cả nhóm. Việc một hồ sơ bị từ chối trong khi hồ sơ khác được trả lời cũng có thể tiết lộ bí mật.

Đây là điều kiện kiểm tra cho một mô hình giới hạn. Cần định nghĩa phản hồi theo những gì người dùng thực sự quan sát được, bao gồm các bí danh có thể liên kết qua nhiều lượt. Không nhập nhằng với định nghĩa tồn tại một cơ sở dữ liệu thay thế của [Cima và cộng sự](https://www.ijcai.org/proceedings/2020/248). Chưa có bằng chứng rằng riêng nhận xét về giao tập là mới.

### Những việc quyết định khả năng nộp bài đầy đủ

1. **Đặc tả quyền độc lập với bộ kiểm.** Chủ thể, mục đích, sự kiện và thuộc tính được đọc, kết luận được phép biết, bí mật phải giữ và tri thức nền. Phân biệt dữ kiện được phép suy ra với dữ kiện bắt buộc che. Không dùng trường người thực hiện làm bằng chứng duy nhất về quyền hiện tại.
2. **Thiết kế hai tập tách biệt.** Giữ mẫu tự nhiên để ước lượng tần suất. Tạo riêng bộ thử có nhiều chứng minh hợp lệ, trường hợp bắt buộc từ chối, ngoại lệ pháp lý làm đổi kết luận, cặp cùng nhãn nhưng khác căn cứ và chuỗi truy vấn. Kiểm tra độc lập quy tắc cùng đáp án, tách theo hồ sơ gốc trước khi sinh biến thể. Mọi tuyên bố về tính đúng pháp lý cần người có chuyên môn xác nhận.
3. **So sánh công bằng.** Lọc trước khi kiểm, kiểm rồi che bằng chứng cố định, tìm lại đường theo quyền, kiểm soát suy luận chỉ trên nhãn, kiểm soát trên cả lời giải thích và lịch sử. Giữ chung chính sách và khả năng nêu căn cứ. Đối chiếu KG với SQL có cùng quan hệ nếu tuyên bố lợi thế của KG. Không gọi biến thể giản lược là bản tái hiện công trình đã công bố.
4. **Báo cáo cả an toàn và độ hữu ích.** Đo tỷ lệ phân biệt được những cặp phải giữ kín, công bố trái quyền, câu trả lời đủ và đúng trong các trường hợp cho phép, từ chối có thể tránh, số sự kiện công bố và thời gian. Tách chi phí xin thêm quyền khỏi số sự kiện tiết lộ. Đối chiếu với liệt kê đầy đủ trên bài toán nhỏ. Dùng khoảng bất định theo hồ sơ gốc khi số hồ sơ đủ. Hai hồ sơ có nhánh lựa chọn hiện quá ít để ước lượng chắc chắn.
5. **Giới hạn tuyên bố.** Nếu kết quả trên mẫu tự nhiên vẫn gần bằng không, có thể báo cáo điều kiện khiến phương pháp không giúp ích và cách phát hiện chúng. Đánh giá người thật cần thiết khi tuyên bố giúp người duyệt làm việc tốt hơn. Giữ nguyên [kế hoạch D4 v8.3](../../BPIC83.md), xây tập đánh giá riêng cho giả thuyết phát sinh sau khi đã xem dev.

## Mức phù hợp với hội nghị

- [Responsible BPM Forum 2026](https://www.yorku.ca/events/bpm2026/calls/call-for-responsible-bpm-forum/) có dạng nghiên cứu đang triển khai, đánh giá mục tiêu, phương pháp, tính khả thi và kết quả sơ bộ. Mức này gần với bằng chứng hiện nay.
- [ICPM 2027](https://icpmconference.org/2027/research-papers/) yêu cầu nghiên cứu hoàn chỉnh cho bài chính và nhấn mạnh tính mới khi tái sử dụng dữ liệu. Poster của kỳ này không vào kỷ yếu. [BPM Engineering 2026](https://www.yorku.ca/events/bpm2026/calls/call-for-research-papers/) yêu cầu đánh giá thực nghiệm chặt chẽ, tái lập. Dùng các kỳ này làm mốc đối chiếu, không coi là lời mời nộp còn hạn.
- Nếu nhắm ICIIT 2027 như tên thư mục cũ của dự án, [trang ngày quan trọng](https://www.iciit.org/date.html) ghi 10-01-2027 cho bài đầy đủ và chỉ cho trình bày với tóm tắt. [Trang chủ](https://iciit.org/) có mốc khác. Cần xác minh trước khi dựa vào hạn này.

## Cách rà soát và tái lập

Rà soát phạm vi có mục tiêu đến 21-12-2026, không giới hạn năm bắt đầu. Tìm bằng từ khóa tiếng Anh trên Web, gồm truy vấn giới hạn tên miền học thuật, và tìm toàn văn arXiv. Tra ngược tiêu đề, DOI và kiểm tra trang tác giả, nhà xuất bản hoặc kỷ yếu. Các truy vấn nhắm OpenAlex và Semantic Scholar qua chỉ mục web có độ phủ hạn chế. Chưa có bản xuất trực tiếp toàn bộ cơ sở dữ liệu. Đưa vào bảng các công trình gốc có nguồn kiểm tra được về ít nhất một trục A, B, C hoặc đối chứng gần. Bỏ bài tổng quan khỏi nhóm đối chứng, gộp các phiên bản theo DOI, arXiv và tiêu đề. Không dùng đoạn trích tìm kiếm để kết luận nội dung. Một số bài chỉ xác minh tới tóm tắt. Bản thảo *Graph Retrieval-Augmented Generation for Explainable Business Process Compliance Checking* của Duc-Hieu Nguyen là đầu mối cần kiểm tra thêm vì chưa truy cập được nội dung gốc qua [trang bản thảo](https://www.researchgate.net/publication/407470420_GRAPH_RETRIEVAL-AUGMENTED_GENERATION_FOR_EXPLAINABLE_BUSINESS_PROCESS_COMPLIANCE_CHECKING).

Nhật ký ghi 124 chuỗi tìm trong 57 nhóm, gồm truy vấn tìm tiêu chí hội nghị. Hai cột số chỉ ghi ở dòng đầu mỗi nhóm, đếm URL phản hồi nhận dạng được sau khi bỏ phần neo và quy về URL arXiv khi có. Tổng 938 lượt, 664 URL khác nhau, 274 lượt lặp. Đây là số đường dẫn, không phải số bài đã đọc. Bảng 22 công trình là tập đối chiếu có chủ đích. Không dùng số trên làm lưu đồ sàng lọc của tổng quan hệ thống.

Chạy tại gốc dự án với môi trường đã có dữ liệu dev.

```powershell
& "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe" -B -X utf8 -m research.recipient_xref_v83.proof_comparison
```

Ba mức quyền dùng cùng mã băm để tạo các tập lồng nhau. Mức 50% trùng phép thăm dò trước. Đây là một lần gán quyền xác định tại mỗi mức, không phải ba lần lấy mẫu độc lập. Phép kiểm chỉ đo bộ chọn v8.0 trên dev, không thay đổi quy tắc hay chính sách đang triển khai.
