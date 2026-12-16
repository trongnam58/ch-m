# Kiểm định trước thực nghiệm BPIC2017

## Kết quả kiểm tra lại trên v2

**Đạt điều kiện kỹ thuật cho D1, D2, D3 và so sánh truy xuất.** Dùng [hướng dẫn chạy v2](BPIC2017_WORKFLOW_V2.md) và [khóa v2](../configs/loan_benchmark_lock_v2.json). Tập kiểm tra D1/D2 chỉ được chuẩn bị và xác minh đầu vào. Chưa chạy đánh giá chính thức, chưa sàng lọc toàn log bằng v2 và chưa chấm gói kín Điều 8.

- Chạy `python -m pytest -q tests qa/test_loan_preflight.py` có **773 bài đạt, 22 bài bỏ qua**, 48.515 kiểm tra con đạt và một cảnh báo. 20 kiểm thử BPIC cũ chạy lại trên bản sao dữ liệu lưu trữ và hai kiểm thử Cypher trên Neo4j tạm đều đạt. Đó là ba lượt chạy riêng. Bộ QA chuyển sang giao thức v2 đạt 22/22. Có 12 kiểm thử hồi quy riêng trong [test_loan_v2.py](../tests/test_loan_v2.py).
- `preflight --strict` đã tái lập dự đoán dev và xác minh tệp nguồn, dữ liệu cùng MiniLM. `--require-legal` trả mã 1 khi thiếu gói đã duyệt. Cấu hình gốc có 0/6 thành phần đủ điều kiện chấm pháp lý. Ruff đạt trên nhóm tệp sửa cho v2. `pip check` và `git diff --check` đạt.
- Bản QA nguyên gốc nằm trong [gói v1](../archive/bpic2017-workflow-v1.zip). Bộ QA v2 giữ phép đo khả năng đoán từ chối bằng danh mục làm đối chứng âm và kiểm tra thêm D2. Kết quả 22/22 chưa xóa hạn chế cấu trúc của D1. Bảng 19 ca ở phần lưu trữ mô tả tình trạng trước khi sửa.

| Nhóm vấn đề v1 | Cách xử lý trong v2 |
|---|---|
| Rò nhãn qua mã và suy ra BASELESS từ phạm vi | CLI chỉ nhận `uid,label` khi so sánh mù. D1 giữ nguyên gold. D2 có đủ ba nhãn cho từng biểu thức và cả ba nhãn trong nhóm thiếu lịch sử |
| Quyền sở hữu và lifecycle | Đánh dấu mâu thuẫn giữa các mã, chuẩn hóa lifecycle, chuyển trường hợp liên quan chưa xác minh sang REVIEW |
| Chứng cứ, nhãn, pilot và phiếu | Kiểm tra danh sách khóa, protocol, mã băm, căn cứ, nút sự kiện trong KG gốc và phần chỉ đọc của phiếu |
| Truy xuất | Tách mốc B1 khỏi OfferID. Tách tỷ lệ có mốc khỏi recall tại mốc. Đếm dòng khác chủ sở hữu ở E9 và dùng kiểu số nguyên |
| Đầu vào và đầu ra | Khóa 10 tệp dữ liệu, chuẩn hóa LF cho khóa, kiểm tra bất biến quyết định và tính lại chỉ số từ dự đoán đã lưu |
| Thời gian, trường rỗng và dòng chứng cứ | Giữ nano giây UTC, loại mã hồ sơ rỗng, nhận biết thuộc tính thiếu, giữ dòng minh họa và bỏ qua thời gian không liên quan đến phép kiểm tồn tại |

### Kết quả QA trên dev

| Phép kiểm | Kết quả | Cách diễn giải |
|---|---|---|
| D1, kênh chính | 150/150 nhãn khớp, 100 quyết định, 91 mẫu có kích hoạt | Có 9 trường hợp thỏa do không có mốc kích hoạt. Danh mục đủ tách 50 mẫu BASELESS trên dev |
| D2 | 176/176 nhóm đúng cả năm mẫu. 880/880 nhãn khớp | Đối chứng chỉ dùng vết quan sát đạt 79,09%. Cứ thiếu lịch sử là từ chối đạt 96,82%, sai 28 mẫu có chứng cứ xác định |
| E0, 125 hồ sơ thật, 168 offer, 4.800 sự kiện | B1 tìm 64 dòng đúng trong 89 dòng, 25 dòng thuộc offer khác. B2 và B3 cùng đúng 64/64. B4 đúng 63, từ chối 1 trong 64 truy vấn | Chưa có căn cứ kết luận MiniLM hay KG vượt SQL. Khi che mã ở E1/E2, B1 còn đủ mốc, KG mất lần lượt 5 và 20 mốc |
| Chứng cứ pháp lý | 1.008/1.008 đơn vị chuyển duyệt. Có 672 thiếu kênh, 168 chưa xác nhận ngữ nghĩa và 168 cần hồ sơ quyền rút | Chưa ước lượng độ chính xác pháp lý hay hiệu quả tiết kiệm thời gian |

Kết quả lưu cục bộ tại `results/loan/workflow_v2/dev/` và `results/loan/qa_v2_dev/`. Tệp `summary.json` chứa số liệu tóm tắt và mã băm, `review.html` là một hồ sơ minh họa. Đã chạy lại truy xuất trên KG đã lưu, số liệu của cả 12 kịch bản khớp. Thời gian chạy được ghi riêng.

---

## Biên bản v1 lưu trữ

Các kết luận và lệnh từ đây tới cuối tệp thuộc mã nguồn v1. Dùng thư mục riêng khi tái hiện bản cũ.

**Khuyến nghị tạm hoãn chốt kết quả chính thức.** Luồng thực thi 22 quy tắc trên log gốc và phép tái hiện benchmark công khai đã chạy ổn định trên dev. Chưa đủ căn cứ để dùng điểm này chứng minh năng lực suy ra quy tắc, nhận biết thiếu bằng chứng độc lập hay phát hiện vi phạm pháp luật. Các luồng phê duyệt bằng chứng và so sánh truy xuất còn có lỗi ảnh hưởng đến kết luận.

Phạm vi kiểm tra là bản làm việc cục bộ với giao thức `bpic2017-workflow-v1`. SHA-256 của tệp khóa là `31dba3e0931561e2537d0405dc3e97e5d3be8ab31c635ea1612933eb84ad5f08`. Đợt QA chỉ bổ sung [bộ kiểm tra độc lập](../qa/test_loan_preflight.py) và báo cáo này. Không sửa quy tắc, cấu hình, khóa, nhãn hoặc đầu ra đã lưu. Không chấm tập `heldout_test`, không sử dụng gói holdout pháp lý nội bộ, không chạy toàn bộ log để lấy kết quả thực nghiệm. Không gọi dịch vụ LLM bên ngoài.

## Quyết định theo mục tiêu

| Mục tiêu | Kết luận kiểm thử | Điều kiện trước khi công bố |
|---|---|---|
| Tái hiện 30 biểu thức công khai | Chạy được với đầu vào đã khóa | Ghi rõ có sẵn biểu thức và phạm vi thủ công. Chỉ sử dụng `uid` khi so sánh mù |
| Đo độ phủ 22 quy tắc trên Parquet gốc | Chưa thấy lỗi chặn ở dữ liệu này | Tách thỏa rỗng, kiểm tra tồn tại, hồ sơ có quan hệ được kích hoạt và số cặp hồ sơ–quy tắc |
| So sánh tỷ lệ từ chối do thiếu bằng chứng | Chưa đủ khả năng phân biệt nguyên nhân | Thêm nhóm đối chứng có cùng biểu thức nhưng khác bằng chứng. Giữ riêng thước đo từ chối do phạm vi |
| Đánh giá tính đúng đắn của quyết định pháp lý | Tạm dừng | Kiểm tra lại gói gold, xử lý xung đột định danh và lifecycle thiếu. Cần nhãn độc lập cùng bằng chứng được xác nhận |
| So sánh KG với truy xuất cấp hồ sơ trong E1–E2 | Tạm dừng kết luận về ưu thế | Tách cách chọn mốc truy vấn khỏi cách tìm chứng cứ hoặc công bố rõ các phương pháp cùng phụ thuộc OfferID |
| Đo hiệu quả hỗ trợ người rà soát | Tạm dừng dùng biểu mẫu làm bằng chứng | Xác minh tính nguyên vẹn của nội dung người đánh giá thực sự nhìn thấy |

## Kết quả đo được

- Cấu hình pytest mặc định có **739 bài đạt, 22 bài bỏ qua** và 48.515 kiểm tra con đạt. Một cảnh báo về backend XES từ pm4py. Độ phủ dòng lệnh thực thi của nhóm 16 tệp liên quan đến hệ thống vay được đo trong tiến trình pytest là 90% (2.423/2.685 câu lệnh), riêng `loan_workflow.py` 96%, bộ chấm benchmark 93% và `loan_reasoner.py` 97%. Con số này không đại diện cho toàn bộ mã nguồn của kho.
- Bật `NSAI_ENABLE_BPIC2017=1` ngay tại thư mục dự án làm một bài thất bại và ba bài lỗi thiết lập do đường dẫn dữ liệu của nhánh cũ đã được chuyển vào kho lưu. Chạy riêng 20 bài cũ trong thư mục tạm với bản sao Parquet, schema, đồ thị và khoản luật từ kho lưu cho **20/20 đạt**. Nhánh hiện tại không cần bật cờ này.
- Hai bài Cypher ban đầu bị bỏ qua do dịch vụ không sẵn sàng. Chạy lại trên Neo4j tạm cô lập, dùng dữ liệu tổng hợp và thư viện cục bộ phiên bản 2026.05.0 cho **2/2 đạt**. Tổng cộng 761 bài hiện có đều đạt qua các lần chạy này, không phải một lần chạy duy nhất.
- Kiểm tra độc lập bằng dữ liệu tổng hợp cho 34.320 tổ hợp quy tắc và vết sự kiện chuẩn đã khớp nhãn, số lần kích hoạt và số lần vi phạm. Tính lại các chỉ số phân lớp, từ chối và biến động theo cặp trên 1.000 mô phỏng cũng khớp. Các phép so sánh này do hai agent thực hiện độc lập với kiểm thử hồi quy.
- Trên 150 mẫu dev, dự đoán không đổi khi đảo thứ tự hồ sơ. Dựng lại bộ đầu vào và chạy trong thư mục tạm cho `predictions.jsonl`, `metrics.json` và `manifest.json` khớp từng byte với bản dev đã lưu. `benchmark verify` qua trên bản khóa hiện tại.
- Trên 125 application thật thuộc dev có 4.800 sự kiện và 168 offer. Cả chế độ expert và chế độ có MiniLM cục bộ chạy được qua dựng KG, truy xuất E0–E7, kiểm ký hiệu, xuất hồ sơ và báo cáo HTML. Khi chưa gây nhiễu, KG tìm đúng 64/64 bản ghi tạo offer có mốc tham chiếu. Đây là kiểm tra kỹ thuật liên kết cùng định danh.
- Cả hai cấu hình trả `REVIEW` ở cả **1.008/1.008 cặp offer–khoản**. Có 672 cặp thiếu kênh bằng chứng, 168 cặp chưa xác nhận ngữ nghĩa hoạt động và 168 cặp thuộc quyền cần rà bằng tài liệu. Đây là hệ quả của [điều kiện đo lường](../src/evaluation/loan_compliance.py#L438) và [ánh xạ mặc định](../configs/loan_evidence.json). Không có mẫu đủ điều kiện để tính độ chính xác quyết định pháp lý từ lần chạy này. MiniLM chỉ xếp hạng ứng viên.
- Kiểm tra chất lượng đầu vào 1.202.267 sự kiện thuộc 31.509 hồ sơ gốc không thấy mã hồ sơ, mã sự kiện, hoạt động, lifecycle hay thời gian bị thiếu. Không có mốc thời gian lẻ dưới micro giây. Các dòng `O_Create Offer` đều thiếu OfferID trực tiếp nên ví dụ xung đột hai mã trên cùng dòng dưới đây là ca giả lập. Cần phân biệt với rủi ro gán sai liên kết khi bổ sung bằng chứng.
- `pip check` qua. Ruff không phát hiện lỗi trong các mô-đun loan và bộ QA mới. Khi quét toàn bộ `scripts`, `src` và `tests`, Ruff ghi nhận 1.564 vấn đề, chủ yếu về kiểu chú thích và quy ước mã. Nhóm kiểm tra tên chưa định nghĩa, thiếu import trong `__all__` và định nghĩa lại không báo lỗi. Nhiều tệp của luồng hiện tại, bao gồm khóa và bộ kiểm, đang chưa được Git theo dõi. Một bản clone từ HEAD chưa đủ để tái lập trạng thái này.

## 19 ca chưa đạt trong bộ QA bổ sung

Các ca dưới đây được thiết kế để tìm phản ví dụ. **19 ca chưa đạt trên 22 ca kiểm tra không phải tỷ lệ lỗi dự kiến trên hồ sơ thực**. Một nguyên nhân có thể làm nhiều ca không đạt. P1 ảnh hưởng trực tiếp đến tính hợp lệ của kết luận trong nhánh được nêu. P2 là lỗi kiểm tra dữ liệu, cách đo hoặc khả năng tái lập. P3 là lỗi đầu ra. Số thứ tự trong ngoặc chỉ số ca.

### Phần cần xử lý trước khi kết luận nghiên cứu

| Mức | Vị trí | Phản ví dụ đã tái hiện | Tiêu chí khắc phục |
|---|---|---|---|
| P1 (1) | [Nhập dự đoán đối chứng](../src/evaluation/loan_benchmark.py#L243) | Chỉ đọc tiền tố ENT, CON hoặc BAS của `benchmark_id` đã đoán đúng 150/150 nhãn dev. Bộ chấm vẫn nhận bản dự đoán này. Luồng dự đoán nội bộ chỉ nhận `uid` và đã vượt kiểm tra tách trường | Dùng `uid` cho so sánh mù. Đánh dấu rõ dự đoán nhập bằng mã gốc là không mù. Việc ghép mã sau dự đoán tự nó không chứng minh rò nhãn |
| P1 (1) | [Danh mục](../configs/loan_workflow.json) và [phân nhóm](../src/evaluation/loan_benchmark.py#L75) | Trên dev, chỉ xét biểu thức có nằm trong 22 quy tắc chính cũng tách đúng 50 trường hợp BASELESS và 100 trường hợp còn lại mà không đọc sự kiện. Đây là giới hạn thiết kế dữ liệu. Không có bằng chứng bộ kiểm trực tiếp đọc đáp án | Với cùng một biểu thức, tạo cặp đầy đủ, thiếu dữ kiện và có dữ kiện trái điều kiện. Báo riêng kết quả theo phạm vi viết tay và khả năng phản ứng với thay đổi dữ liệu |
| P1 (2) | [Phân quyền sở hữu và lifecycle](../src/evaluation/loan_compliance.py#L276) | Với ánh xạ được duyệt trong dữ liệu giả, tạo offer có OfferID=x nhưng EventID=y trùng offer khác vẫn cho `ORDER_SATISFIED` ở x. Khi dấu vết đánh giá bị thiếu lifecycle, bộ kiểm bỏ qua sự kiện và cho `ORDER_ALERT` dù chưa biết nó có hoàn thành hay không | Dùng chung điều kiện xác minh chủ sở hữu giữa các luồng. Chuyển `REVIEW` khi có xung đột chưa giải quyết hoặc lifecycle của bằng chứng liên quan bị khuyết |
| P1 (2) | [Gói gán nhãn](../scripts/run_loan_compliance.py#L958) và [bộ chấm](../scripts/run_loan_compliance.py#L1043) | Thay nội dung `evidence.jsonl` mà kết quả vẫn được chấm. Thay `protocol.json` bằng `{}` khiến bộ chấm nhận cả nhãn không có căn cứ | Xác minh schema, hash bằng chứng, tập hồ sơ và khóa offer–khoản. Tách chế độ CSV rời tường minh, từ chối gói có protocol hỏng |
| P1 (1) | [So sánh truy xuất](../src/evaluation/loan_retrieval.py#L264) | Với một hồ sơ có giờ chấp nhận còn nguyên nhưng OfferID bị che, recall của phương pháp cấp hồ sơ giảm từ 1 xuống 0 vì dùng chung tập mốc đã ghép theo offer. Trên dev E1 và E2, hai phương pháp cùng mất 5 và 20 mốc tương ứng | Tạo truy vấn cấp application trực tiếp từ case và thời điểm. Tách tỉ lệ mất mốc khỏi recall có điều kiện. Nếu chủ đích dùng chung mốc phải mô tả rõ phạm vi so sánh |
| P1 (1) | [Dữ liệu thực nghiệm người duyệt](../scripts/study_loan_offer_review.py#L118) | Sửa `screening_evidence` trong biểu mẫu về `{}` sau phân công, bộ tổng hợp vẫn nhận phiếu cùng câu trả lời | Băm các trường chỉ đọc của từng phiếu, bao gồm bằng chứng và mốc thời gian. Chỉ cho phép người duyệt thay đổi đáp án, căn cứ và thời lượng |

### Tính toàn vẹn, trường hợp biên và định dạng kết quả

| Mức | Vị trí | Phản ví dụ đã tái hiện | Tiêu chí khắc phục |
|---|---|---|---|
| P2 (1) | [Bộ chấm chứng cứ](../src/evaluation/loan_retrieval.py#L53) | Tham chiếu một sự kiện không tồn tại vẫn được chấm, khiến lỗi gold bị tính thành lỗi truy xuất | Kiểm tra nút trong KG gốc của đúng application, cho phép nút thật mà bộ dự đoán bỏ sót |
| P2 (2) | [Kiểm tra khóa](../scripts/loan_benchmark.py#L123) | Với bản sao khóa có `bundle_sha256={}`, thư mục đầu vào không tồn tại cũng qua kiểm tra. Khi chỉ thay dấu xuống dòng của bản sao khóa, `check_lock` qua nhưng `verify_run` từ chối bản dev cũ | Yêu cầu đầy đủ sáu tên tệp, định dạng SHA-256 và thư mục thực. Cố định LF cho tệp khóa hoặc băm biểu diễn chuẩn. Bản hiện tại đang đủ sáu tệp |
| P2 (1) | [Kiểm tra đầu vào chấm điểm](../src/evaluation/loan_benchmark.py#L226) | Một dự đoán giả `BASELESS` có `active=true` cho độ phủ kích hoạt 100% trong khi độ phủ quyết định bằng 0% | Từ chối tổ hợp trạng thái bất khả thi. Kiểm tra bất biến `active ≤ decided ≤ n` cho từng nhóm |
| P2 (2) | [Độ chính xác thời gian](../src/kg/loan_workflow.py#L161) | R15 vượt giới hạn 14 ngày đúng 1 ns vẫn thỏa. R01 đảo thứ tự khi hai mốc chỉ cách nhau 1 ns và nguồn xếp ngược | Dùng thời gian UTC giữ được nano giây, chỉ dùng thứ tự nguồn nếu hai thời điểm thực sự bằng nhau |
| P2 (1) | [Nhóm hồ sơ](../scripts/loan_benchmark.py#L207) | Hai sự kiện có mã hồ sơ toàn khoảng trắng bị ghép thành một hồ sơ hợp lệ | Từ chối mã rỗng hoặc chỉ có khoảng trắng trước khi nhóm |
| P2 (1) | [Điều kiện thuộc tính](../src/kg/loan_workflow.py#L184) | R13 coi `ApplicationType` toàn khoảng trắng là điều kiện sai và trả thỏa rỗng | Coi chuỗi trắng là giá trị thiếu đối với trường điều kiện cần thiết |
| P2 (1) | [Xử lý thời gian thiếu](../src/kg/loan_workflow.py#L205) | R21 đã có dòng chi phí dương nhưng một sự kiện khác thiếu giờ khiến cả phép kiểm bị từ chối | Quy định riêng mẫu nào phụ thuộc thứ tự. Không loại phép kiểm tồn tại chỉ vì hoạt động không liên quan thiếu thời gian |
| P3 (1) | [Dòng chứng cứ](../src/kg/loan_workflow.py#L226) | R21 có chi phí bằng 0 cho đúng nhãn trái điều kiện nhưng mất chỉ số dòng quan sát | Giữ dòng minh họa giá trị không đạt khi sự kiện thực sự tồn tại |
| P3 (1) | [Bộ đếm truy xuất](../src/evaluation/loan_retrieval.py#L319) | Nhóm có đúng một truy vấn ghi `false` vào trường số đếm thay cho `0` | Chuyển giá trị đếm sang số nguyên trước khi cập nhật hoặc xuất JSON |

Ba ca bổ sung đạt gồm tái hiện dev khi đảo thứ tự đầu vào, tính nhất quán của kết luận khi bật MiniLM và phép thử thay bằng chứng trên cùng biểu thức số kỳ. Ở phép thử cuối, số kỳ thiếu, bằng 0 và bằng 12 cho lần lượt `BASELESS`, `CONTRADICTED` và `ENTAILED`. Đây là bằng chứng ở mức ví dụ kiểm thử cho khả năng phản ứng của bộ kiểm.

### Giới hạn của xác minh bằng mã băm

Một manifest và tệp đầu ra cùng bị thay rồi tính lại mã băm có thể tự nhất quán. Xác minh bằng mã băm cục bộ chỉ giúp nhận ra khác biệt so với bản tham chiếu còn nguyên vẹn. Để có thể kiểm toán sau khi công bố nên lưu độc lập khóa và manifest, kiểm tra số dòng, khóa ghép, tên tập, kiểu cờ `exploratory` và tính lại điểm từ dữ liệu đã dự đoán. Đợt kiểm tra này không phát hiện dấu hiệu bản dev đã lưu bị sửa.

## Tái hiện kết quả

Từ thư mục gốc với Python 3.11.9, dùng môi trường có các gói kiểm thử, dữ liệu dev và MiniLM cục bộ. Bộ QA mới nằm ngoài đường dẫn mặc định `testpaths = tests` và phải được gọi đích danh. Các phản ví dụ chưa được khắc phục sẽ làm lệnh cuối trả về mã thoát 1. Không đánh dấu bỏ qua hay chuyển các lỗi đã tái hiện thành bài đạt.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -m pip check
& $py scripts/run_pipeline.py benchmark verify --out results/loan/workflow_v1
& $py -m pytest -q --tb=short
& $py -m pytest qa/test_loan_preflight.py -q --tb=short
```

Nếu di chuyển sang máy mới, cần dựng lại dev và chuẩn bị encoder theo [giao thức benchmark](BPIC2017_WORKFLOW_BENCHMARK.md) và [hướng dẫn MiniLM](BPIC2017_EVIDENCE_WORKFLOW.md). Kiểm thử Cypher cũ ghi và thay thế các nút có nhãn của bộ kiểm. Chỉ kết nối tới cơ sở dữ liệu kiểm thử riêng. Các bài kiểm thử cũ có thể bị bỏ qua với cấu hình mặc định.

## Thứ tự xử lý đề xuất

1. Giữ nguyên bản v1 và lưu bản mã nguồn có thể tái lập. Lập phiên bản sửa lỗi riêng trước khi chạm mã nằm trong khóa.
2. Ưu tiên ngăn tự động kết luận khi thiếu lifecycle hoặc có xung đột bằng chứng, rồi kiểm tra tính toàn vẹn gói gán nhãn và phiếu người duyệt.
3. Tách đối chiếu bằng `uid` khỏi nhập kết quả lịch sử. Dùng cùng một biểu thức cho các trường hợp có và thiếu bằng chứng. Không chỉnh sửa gold công khai để khớp bộ kiểm.
4. Tách mốc truy xuất cấp hồ sơ khỏi bước nối offer, kiểm thử lại E0–E7, xử lý các trường hợp biên và xác minh số liệu. Chạy lại bộ QA trước khi quyết định chốt phiên bản.
5. Giữ tập đánh giá chính thức cho người thực nghiệm. Ghi trước tiêu chí, nhóm mẫu và phạm vi khẳng định của bài báo.
