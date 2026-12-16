# Kiểm tra hồ sơ và bằng chứng BPIC2017

Hệ thống đọc bản Directive 2008/48/EC trong [KG nguồn](../data/processed/loan_policy_2008_48.json). Mỗi lần chạy kết hợp quy tắc từ khoản nguồn với đồ thị của từng application. Khi chưa biết đối tượng áp dụng, ý nghĩa hoạt động hoặc độ phủ của kênh ghi nhận, bộ kiểm giữ trạng thái `REVIEW`. Xem [giới hạn của dữ liệu](BPIC2017_DATA_LIMITS.md) và [cách nhập chứng từ, phạm vi và liên kết đã duyệt](BPIC2017_LOAN_COMPLIANCE.md).

## Chạy cục bộ

Các lệnh dưới đây dùng Python 3.11 trong môi trường dự án, chạy từ thư mục gốc. `experiment` tạo thư mục mới. Có thể thêm `--events path/to/events.parquet` hoặc truyền XES. Khi bỏ qua tùy chọn này, chương trình đọc log mặc định trong `~/nsai_archive_bpic2017/data/interim`.

```powershell
python -m pip install -r requirements-loan.txt
python scripts/run_pipeline.py experiment --out results/loan/expert_v2
```

Chế độ mặc định dùng bộ quy tắc chuyên gia và không gọi API. Muốn xếp hạng các gợi ý nghiệp vụ bằng mô hình neural cục bộ, cài thêm các thư viện và tải một lần hai tệp MiniLM đã khóa phiên bản. Máy chạy kiểm tra có thể dùng lại KG đã biên dịch ngay cả khi không có mô hình.

```powershell
python -m pip install -r requirements-loan-neural.txt
python scripts/fetch_loan_encoder.py
python scripts/run_pipeline.py knowledge --encoder results/loan/encoder --out results/loan/knowledge_workflow_v2.json
python scripts/run_pipeline.py experiment --knowledge results/loan/knowledge_workflow_v2.json --stress --out results/loan/hybrid_workflow_v2
```

Cũng có thể dùng trực tiếp `experiment --encoder results/loan/encoder`. Khi truyền `--knowledge`, hãy giữ tệp JSON và manifest cạnh nhau. Cần dựng lại nếu thay đổi KG nguồn, cấu hình ánh xạ, từ điển nghiệp vụ hay tập `--clauses`. Từng chế độ dùng chung đồ thị ngữ cảnh. Các chế độ sinh quy tắc `text` và `graph` sử dụng LLM khi được chọn tường minh qua `--modes`. Đây là tùy chọn độc lập với MiniLM.

## Đọc kết quả

| Tệp | Nội dung |
|---|---|
| `inventory.json` | Điều, khoản, phụ lục và các chứng từ cần xem |
| `knowledge.json` | Đồ thị pháp lý và nghiệp vụ nếu dựng trong lần chạy. Nếu dùng lại tệp ngoài, xem mục `knowledge` của manifest |
| `context.jsonl` | Mỗi application có các node offer và sự kiện. Cạnh `credit_edges` giữ cách nối điểm tín dụng tách riêng khỏi liên kết pháp lý đã duyệt |
| `expert.rules.json` | Quy tắc, trích dẫn, khoảng ký tự và đồ thị quy tắc |
| `expert.jsonl` | Mỗi dòng ứng với một offer và khoản. Có đường đi chứng cứ, lý do và nhiệm vụ kiểm duyệt |
| `expert.cases.jsonl` | Tổng hợp từng application, tách các phép rà nghiệp vụ khỏi trạng thái pháp lý |
| `expert.review.csv` | Những dòng cần duyệt và cảnh báo thứ tự |
| `expert.jsonl.manifest.json` | Hàm băm đầu vào và kết quả, cấu hình, số lượng theo khoản, nguyên nhân và phép rà |
| `retrieval.json` | So sánh application, SQL, KG và MiniLM kết hợp KG nếu có xếp hạng |
| `experiment.json` | Chỉ mục và SHA-256 các tệp trong lần chạy |

Có thể tạo một báo cáo HTML mở ngoại tuyến. Tên `expert` trong các lệnh dưới đây tương ứng với chế độ sinh quy tắc đã chọn. Nếu chạy `check` độc lập, truyền `--dossiers` khi kiểm và `--cases` khi xuất báo cáo nếu tên tệp khác mẫu.

```powershell
$run = "results/loan/hybrid_workflow_v2"
$id = (Get-Content -Encoding utf8 "$run/expert.cases.jsonl" -TotalCount 1 | ConvertFrom-Json).case_id
python scripts/run_pipeline.py case --candidate "$run/expert.jsonl" --case-id $id --out "$run/review.html"
```

Mỗi mục pháp lý cho biết tình trạng của **một thành phần**. Trong tệp tổng hợp, `SATISFIED` và `VIOLATION_ALERT` tương ứng `ORDER_SATISFIED` và `ORDER_ALERT` ở đầu ra chi tiết. `NOT_APPLICABLE` tương ứng `OUT_OF_SCOPE` theo phạm vi đã được duyệt. `REVIEW` giữ nguyên. Cảnh báo cần chuyên gia xác minh. Nếu chỉ có dữ liệu công khai, cả sáu khoản có thể cùng yêu cầu kiểm duyệt.

## Cách sử dụng tri thức

1. Đồ thị giữ ID khoản và dẫn chiếu. Các cụm từ chỉ nghĩa vụ, quyền và cấm được đánh dấu `DraftMention` kèm khoảng ký tự để đọc lại. Chúng có thể bỏ sót hoặc hiểu sai phủ định. Chỉ sáu mục trong [danh mục](../configs/loan_rule_catalog.json) có quy tắc tham chiếu, gồm năm phép kiểm thứ tự và một tác vụ rà quyền rút. Mục 22(2) minh họa điều cấm cần tra văn bản, không đưa vào ma trận chấm tự động.
2. [Từ điển 11 vai trò](../configs/loan_domain.json) mô tả chứng từ, kênh ứng viên và tín hiệu gián tiếp. Mỗi vai trò liên kết với cấu hình [loan_evidence.json](../configs/loan_evidence.json). Để cấp trạng thái đã xác nhận cần nguồn và người kiểm tra nghiệp vụ. Nhãn `Limit raise` chỉ khởi tạo việc xác minh tăng hạn mức. Việc thiếu nhãn này không tự loại hồ sơ khỏi phạm vi.
3. MiniLM nhận tên hoạt động và mô tả vai trò. Tệp KG lưu ba ứng viên ngữ nghĩa gần nhất và danh sách xếp hạng đã lọc theo từ điển. Cosine đo độ tương đồng văn bản. Bộ kiểm không dùng cosine để phê duyệt ánh xạ, điền trường thiếu hoặc suy ra hành vi đã xảy ra.
4. KG hồ sơ nối sự kiện với offer bằng định danh hoặc liên kết có căn cứ. Khi truy xuất, chương trình đối chiếu chủ sở hữu, lifecycle, kênh đã duyệt và cạnh chứng cứ. Các dòng sai thứ tự vẫn được giữ để phát hiện mâu thuẫn. Nếu thiếu mốc hoặc mã sự kiện đã ánh xạ, người duyệt nhận tác vụ xác minh. Điều 14(1) chỉ hỗ trợ rà chứng từ và cửa sổ danh nghĩa khi biết mốc bắt đầu.
5. [Các phép rà nghiệp vụ](../configs/loan_observations.json) áp dụng cho sự kiện `complete` của từng offer. Có thể cấu hình `existence`, `absence`, `precedence`, `response`, `positive_score` và `within`. Hai trường `when`, `unless` kiểm tra sự hiện diện của hoạt động điều kiện và ngoại lệ trên cùng offer. `within` yêu cầu mốc `trigger`, hành động đích `activity` và giới hạn `seconds` dương, tính theo thời lượng thực với biên trên đóng. Đồng thời gian được coi là chưa rõ. Quyền rút sử dụng ngày lịch riêng. `no_witness` chỉ cho biết chưa tìm thấy dòng phù hợp trong log.

## Đo lường

Có thể chạy lại riêng phần truy xuất trên context đã tạo, không cần gọi LLM hay thay đổi tệp gốc.

```powershell
python scripts/run_pipeline.py retrieval --context-graph "$run/context.jsonl" --knowledge results/loan/knowledge_workflow_v2.json --stress --seed loan-evidence-v1 --out "$run/study.json"
```

Mỗi truy vấn lấy những dòng tạo offer trước một lần chấp nhận. Đối chiếu với định danh trên log gốc. Báo cáo riêng nhóm nhiều offer và số bị loại vì thiếu mốc, thiếu dòng tham chiếu hoặc xung đột mã. Truy vấn SQL và đồ thị có cùng quy ước về ID. Hai phương pháp có thể cho kết quả bằng nhau. Precision và recall cộng gộp số cặp truy vấn–dòng sự kiện. Mẫu số bằng 0 được xuất là `null`. Các tỷ lệ này đo liên kết bản ghi, chưa phản ánh đúng sai về pháp lý.

| Kịch bản | Thay đổi trên bản sao của dữ liệu dùng cho phép rà |
|---|---|
| E0 | Giữ nguyên |
| E1, E2 | Che OfferID ở mốc chấp nhận với xác suất 10% và 30% theo hàm băm của seed, hồ sơ và sự kiện |
| E3 | Che thời điểm tạo |
| E4 | Che điểm tín dụng |
| E5 | Gán chéo OfferID trên dòng tạo trong hồ sơ nhiều offer, giữ EventID |
| E6 | Cắt trước lần chấp nhận cuối |
| E7 | Thêm dòng tạo có điểm trái ngược |
| E8 | Bỏ lifecycle ở dòng tạo |
| E9 | Chèn dòng tạo gắn với offer khác |
| E10 | Hạ độ chính xác của thời gian xuống ngày UTC |
| E11 | Thay đổi ghi chú không liên quan để kiểm tra tính bất biến |

Tập truy vấn tham chiếu được khóa trước khi gây nhiễu. Mốc bị che hoặc biến mất vẫn nằm trong mẫu số. `changed_applications` báo mức tác động thực tế. Các kịch bản chỉ áp dụng cho truy xuất dòng tạo và tín hiệu điểm. Không dùng các dòng nhân tạo làm nhãn pháp lý.

### Nhãn do người duyệt cung cấp

Gói `annotation` v2 đi kèm `protocol.json`, `integrity.json`, `evidence.jsonl` và `labels.csv`. Giữ đủ các dòng của mẫu, kể cả dòng chưa duyệt. Ghi căn cứ cho mỗi nhãn đã duyệt. Để chấm gói cũ thiếu `integrity.json`, tạo gói mới ở thư mục riêng với cùng đầu vào, phạm vi, cỡ mẫu và seed. Đối chiếu chứng cứ và các khóa trước khi chuyển nhãn. Phiếu cũ dùng để loại trừ pilot vẫn cần đúng log và tệp chứng cứ. Xem [điều kiện đo riêng](BPIC2017_WORKFLOW_V2.md).

Dùng `--labels reviewed.csv` để chấm trạng thái thành phần theo [giao thức gán nhãn](BPIC2017_LOAN_COMPLIANCE.md). `unsupported_verdict_rate` đếm những quyết định tự động có tham chiếu `REVIEW` chia cho số quyết định tự động đã có nhãn trong các thành phần đủ điều kiện. Xem thêm [thiết kế đánh giá thời gian và lỗi của người duyệt](BPIC2017_OFFER_SCREENING.md).

Dùng `--evidence-labels reviewed.jsonl` nếu có tập sự kiện tham chiếu độc lập. Mỗi dòng ghi đủ tập event node phù hợp với một vai trò, theo mẫu minh họa bên dưới. Khi có nhiều dòng cùng EventID hãy dùng khóa node phân biệt lần xuất hiện. Mảng rỗng là xác nhận không có sự kiện phù hợp. Bỏ qua đơn vị chưa được duyệt. Giữ cùng phiên bản log và danh mục giữa các phương pháp.

```json
{"case_id":"app","offer_id":"y","clause":"Art8(1)","role":"agreement_concluded","event_nodes":["event:accepted"],"reviewer":"reviewer-1","basis":"Synthetic example"}
```

```powershell
python scripts/run_pipeline.py score-evidence --candidate "$run/expert.jsonl" --context-graph "$run/context.jsonl" --evidence-labels reviewed.jsonl --out "$run/evidence-score.json"
```

Đánh giá riêng các dòng có kênh được xác nhận, toàn bộ ứng viên và ứng viên xếp đầu. So sánh cùng nhãn giữa lần chạy có MiniLM và lần chạy chỉ dùng đồ thị. Dùng chỉ số theo từng tập phù hợp với câu hỏi gán nhãn. Không dùng gợi ý trong tệp kết quả làm nhãn tham chiếu.

## Nguồn phương pháp

- [Sun, Luo và Li, COLING 2025](https://aclanthology.org/2025.coling-main.178/) gợi ý cách biểu diễn chủ thể, quyền, nghĩa vụ và hành vi bị cấm.
- [Su và cộng sự, GRAG4PM](https://www.mdpi.com/2076-3417/16/10/5152) gợi ý lọc kết quả tìm kiếm qua quan hệ quy trình và đánh giá khi ẩn thuộc tính. [Phụ lục](https://www.mdpi.com/article/10.3390/app16105152/s1) được kiểm tra chỉ chứa `Relationship.csv`.
- Vemireddy, *Retrieval-Augmented Generation Frameworks for Trustworthy Enterprise AI Systems*, mục 5, gợi ý truy xuất nguồn, kiểm toán và vai trò của người duyệt.

Ba PDF không cung cấp đường dẫn tới mã nguồn triển khai các phần trên. Các mô-đun mới được viết trong dự án. Bộ mã hóa tùy chọn dùng [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) chạy ONNX trên CPU.
