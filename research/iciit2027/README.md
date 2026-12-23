# Đề xuất nghiên cứu cho ICIIT 2027

**Giải thích kết quả kiểm tra tuân thủ quy trình theo quyền xem bằng chứng**

*Who May See the Evidence? Access-Controlled Explanations for Event-Log Compliance Checking*

> **Đây là bản đề xuất cũ, giữ để tham khảo.** Đề tài hiện tại là v9.0: kiểm tuân thủ khi nhật ký mất bằng chứng và người hỏi thiếu quyền xem. Xem [BPIC90.md](../../BPIC90.md) và [bản nháp phần Giới hạn](limitations.md). Hạn nộp mới nằm ở mục 7.

Bản thảo luận ngày 20/12/2026 · Nền tảng v5.5, commit `afadd47` · [Đối chiếu tài liệu](related-work.md) · [Mã thử nghiệm](https://github.com/trongnam58/ch-m/blob/v8.9/research/iciit2027/probe.py) · [Số liệu](https://github.com/trongnam58/ch-m/blob/v8.9/research/iciit2027/probe.json)

> **Câu hỏi chính** — Khi một người được phép biết kết quả kiểm tra, họ được phép biết đến đâu về các sự kiện tạo ra kết quả đó? Có thể đưa ra lời giải thích cụ thể nhất còn đúng trong mọi hồ sơ tương thích với phần thông tin họ được xem hay không?

## 1. Đề xuất với thầy

Giữ bộ kiểm ký hiệu của v5.5 trong môi trường tin cậy. Thêm một bước chọn chứng cứ trước khi gọi GraphRAG và LLM. Bước này trả về một trong ba dạng giải thích có thể kiểm chứng. Nếu chỉ có một căn cứ chắc chắn, chỉ rõ nó. Nếu nhiều căn cứ thay thế nhau, nêu tập nhỏ nhất mà ít nhất một phần tử chắc chắn đúng. Nếu chưa thể dẫn chứng, chỉ trả mức thông tin được phép hoặc chuyển người có thẩm quyền.

Điểm cần chứng minh là **cùng kết luận và cùng phần nhật ký được xem vẫn có thể cần hai bằng chứng khác nhau**. Một hệ thống kiểm đúng nhãn và che đúng trường vẫn có thể gán sai lý do. Nên đo số câu trả lời vừa hợp quyền vừa có căn cứ, đồng thời đo số lần hệ thống từ chối quá mức. Giữ nguyên kết luận của bộ kiểm trong mọi phép so sánh.

[Bản thảo của Phạm, Đỗ, Bùi và Nguyễn](https://www.researchgate.net/publication/407470420_GRAPH_RETRIEVAL-AUGMENTED_GENERATION_FOR_EXPLAINABLE_BUSINESS_PROCESS_COMPLIANCE_CHECKING) có năm bộ kiểm, truy xuất đồ thị quy định và sinh giải thích. Nhóm báo cáo 21/21 dẫn chiếu điều khoản đúng và 20/21 khuyến nghị có thể hành động trên 20 hồ sơ do nhóm tự đánh giá. Bài thừa nhận giới hạn về người chấm độc lập. Đây là điểm nối với [nghiên cứu ABAC của Nguyễn và cộng sự](https://doi.org/10.1177/0926227X261421496). Có thể dùng cùng ngữ nghĩa chủ thể, đối tượng, hành động và điều kiện để xét cả hành động **xem giải thích** sau khi quy trình kết thúc. Bản công khai ghi preprint tháng 6/2026. Cần kiểm tra bản kỷ yếu RET trước khi trích dẫn như bài đã xuất bản.

### Vì sao chọn hướng này

| Hướng | Kết quả có thể kiểm tra | Quyết định |
|---|---|---|
| Chọn chứng cứ theo quyền, kiểm tra cả suy luận từ câu trả lời | Có phản ví dụ chạy được, đối chứng và tiêu chí bác bỏ rõ | Trọng tâm bài |
| Dự đoán liên kết offer bị thiếu | [Kết quả dev đã ghi](https://github.com/trongnam58/ch-m/blob/v8.9/v55/RANKING.md) cho MLP đầy đủ so với offer gần nhất chênh −0,45 điểm phần trăm top-1, khoảng 95% từ −2,79 đến +1,93 | Chỉ xếp ưu tiên tra cứu. Không biến dự đoán thành chứng cứ |
| Thêm LLM lớn hơn hoặc nhiều tác tử | Chỉ có giá trị nếu người đọc hiểu đúng hơn, nhanh hơn hoặc ít chuyển sai bộ phận | Thí nghiệm bổ sung sau khi có đối chứng dùng mẫu câu |

## 2. Phản ví dụ có thể trình bày trong một hình

R15 trong [mã nguồn](https://github.com/trongnam58/ch-m/blob/v8.9/v55/policy.py#L51) tìm một lần gửi đúng kênh, liên kết hợp lệ tới offer và trong 14 × 24 giờ trước `A_Cancelled`. [Bộ kiểm liên kết](https://github.com/trongnam58/ch-m/blob/v8.9/v5/graph.py#L177) xem cả lịch sử lân cận. Một lần gửi thứ hai cùng giai đoạn có thể khiến bằng chứng đó mất hiệu lực theo quy tắc kỹ thuật này.

Trong ví dụ sau, hai hồ sơ đều có đúng ba offer. Người xem biết giới hạn này và được thấy ba offer, các lần gửi chính, lần hủy ngày 30 và nhãn đạt. Lần gửi chính của A ở ngày 16, B ở ngày 17, C ở ngày 11. C nằm ngoài cửa sổ. Hai hồ sơ chỉ khác bản ghi bổ sung bị ẩn.

| Hồ sơ mô phỏng | Dữ liệu ẩn với người xem | Kết quả nội bộ R15 | Căn cứ còn hợp lệ |
|---|---|---|---|
| VXL | B có thêm lần gửi cùng giai đoạn | SATISFIED | Chỉ A |
| XVL | A có thêm lần gửi cùng giai đoạn | SATISFIED | Chỉ B |

Nếu luôn chọn A thì sai ở hồ sơ thứ hai. Nếu đổi từ A sang B tùy hồ sơ, đầu ra cho biết thông tin phân biệt hai hồ sơ mà chính sách có thể cấm. Khi chính sách cho phép hệ quả logic của dữ liệu được công bố, câu đúng cho cả hai là **“Ít nhất một trong hai lần gửi A hoặc B đáp ứng R15. Thông tin được phép xem chưa xác định lần nào.”** Khi không biết còn bao nhiêu offer khác, câu đó cũng có thể sai. Lúc này chỉ nêu kết quả nếu được phép, hoặc yêu cầu xác nhận có ít nhất một căn cứ nằm trong phạm vi được xem.

### Các lỗi khác đã tái hiện

| Quy tắc | Chi tiết bị ẩn hoặc bị lộ | Quan sát trên mã v5.5 |
|---|---|---|
| R12 | Lần gửi sau bước xác nhận | Bản đầy đủ UNKNOWN, chạy lại bản lọc thành SATISFIED |
| R15 | Lần gửi trùng giai đoạn | UNKNOWN thành SATISFIED |
| R20 | Một RequestedAmount khác với dòng tạo | CONFLICT thành SATISFIED |
| R21 | Offer có MonthlyCost bằng 0, OfferedAmount dương | VIOLATION thành SATISFIED |
| R17 | CreditScore bằng 0 so với trường bị thiếu | Cùng UNKNOWN nhưng hai mã lý do khác nhau. Nếu cấm phân biệt thì phải kiểm soát cả văn bản, mã lý do và nơi chuyển hồ sơ |

Đây là phản ví dụ cho **các cách xây lớp giải thích**. v5.5 hiện chạy trên dữ liệu nội bộ. Phép thử không cho thấy hệ thống đang gửi những trường này cho người không có quyền.

## 3. Kết quả đã chạy trên dữ liệu mô phỏng

Từ thư mục gốc, dùng Python của dự án để chạy lại. Script chỉ tạo dữ liệu trong bộ nhớ và in JSON.

```powershell
& "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe" -B -m research.iciit2027.probe
```

Đã kiểm tra 14 ca sẵn có của [v5.5](https://github.com/trongnam58/ch-m/blob/v8.9/v55/controls.py) trước khi chạy thử. Mỗi offer trong ba offer có bốn dạng. V là gửi hợp lệ, L là gửi quá sớm, O là chỉ gửi online, X là có thêm một lần gửi cùng giai đoạn bị ẩn. Duyệt hết 4³ = 64 vết, mỗi vết có 2³ = 8 tập offer được xem. Có 512 tổ hợp, trong đó 296 tổ hợp có nhãn đạt trên hồ sơ đầy đủ, 169 có ít nhất một căn cứ hợp lệ thuộc phạm vi xem. **Đây là 512 tổ hợp tổng hợp, độc lập với con số 512 hồ sơ chọn trước lọc trong giao thức v5.5.** Không xem chúng như 512 quan sát độc lập.

| Cách đưa ra một trích dẫn cụ thể | Đã trích | Đúng cả nhãn và căn cứ | Sai nhãn đạt | Đúng nhãn nhưng sai căn cứ |
|---|---:|---:|---:|---:|
| Giữ trích dẫn đầu tiên của bản đầy đủ nếu được nhìn thấy | 148 | 148 | 0 | 0 |
| Chạy lại v5.5 trên dữ liệu đã lọc | 296 | 148 | 91 | 57 |
| Chạy lại và yêu cầu nhãn đạt khớp với bản đầy đủ | 205 | 148 | 0 | 57 |
| Được kiểm tính hợp lệ từng lần gửi, chỉ xét ứng viên đầu của bản lọc | 148 | 148 | 0 | 0 |
| Cùng quyền, tìm tiếp căn cứ hợp lệ khác | 169 | 169 | 0 | 0 |

- **57/205 = 27,8%** lượt dẫn chứng vẫn sai căn cứ sau khi đối chiếu nhãn. Chỉ tính trên các lượt có trích dẫn của đối chứng này.
- **Cùng quyền kiểm từng lần gửi**, tìm căn cứ khác khôi phục 21 lượt. Độ phủ trên 169 trường hợp có thể trích tăng từ 87,6% lên 100% trong thiết kế hữu hạn. Đây là kết quả duyệt hết một bài toán nhỏ có đáp án biết trước, chưa đo khả năng khái quát.
- Chỉ giữ chứng cứ đầu tiên của bản đầy đủ có vẻ chính xác nhưng quyết định trích hay im lặng khác nhau trong **25/120 nhóm** có cùng dữ liệu quan sát được và cùng nhãn. Đây là tín hiệu phụ thuộc dữ liệu ẩn trong chính sách P0. Nó chưa cho biết xác suất tái nhận diện một người.

### Nếu quyền hẹp hơn thì còn giải thích được gì?

P0 cho biết nhãn và các dòng được xem. P1 thêm một xác nhận đúng/sai cho **toàn tập** đã ấn định, rằng có căn cứ hợp lệ trong phạm vi đó hay không. P2 cho biết tính hợp lệ của từng lần gửi đang được xem. Các chính sách đều cho phép nêu hệ quả logic của thông tin đã phát hành. Cả ba giả định người xem biết cấu trúc hữu hạn của bài thử.

| Mức quyền | Nêu đúng một lần gửi | Ít nhất một trong hai | Ít nhất một trong ba | Không dẫn lần gửi | Tổng |
|---|---:|---:|---:|---:|---:|
| P0 | 12 | 18 | 7 | 475 | 512 |
| P1 | 108 | 54 | 7 | 343 | 512 |
| P2 | 169 | 0 | 0 | 343 | 512 |

**Điểm đáng nghiên cứu nhất** là P1. Với cùng một quyền, hệ thống chỉ nêu căn cứ duy nhất giải thích được 108 lượt. Cho phép câu “ít nhất một trong hai” thêm 54 lượt, nâng số lượt có căn cứ lên 162. Còn 7 lượt cần nêu cả ba lựa chọn. Một câu nêu hai khả năng có thể ít hữu ích hơn việc chỉ rõ một sự kiện. Cần đo hiệu quả người dùng trước khi gộp các loại này. Nếu người dùng đã thấy đúng hai ứng viên, câu nêu hai lựa chọn có thể chỉ diễn đạt lại xác nhận P1. Đối chứng phải gồm cách hiển thị trực tiếp xác nhận đó.

Các cột của bảng đếm **dạng câu đúng về mặt logic**. Chưa kiểm thử GraphRAG, LLM, an ninh triển khai hoặc người dùng. Chưa có `results/loan/qa_v2_dev/dev.parquet` và báo cáo dev v5.5 trong bản làm việc này. Chưa mở heldout và chưa xác minh hiệu quả trên log thật.

## 4. Đóng góp phương pháp đề xuất

Gọi `G` là đồ thị đầy đủ trong miền tin cậy, `q` là câu hỏi về một quy tắc và một lần kích hoạt. `Oπ(G,u,q)` gồm dữ liệu mà người nhận u được xem, kết luận nếu được phép và các xác nhận được chính sách π cho công bố. Nếu người nhận không có quyền biết hồ sơ tồn tại, hệ thống trả thông báo chung trước mọi truy xuất theo hồ sơ. Tách trạng thái công bố khỏi các nhãn `UNKNOWN`, `CONFLICT`, `INACTIVE` của bộ kiểm.

Với cùng quan sát o, gọi Ω(o) là tập mọi hồ sơ hợp lệ có thể cho ra o theo mô hình đã công bố. Mỗi hồ sơ g có tập W(g) chứa các đường bằng chứng hợp lệ có thể trích cho người nhận. Một phần tử có thể là cả chuỗi sự kiện kèm quan hệ đúng offer và thứ tự thời gian.

```text
Tìm tập S gồm ít đường bằng chứng nhất, với các ràng buộc
    S chỉ chứa các ứng viên được phép nêu
    Với mọi g thuộc Ω(o), S ∩ W(g) khác rỗng
    |S| ≤ k và chính sách cho phép phát hành mệnh đề tương ứng
```

Nếu tồn tại một g không có căn cứ được xem, không thể nêu một tập như vậy. Nếu |S| = 1 thì dẫn chứng cụ thể. Nếu |S| > 1 thì nói rõ “ít nhất một”, tuyệt đối không diễn đạt thành “tất cả” hoặc tự chọn một thành viên. Khi hòa, dùng thứ tự ổn định trên dữ liệu được phép. Mọi mệnh đề, kể cả lý do từ chối và gợi ý tiếp theo, phải nằm trong phạm vi chính sách.

**Lập luận có thể đưa vào bài.** Mọi thuật toán xác định chỉ dùng o buộc trả cùng một S cho mọi g thuộc Ω(o). Nếu S bỏ sót toàn bộ căn cứ của một g, câu trả lời sai trên g đó. Ngược lại, nếu S giao với mọi W(g), câu “ít nhất một” đúng cho mọi g. Suy ra điều kiện cần và đủ trong mô hình này. Với k = 1, cần có phần tử chung trong mọi W(g). Bài toán tập chạm và câu trả lời tuyển đã có trong lý thuyết cơ sở dữ liệu. Đóng góp cần bảo vệ là cách dựng W, Ω và các xác nhận đúng ngữ nghĩa quy trình, cùng đánh giá trên dữ liệu thực.

**Cách tính.** Script kiểm tra công thức trực tiếp cho R15 trên toàn bộ không gian thử bằng một bộ đối chiếu vét cạn. Với dữ liệu thực, không thể coi các vết trong dev là toàn bộ Ω. Giới hạn loại biến đổi, số sự kiện và phạm vi được xác nhận trước. Thử từng tập ứng viên kích thước 1 rồi 2. Tìm một lịch sử hợp lệ phản bác từng tập bằng ràng buộc thời gian, liên kết và trạng thái. Nếu hết thời gian hoặc chưa kiểm đủ, hạ mức giải thích. Báo độ phủ theo từng giới hạn. Không suy rộng bảo đảm ra ngoài mô hình.

**Biên của kết quả.** Nếu cho phép truy vấn P1 trên từng tập con tùy ý, nhiều câu trả lời có thể làm lộ tính hợp lệ từng phần tử. Cố định phạm vi theo nhiệm vụ và phiên bản quyền. Đánh giá chuỗi truy vấn, việc đổi mục đích, thu hồi phân công và lịch sử đã phát hành. Chính sách cũng phải kiểm tra kết luận có tự tiết lộ thuộc tính cấm hay không. Không tuyên bố differential privacy, ẩn danh toàn diện hay bảo đảm đối với mọi tri thức bên ngoài.

## 5. Tích hợp vào project và GraphRAG

Đặt bản thử trong một mô-đun mới bên cạnh v5.5. Giữ khóa, báo cáo, biểu mẫu và bộ kiểm cũ để so sánh.

1. **Miền tin cậy** chạy [`assess`](https://github.com/trongnam58/ch-m/blob/v8.9/v55/policy.py#L342) một lần trên vết có đầy đủ dữ liệu mà hệ thống được phép xử lý. Giữ kết luận, lý do, bằng chứng, mã nội bộ và tác vụ tách riêng. Mở rộng bước [tìm đường](https://github.com/trongnam58/ch-m/blob/v8.9/v55/policy.py#L51) để liệt kê các căn cứ thay thế, kiểm tra toàn bộ điều kiện và phụ thuộc vào các sự kiện ngoài đường trích dẫn. Phiên bản hiện tại trả ngay khi tìm được đường phù hợp đầu tiên cho một mốc R15.
2. **Kiểm quyền** với chủ thể đã xác thực, vai trò, phân công hồ sơ, mục đích, thời điểm và lịch sử hành động có nguồn tin cậy. Xét riêng quyền biết hồ sơ tồn tại, biết nhãn, đọc trường, xem liên kết, nhận kết quả suy ra, xem đề xuất hành động và xuất tệp. Mặc định từ chối nếu thiếu thuộc tính quyết định. Không suy quyền từ `org:resource`, lời tự khai trong prompt hoặc việc từng thực hiện một bước.
3. **Chọn mệnh đề** cụ thể, dạng “ít nhất một”, chỉ trạng thái hoặc thông báo chung. P1 là xác nhận được phép công bố do bộ kiểm tạo, không phải điểm xác suất. Đổi mã nội bộ thành bí danh cục bộ sau khi lọc. [UID sự kiện](https://github.com/trongnam58/ch-m/blob/v8.9/v5/graph.py#L270) phụ thuộc vào cả dòng, nên không dùng nó, mã băm, số dòng toàn cục hoặc thứ tự hàng đợi làm bằng chứng công khai.
4. **GraphRAG** dùng hai nguồn. Phần quy định bắt đầu từ [ánh xạ](https://github.com/trongnam58/ch-m/blob/v8.9/v55/mapping.py) để lấy điều khoản, phạm vi và bằng chứng nghiệp vụ còn thiếu. Phần hồ sơ chỉ truy xuất các mệnh đề đã duyệt, bao gồm quan hệ giữa sự kiện, offer và lần kích hoạt. Áp quyền trước khi xếp hạng. Không dùng embedding hoặc tóm tắt dựng từ phần hồ sơ cấm cho nhánh người xem. Kiểm cả quyền của dịch vụ LLM. Tách chỉ mục, bộ đệm, tệp HTML và nhật ký theo phạm vi phù hợp.
5. **Sinh văn bản có kiểm chứng.** Đối chứng đầu tiên dùng mẫu câu. Ở nhánh LLM, mô hình chỉ chọn mã mệnh đề đã cấp và cách diễn đạt trong danh sách cho phép. Kiểm tra lượng từ, thứ tự, liên kết, phủ định, con số và trích dẫn, rồi kết xuất văn bản bằng mẫu đã kiểm tra. Nếu thử sinh tự do, đánh giá riêng rủi ro diễn giải sai và lui về mẫu khi không xác minh được. Chỉ báo cáo bảo đảm hình thức cho phần cấu trúc đã chứng minh.

Ví dụ chính sách **mô phỏng**, cần người phụ trách nghiệp vụ thẩm định trước khi xem là chính sách thật.

| Người nhận và điều kiện | Được xem | Cần chặn |
|---|---|---|
| Nhân viên đã được phân công, đang xử lý yêu cầu đối soát | Nhãn được duyệt, phạm vi offer cố định, P1 nếu cho phép | Điểm gốc, lịch sử các offer khác, chi tiết lý do có thể suy ngược |
| Kiểm toán viên có nhiệm vụ đang hiệu lực và độc lập với người tạo offer | P2 trong phạm vi nhiệm vụ và căn cứ cần thiết | Ngoài hồ sơ được giao, dữ liệu cá nhân không liên quan |
| Người từng xử lý nhưng đã bàn giao hoặc hết quyền | Thông báo chung | Tình trạng tồn tại hồ sơ, nhãn, tên quy tắc, liên kết, dữ liệu lưu trong bộ nhớ đệm |

Với R17, quyền biết “điểm dương” có thể cho phép suy ra một phần thông tin điểm. Chỉ phát hành khi chính sách cho phép chính mệnh đề đó. Với R21, chứng minh một phản ví dụ và chứng minh mọi offer đều đạt là hai nhiệm vụ khác nhau. Trường hợp thứ hai cần căn cứ về phạm vi đầy đủ. Không áp dụng nguyên xi thuật toán R15 cho kết luận phủ định, nhiều mốc hoặc lượng từ “mọi”.

[Chỉ thị 2008/48/EC, Điều 14](https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=CELEX%3A02008L0048-20231230) là nguồn lịch sử về quyền rút khỏi hợp đồng. Phép tính từ lúc gửi đến `A_Cancelled` của R15 là một chỉ báo kỹ thuật. [Danh mục](https://github.com/trongnam58/ch-m/blob/v8.9/v55/mapping.py) nêu các chứng từ còn thiếu, gồm ngày ký và thông báo rút thực tế. Giữ `legal_verdict = None`.

## 6. Thực nghiệm để đủ sức thuyết phục phản biện

| Câu hỏi | So sánh công bằng | Đầu ra chính |
|---|---|---|
| RQ1. Lọc nhật ký hoặc chỉ so nhãn gây sai căn cứ bao nhiêu? | Cùng hồ sơ, cùng quyền. So lọc sau, chạy lại bản lọc, chạy lại kèm đối chiếu nhãn và phương pháp đề xuất | Tỷ lệ trích sai dù đúng nhãn, tỷ lệ khẳng định đạt sai, tỷ lệ bỏ qua |
| RQ2. Với cùng quyền, nêu tập lựa chọn có hỗ trợ thêm hồ sơ hay chỉ làm câu dài hơn? | P1 hiện xác nhận trực tiếp, P1 chỉ dẫn duy nhất, P1 cho phép tập tối đa 2. Riêng P2 so xét một ứng viên với tìm hết | Độ phủ từng loại, tỷ lệ chọn đúng bước tiếp theo, thời gian và số trường được tiết lộ |
| RQ3. GraphRAG và LLM giúp gì sau kiểm quyền? | Cùng chính sách, nguồn, ngân sách ngữ cảnh và dữ liệu. So mẫu điền thẳng theo mã quy tắc, truy vấn quan hệ SQL tương đương, RAG văn bản, truy xuất đồ thị và bản có LLM | Tỷ lệ đúng mệnh đề, truy xuất đúng phạm vi và điều khoản liên đới, thời gian đọc, chi phí |

**Đơn vị chấm.** Hồ sơ × quy tắc × lần kích hoạt × người nhận × mục đích × phiên bản quyền. Chỉ so cùng tập truy vấn. Ghi mẫu số khi câu hỏi không áp dụng. Không gộp nhãn đủ chứng cứ với nhãn cần đối soát. Phân biệt tình huống người duyệt không có quyền xem với tình huống bộ kiểm thiếu dữ kiện.

**Dữ liệu.** Bắt đầu bằng [BPIC2017](https://research.tue.nl/p/en/datasets/bpi-challenge-2017) theo phân hoạch dev của dự án, đo số ca đủ điều kiện cho từng quy tắc, tỷ lệ nhiều offer, nhiều căn cứ thay thế và tần suất trường hợp P1 thực sự hữu ích. Duy trì hai bảng độc lập cho log quan sát và các lỗi nhân tạo từ [giao thức v5.5](https://github.com/trongnam58/ch-m/blob/v8.9/v55/protocol.json). Gắn chính sách mô phỏng độc lập với nhãn. Nếu số ca R15 có nhiều đường quá ít, thêm R12 cho chuỗi thời gian và R21 cho phản ví dụ. Giữ R17 để kiểm rò rỉ suy luận. Không chọn thêm ca theo kết quả thắng. Nếu chỉ chạy được dữ liệu tổng hợp, mô tả là nghiên cứu phương pháp có kiểm chứng hữu hạn.

**Thiết kế xác nhận.** Khóa danh sách truy vấn, phép đo và chính sách trước khi đánh giá tập mới. Không dùng lại tập đã xem để kết luận xác nhận. Không tự mở heldout chính thức của [v5.5](https://github.com/trongnam58/ch-m/blob/v8.9/V5.5.md). Nếu có tập đánh giá độc lập được phê duyệt, lấy bootstrap ghép cặp theo hồ sơ gốc, giữ mọi biến thể của cùng hồ sơ trong một cụm và báo khoảng tin cậy 95%. Không gắn p-value cho bảng vét cạn 512 tổ hợp.

**Nhãn độc lập.** Hai người đọc độc lập xác định các đường được chấp nhận, mệnh đề được phép và hành động phù hợp trước khi xem đầu ra hệ thống. Người thứ ba phân xử. Cho phép nhiều bằng chứng tương đương. Báo mức nhất trí và số trường hợp bất đồng. Tái sử dụng cách làm mù và xoay vòng từ [BPIC55](https://github.com/trongnam58/ch-m/blob/v8.9/v55/STUDY.md) trong một nghiên cứu mới. Tách nhóm tạo nhãn khỏi nhóm thử giao diện. Mẫu 15 hồ sơ chỉ phù hợp cho thăm dò. Ước lượng cỡ mẫu từ độ biến thiên của thí điểm trước khi tuyên bố hiệu quả với con người.

**Chỉ số ưu tiên.**

- Độ phủ giải thích đúng và hợp quyền = số truy vấn có câu giải thích đạt cả hai điều kiện chia tổng truy vấn trong phạm vi. Báo riêng dẫn chứng duy nhất, tập lựa chọn và chỉ trạng thái. Đo thêm mẫu số có thể giải bằng bộ đối chiếu độc lập.
- Sai căn cứ có điều kiện = số trích sai với nhãn đúng chia số lượt có trích dẫn và nhãn đúng. Đếm riêng câu trả lời trái với kết quả nội bộ.
- Phát hành trái quyền = tỷ lệ truy vấn có ít nhất một trường, quan hệ, mệnh đề hoặc chỉ dẫn bị cấm. Tách ngữ cảnh vào LLM, đầu ra, tệp xuất, mã lý do và lịch sử nhiều lượt. Dùng dữ liệu giả lập có nhãn cấm, kể cả trường hợp thu hồi quyền.
- Độ ổn định = tỷ lệ nhóm có cùng quan sát được phép nhưng khác nội dung công bố, bao gồm có hay không có câu trả lời. So trên mệnh đề chuẩn hóa với đầu ra xác định. Đánh giá riêng cách viết nếu sinh tự do. Không suy ra bảo đảm bí mật tuyệt đối từ số vi phạm quan sát bằng 0.

**Tiêu chí quyết định.** Nếu GraphRAG hòa với SQL hoặc ánh xạ cố định, báo kết quả đó. Nếu người đọc hiểu nhầm “ít nhất một” thành “cả hai”, ưu tiên xác nhận tổng quát. Nếu P1 không phát sinh lợi ích thực tế, thu hẹp bài vào kiểm thử sai căn cứ và giới hạn quyền giải thích. Nếu nhánh đề xuất phát hành dữ kiện cấm, thu hẹp bảo đảm hoặc sửa phương pháp và đánh giá lại trên tập mới.

## 7. Kế hoạch nộp

Theo [lịch ICIIT 2027](https://www.iciit.org/date.html), hạn full paper là **10/01/2027**, hạn abstract là **15/01/2027**, báo kết quả ngày 25/01/2027, hạn đăng ký ngày 30/01/2027 (xem ngày 23/12/2026; kiểm lại trước khi nộp), hội nghị diễn ra tại TP.HCM từ 04 đến 07/03/2027. [Hướng dẫn nộp](https://iciit.org/sub.html) ghi abstract chỉ dùng cho trình bày, full paper bằng tiếng Anh thường tối thiểu 4 trang hai cột hoặc 8 trang một cột kể cả tài liệu tham khảo. Phí đăng ký thông thường bao gồm 5 trang hai cột hoặc 10 trang một cột. Trang lịch không ghi giờ đóng cổng. Không giả định sẽ có gia hạn.

- Ưu tiên [Track 6 về bảo mật thông tin thông minh](https://www.iciit.org/cfp.html) nếu trọng tâm là quyền công bố và kiểm soát suy luận. Track 1 phù hợp khi có đánh giá XAI. Track 2 phù hợp nếu chứng minh được lợi ích truy xuất và suy luận đồ thị.
- Nếu nhóm đã có bản thảo gần hoàn chỉnh, kiểm tra cổng ngay, xác minh thông tin tác giả, đóng góp so với RET và phạm vi kết quả. Nếu chưa có, liên hệ ban tổ chức qua [địa chỉ công bố](https://iciit.org/sub.html) để hỏi về khả năng nhận full paper trễ. Một phương án khác là trình bày abstract và giữ nghiên cứu đầy đủ cho đợt xuất bản phù hợp.
- Bố cục gợi ý cho 5 trang hai cột gồm 0,75 trang vấn đề và ví dụ A/B, 0,75 trang công trình liên quan và mô hình quyền, 1,25 trang phương pháp, 1,5 trang thí nghiệm, 0,75 trang hạn chế và tài liệu tham khảo. Chỉ đưa GraphRAG vào tiêu đề sau khi đã chạy nhánh này.
