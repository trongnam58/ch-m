# Đối chiếu ba mô-đun của v10.2 với nghiên cứu đã công bố

Ngày rà soát 24/12/2026 · [Thiết kế của dự án](handoff/GIAO_VIEC_V102.md) · [Kiểm chéo trên dev](handoff/bang-chung/v102/kiem_lai_2412/README.md)

**Đã có tiền lệ cho cả chuỗi nếu hiểu rộng là biểu diễn luật, kiểm tra nhật ký và giải thích.** Trong phạm vi tìm kiếm, chưa xác định được bài độc lập nào đã đánh giá chung cả ba chức năng theo định nghĩa hẹp dưới đây. Đây là nhận xét về phạm vi tài liệu tìm thấy. Không đủ căn cứ để tuyên bố hệ thống đầu tiên trên thế giới.

## Ba tiêu chí đối chiếu

- **M1. Từ văn bản đến quy tắc.** Nhận văn bản pháp luật, tạo đồ thị điều khoản, dẫn chiếu, ngoại lệ và đề xuất quy tắc có thể kiểm tra với vị trí trích dẫn. Được phép có người phê duyệt. Ghi riêng việc dựng thủ công.
- **M2. Từ nhật ký đến kết luận có căn cứ.** Liên kết điều kiện pháp lý với sự kiện theo đúng đối tượng. Dùng quy tắc thực thi để xác định phần được chứng minh, phân biệt vi phạm với thiếu hoặc mâu thuẫn bằng chứng. Tách trường hợp thiếu quyền xem khỏi trường hợp thiếu dữ liệu.
- **M3. Từ bất định đến hành động và kiểm lại.** Xác định người được phép thực hiện, chọn giữa hỏi chính sách, xin tài liệu và chuyển quyền theo chi phí và lợi ích, dùng lại câu trả lời trong đúng phạm vi, chạy lại từng nghĩa vụ và giới hạn nội dung giải thích theo quyền người nhận.

Mỗi hàng dưới đây nêu chức năng có bằng chứng trong phần tài liệu đã xem. Khoảng trống của một hàng có nghĩa là chưa thấy bằng chứng cho phần đó. Không suy từ tên bài hay chỉ từ sơ đồ rằng mọi chức năng đã được chạy cùng nhau.

## Các công trình trực tiếp

| Công trình | Đã làm và đã đo | Phần cần phân biệt với v10.2 |
|---|---|---|
| [Phạm và cộng sự, Graph Retrieval-Augmented Generation for Explainable Business Process Compliance Checking](https://www.researchgate.net/publication/407470420_GRAPH_RETRIEVAL-AUGMENTED_GENERATION_FOR_EXPLAINABLE_BUSINESS_PROCESS_COMPLIANCE_CHECKING), [bản thảo 6/2026](https://doi.org/10.13140/RG.2.2.10696.07683), mục III, V và VI | Cùng Directive 2008/48/EC và BPIC 2017. Đồ thị luật 21 nút, 40 cạnh dựng thủ công. Đồ thị dấu vết có 28.512 hồ sơ sau tiền xử lý. Năm bộ kiểm quy tắc. GraphRAG cung cấp ngữ cảnh cho giải thích và khuyến nghị. | Gần nhất theo bài toán. Có tác giả Trong-Nam Do. Cần làm rõ quan hệ tác giả khi viết bài tiếp nối. Chưa thấy chọn yêu cầu chứng cứ theo quyền rồi kiểm lại. Fitness 0,973 của bài này khác F1 của bộ so sánh trên dev. |
| [Mustroph và cộng sự, BPM 2023](https://doi.org/10.1007/978-3-031-41620-0_15), [toàn văn](https://i17vm1.in.tum.de/zotero/FX5R9LP4.pdf) | Dùng GPT-4 xử lý mô tả ngôn ngữ tự nhiên, bộ kiểm chuyên biệt xác minh ràng buộc tài nguyên trên log tổng hợp và BPIC 2020. | Đã nối văn bản với log. Kiểm ai làm hoạt động nào khác với kiểm ai được xem căn cứ sau suy luận. |
| [Leonardi và cộng sự, Applied Sciences 2025](https://doi.org/10.3390/app151810184) và [bản thảo nối tiếp năm 2026](https://arxiv.org/html/2606.09489v1) | Trích hướng dẫn lâm sàng, chuyên gia kiểm tra, chuyển thành Python, kiểm từng dấu vết. Bản sau còn trích dấu vết từ hồ sơ và lọc quy tắc không kiểm được. | Gần nhất ở luồng sinh quy tắc và kiểm. Người duyệt quy tắc ở đầu vào khác với lựa chọn chứng từ để xử lý hồ sơ chưa kết luận ở đầu ra. |
| [Chung và cộng sự, GraphCompliance v2](https://arxiv.org/html/2510.26309v2), bản thảo sửa 10/2026 | Đồ thị chính sách có tham chiếu chéo, đồ thị ngữ cảnh, bước ghép hai đồ thị và đánh giá trên EU2UK, GDPR-13, CONTRACT. | Không đồng nhất đồ thị ngữ cảnh với dấu vết sự kiện nhiều đối tượng. Bản v2 đã thay đổi cách phân loại và tập đánh giá so với [v1](https://arxiv.org/html/2510.26309v1). |
| [Adams và cộng sự, End-to-end, no-code business process compliance framework for the banking industry](https://ceur-ws.org/Vol-3850/paper2.pdf) | Nhập rủi ro, nghĩa vụ và kiểm soát, kiểm dữ liệu quy trình, báo cáo theo nghĩa vụ. Triển khai trên Apromore và thu phản hồi từ người trong ngành. | Đã có luồng đầu cuối cho ngân hàng. Đầu vào chính là sổ kiểm soát và thao tác người dùng, chưa cho thấy tự trích quy phạm và chọn chứng từ theo ngân sách. |
| [Voboril, LLM-Based Policy Compliance Verification of Loan Applications](https://arxiv.org/html/2610.20155v1), bản thảo 2026 | Từ chính sách ngân hàng thành quy tắc có cấu trúc. Đánh giá 11 hồ sơ vay thật, tách ngoại lệ, vi phạm, thiếu thông tin và cần xét thủ công. | Kiểm nội dung hồ sơ bằng tác tử LLM. Chưa thấy kiểm thứ tự và quan hệ đối tượng trên event log hoặc chọn việc dùng chung giữa nhiều hồ sơ. |
| [Hernandez và Pandit, ESWC 2026](https://link.springer.com/chapter/10.1007/978-3-032-25156-5_21) | Ontology, SHACL, gợi ý cho người duyệt, lưu lý do và bằng chứng. Đánh giá trước và sau sửa trên 100 đồ thị thỏa thuận chia sẻ dữ liệu tổng hợp. | Gần với kiểm chứng và kiểm lại. Không suy ra tác dụng giảm thời gian duyệt trên log thật. |
| [Kamali Lassem và cộng sự, EKAW 2026 Workshop](https://ceur-ws.org/Vol-4340/paper16.pdf) | Lưu vi phạm như thực thể có định danh, liên kết bằng chứng, trạng thái và lịch sử duyệt, tránh trùng khi chạy lại quy tắc trên dữ liệu hợp đồng. | Đã có quản lý vòng đời trên KG. Chưa thấy lựa chọn tối ưu giữa các loại yêu cầu trước khi đủ căn cứ. |

## Các ý tưởng thành phần đã có tiền lệ

- [SPECIAL-K](https://arxiv.org/abs/2001.09461) biểu diễn chính sách và sự kiện xử lý dữ liệu để kiểm sự đồng ý. [Chesani và cộng sự](https://arxiv.org/abs/1606.05446) dùng suy luận giả thuyết cho log thiếu, tách tuân thủ mạnh và có điều kiện. [GRAG4PM](https://www.mdpi.com/2076-3417/16/10/5152) đo cả kiểm vi phạm và dự đoán hoạt động khi ẩn thuộc tính. Dự đoán bước tiếp theo của quy trình khác với chọn việc tiếp theo cho kiểm duyệt viên.
- [ShARC](https://aclanthology.org/D18-1233/) đã xét hỏi lại khi áp dụng quy tắc thiếu dữ kiện. [Sauron](https://arxiv.org/html/2610.17724v1) đã nhóm tiêu chí có khả năng dùng chung bằng chứng để giảm chi phí xác minh tác tử. Không nên nhận riêng hai ý tưởng này là mới.
- [Dynamic Access Control to Semantics-Aware Streamed Process Logs](https://link.springer.com/article/10.1007/s13740-019-00106-2) kiểm soát truy cập sự kiện. [Nguyễn và cộng sự, Journal of Computer Security](https://doi.org/10.1177/0926227X261421496) kiểm việc tuân thủ chính sách ABAC trong nhật ký. Nên đo riêng việc phát hành kết luận hoặc lời giải thích có thể suy ra dữ kiện bị che.
- [Shoush và Dumas](https://link.springer.com/chapter/10.1007/978-3-030-98581-3_14) xét can thiệp với nguồn lực giới hạn. [Khảo sát về kiểm toán chọn lọc năm 2026](https://www.mdpi.com/2504-4990/8/8/234) tổng hợp 89 nhóm công bố, đặt vấn đề phân bổ kiểm tra theo ngân sách và nhận xét đánh giá liên kết các thành phần còn phân tán. [Tổng quan về giám sát tuân thủ](https://link.springer.com/article/10.1007/s10270-025-01338-6) ghi nhận việc cụ thể hóa quy định thường dựa vào con người. Các tổng quan này giúp xác định câu hỏi nghiên cứu, chưa chứng minh tính duy nhất.

## Đề xuất kiểm chứng sự khác biệt

**Câu hỏi chính.** Với cùng thời gian hoặc ngân sách, cùng quyền và cùng các nghĩa vụ chưa kết luận, chọn yêu cầu có thể dùng chung giúp giải quyết đúng bao nhiêu cặp hồ sơ–nghĩa vụ, với bao nhiêu kết luận sai và bao nhiêu lần tiết lộ vượt quyền?

1. Cố định chính sách, quy tắc đầu vào, cách chia tập học, quyền và trạng thái chứng cứ. So với xử lý từng hồ sơ, ưu tiên nhiều nghĩa vụ nhất, ưu tiên chi phí thấp và bộ chọn hiện tại. Tách nhóm đủ quyền và nhóm hạn chế quyền.
2. Đếm cặp được giải quyết đúng **sau kiểm lại**. Mở hồ sơ, chuyển người và gộp yêu cầu chưa đủ để tính là đã giải quyết. Báo cả số vụ còn mở, kết luận sai, dùng lại sai phạm vi và tiết lộ ngoài quyền. Không bỏ hồ sơ khó ra khỏi mẫu số.
3. Loại lần lượt khả năng dùng chung đáp án, gộp chứng từ và dự đoán chi phí để xác định nguồn lợi. Luôn giữ kiểm soát quyền. Nếu muốn nhận đóng góp riêng của KG, dùng đối chứng bảng quan hệ có cùng thông tin.
4. Báo hai đường chạy riêng, một đường từ văn bản thô và một đường từ quy tắc đã duyệt. Theo [biên bản dev](handoff/bang-chung/v102/kiem_lai_2412/README.md), 31/32 câu có đích đúng trong top 5 nhưng chỉ một nháp biên dịch được và chưa có câu nào trong nhánh đó khớp phép kiểm sẵn có. HD5 có cấu hình thua khi hạn chế quyền. Chưa suy ra tiết kiệm thời gian người thật hay ưu thế riêng của KG.

## Giới hạn rà soát

Rà soát có mục tiêu trên web học thuật, chỉ mục arXiv, ACL Anthology, Springer, CEUR-WS, MDPI và kho tác giả. Truy vấn kết hợp các cụm tiếng Anh về regulatory compliance monitoring, natural language requirements over event logs, policy–context graphs, BPI Challenge 2017, incomplete logs, human review, evidence reuse, selective auditing và access control. Đọc phương pháp, phạm vi đo, hạn chế khi có toàn văn và dùng tóm tắt cho một số nguồn bổ trợ. Tách bản thảo khỏi bài đã xuất bản khi nhận diện được. Không thực hiện quy trình tổng quan hệ thống hay chạy lại mã của các nhóm khác.
