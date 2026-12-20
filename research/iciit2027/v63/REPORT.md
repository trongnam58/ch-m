# v6.3 · GraphRAG và suy luận ký hiệu

[Phương pháp](../../../V6.3.md) · [48 câu cũ](legacy.csv) · [72 câu tiếng Việt](questions.csv) · [Điểm](metrics.csv) · [Chi tiết](answers.csv) · [BPIC2017](bpic.csv)

## Cùng 48 câu và biểu thức duyệt của v6.2

| Nhóm | Số câu | v6.2 lưu | Chạy lại v6.2 | v6.3 |
|---|---:|---:|---:|---:|
| all | 48 | 20 | 20 | 48 |
| multi_hop | 40 | 15 | 15 | 40 |
| direct | 8 | 5 | 5 | 8 |
| reference | 8 | 5 | 5 | 8 |
| sibling | 8 | 3 | 3 | 8 |
| branch | 8 | 4 | 4 | 8 |
| intersection | 8 | 2 | 2 | 8 |
| deep | 8 | 1 | 1 | 8 |

Trong lần chạy mới, bộ thực thi xác nhận 20 câu và thay 28 câu. Điểm yêu cầu đúng cả lựa chọn và toàn bộ nguồn. Bộ đọc ký hiệu của v6.2 vốn đạt 48/48 khi đã có biểu thức. V6.3 đưa bộ đọc này vào quy trình quyết định. Kết quả ở đây chưa kiểm tra khả năng hiểu tiếng Việt.

## Câu hỏi tiếng Việt không kèm biểu thức hay phương án lựa chọn

Bốn cột đầu chỉ tính câu trả lời được. Cột từ chối dùng câu ngoài phạm vi. Tổng đúng gồm câu đúng cả đáp án và nguồn cộng từ chối đúng. Một phần tử sai làm hỏng cả tập. Dòng cuối mỗi bảng là giới hạn thực nghiệm khi đưa đáp án phân tích cú pháp vào hệ thống, không tính vào điểm v6.3.

### Lần đầu, 48 câu

| Phương pháp | Đủ dòng | Đúng đáp án | Đúng tập nguồn | Đúng cả hai | Từ chối đúng | Tổng đúng |
|---|---:|---:|---:|---:|---:|---:|
| Lookup + LLM | 24/40 | 11/40 | 6/40 | 6/40 | 7/8 | 13/48 |
| GraphRAG + LLM | 31/40 | 15/40 | 15/40 | 11/40 | 7/8 | 18/48 |
| Lookup + ký hiệu | 24/40 | 12/40 | 14/40 | 12/40 | 8/8 | 20/48 |
| GraphRAG + ký hiệu | 31/40 | 19/40 | 21/40 | 19/40 | 8/8 | 27/48 |
| Cho sẵn biểu thức chuẩn | 40/40 | 40/40 | 40/40 | 40/40 | 8/8 | 48/48 |

Đúng biểu thức hoặc nhận diện ngoài phạm vi 26/48. Đúng đồng thời biểu thức, đáp án và nguồn hoặc từ chối đúng 26/48. Xác nhận 9, thay 13, từ chối 26. So với LLM trên cùng các dòng, có 12 câu chuyển từ sai sang đúng và 3 câu chuyển từ đúng sang sai.

Đã từ chối cả 48 lượt bỏ một dòng được trích khỏi tập tài liệu khi thực thi lại biểu thức dự đoán. Kiểm tra này xác nhận sự phụ thuộc vào nguồn, chưa xác nhận cách hiểu câu hỏi.

Các câu còn sai gồm N02, N03, N06, N08, N09, N10, N11, N12, N14, N15, N20, N21, N23, N24, N26, N27, N31, N32, N33, N38, N39.

### Sau điều chỉnh, cùng 48 câu

| Phương pháp | Đủ dòng | Đúng đáp án | Đúng tập nguồn | Đúng cả hai | Từ chối đúng | Tổng đúng |
|---|---:|---:|---:|---:|---:|---:|
| Lookup + LLM | 24/40 | 11/40 | 6/40 | 6/40 | 7/8 | 13/48 |
| GraphRAG + LLM | 32/40 | 22/40 | 23/40 | 20/40 | 7/8 | 27/48 |
| Lookup + ký hiệu | 24/40 | 18/40 | 20/40 | 17/40 | 7/8 | 24/48 |
| GraphRAG + ký hiệu | 32/40 | 23/40 | 28/40 | 22/40 | 7/8 | 29/48 |
| Cho sẵn biểu thức chuẩn | 40/40 | 40/40 | 40/40 | 40/40 | 8/8 | 48/48 |

Đúng biểu thức hoặc nhận diện ngoài phạm vi 28/48. Đúng đồng thời biểu thức, đáp án và nguồn hoặc từ chối đúng 28/48. Xác nhận 21, thay 16, từ chối 11. So với LLM trên cùng các dòng, có 7 câu chuyển từ sai sang đúng và 5 câu chuyển từ đúng sang sai.

Đã từ chối cả 70 lượt bỏ một dòng được trích khỏi tập tài liệu khi thực thi lại biểu thức dự đoán. Kiểm tra này xác nhận sự phụ thuộc vào nguồn, chưa xác nhận cách hiểu câu hỏi.

Các câu còn sai gồm N01, N04, N07, N09, N10, N12, N16, N22, N25, N27, N31, N34, N35, N36, N37, N38, N39, N40, N42.

### Kiểm tra sau khi khóa bộ phân tích, 24 câu mới

| Phương pháp | Đủ dòng | Đúng đáp án | Đúng tập nguồn | Đúng cả hai | Từ chối đúng | Tổng đúng |
|---|---:|---:|---:|---:|---:|---:|
| Lookup + LLM | 12/20 | 10/20 | 8/20 | 8/20 | 3/4 | 11/24 |
| GraphRAG + LLM | 17/20 | 14/20 | 10/20 | 10/20 | 3/4 | 13/24 |
| Lookup + ký hiệu | 12/20 | 12/20 | 12/20 | 12/20 | 4/4 | 16/24 |
| GraphRAG + ký hiệu | 17/20 | 17/20 | 17/20 | 17/20 | 4/4 | 21/24 |
| Cho sẵn biểu thức chuẩn | 19/20 | 19/20 | 19/20 | 19/20 | 4/4 | 23/24 |

Đúng biểu thức hoặc nhận diện ngoài phạm vi 22/24. Đúng đồng thời biểu thức, đáp án và nguồn hoặc từ chối đúng 21/24. Xác nhận 11, thay 8, từ chối 5. So với LLM trên cùng các dòng, có 8 câu chuyển từ sai sang đúng và 0 câu chuyển từ đúng sang sai.

Đã từ chối cả 37 lượt bỏ một dòng được trích khỏi tập tài liệu khi thực thi lại biểu thức dự đoán. Kiểm tra này xác nhận sự phụ thuộc vào nguồn, chưa xác nhận cách hiểu câu hỏi.

Các câu còn sai gồm T07, T10, T19.

48 câu đầu được dùng để phát triển bộ phân tích sau khi xem lỗi. Chỉ 24 câu cuối được viết sau khi khóa bộ phân tích. T19 cần năm dòng, vượt ngân sách bốn dòng nên từ chối an toàn vẫn tính là chưa giải được. Cả hai bộ cùng dựa trên ảnh chụp chính sách, do cùng người triển khai biên soạn và chưa qua đánh giá của chuyên gia bên ngoài.

## BPIC2017 thật, quyền mô phỏng

| Tập | Hồ sơ | Sự kiện | Quyết định khớp | Đúng ý định | Khớp phản hồi | Khớp lượt có nguồn |
|---|---:|---:|---:|---:|---:|---:|
| external | 30,645 | 1,168,710 | 674,190 | 12/12 | 367,740/367,740 | 29,920/29,920 |
| dev | 125 | 4,800 | 2,750 | 12/12 | 1,500/1,500 | 131/131 |

Mỗi ý định được phân loại một lần rồi thực thi cục bộ theo từng hồ sơ. Đối chứng là đầu ra kỹ thuật và dẫn chứng được phép của hệ thống cũ. Đây là phép kiểm nhất quán nội bộ. Mọi chỉ số và dấu quyết định của bản chạy lại v6.2 đều khớp kết quả lưu, trừ thời gian chạy không so sánh. Quyền gốc vẫn cho phép 46.485/70.162 lượt chứng minh trực tiếp (66,25%). Không tính thêm xác nhận có chữ ký hay cấp quyền dự phòng.

## Chi phí suy luận quan sát được

| Giai đoạn | Lô | Token đầu vào | Token đầu ra |
|---|---:|---:|---:|
| runs | 25 | 36,898 | 21,034 |
| plans | 12 | 12,793 | 7,909 |
| reader | 12 | 20,813 | 11,755 |

runs gồm phân loại câu hồ sơ, phân tích lần đầu và các đối chứng. plans là phân tích lần hai. reader chấm LLM trên cùng tài liệu với bộ thực thi mới. Đối chứng lookup trên 48 câu phát triển dùng lại đáp án đầu vì truy xuất phẳng không phụ thuộc biểu thức. Lô lookup phát triển và lô đọc mới khác thứ tự câu. Trên 24 câu kiểm tra cuối, các lô dùng chung mã và thứ tự.
