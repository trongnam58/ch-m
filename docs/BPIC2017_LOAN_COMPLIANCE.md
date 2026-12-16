# Kiểm tra hồ sơ vay BPIC2017 theo Directive 2008/48/EC

## Chuyển duyệt và phạm vi đo

### Kiểm tra trình tự tạo, gửi và chấp nhận offer

Khi chọn Điều 5(1), `check` ghi bằng chứng quy trình vào `offer_workflow`, đồng thời gộp số đếm trong `observable_offer_workflow` của manifest. Các phép rà lấy ý tưởng từ R04, R05 và R07 ở commit `1310a41` của repo tham khảo. Đơn vị là một lần kích hoạt trong chuỗi sự kiện `O_*/complete` nối được bằng mã gốc của cùng offer. Sự kiện tạo có thể nối bằng `EventID` khớp `OfferID`. [Các quy tắc gốc](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/data/processed/benchmark_rules_30.json)

| Phép rà | Mốc kích hoạt | Bằng chứng tìm trên cùng offer |
|---|---|---|
| `R04_offer` | `O_Created` | Sự kiện ngay trước trong chuỗi offer phải là `O_Create Offer`. Chuỗi chỉ gồm các hoạt động offer đã gắn mã, nên đây là biến thể của Chain Precedence trên trace ứng dụng. |
| `R05_mail`, `R05_either` | `O_Created` | Ít nhất một lần gửi muộn hơn. Bản `mail` chỉ xét tên hoạt động `O_Sent (mail and online)`. Bản `either` xét thêm `O_Sent (online only)`. |
| `R07_mail`, `R07_either` | `O_Accepted` | Ít nhất một lần gửi sớm hơn, theo cùng hai cách chọn kênh. |

Báo riêng sự kiện chưa gắn được với offer, thứ tự chưa phân định và offer thiếu mốc kích hoạt. Với KG xuất từ phiên bản cũ, dựng lại bằng `context` để lưu đủ định danh sự kiện offer. Kết quả chỉ mô tả trình tự trên log. Việc xác nhận tài liệu đã giao, nội dung và thời điểm khách bị ràng buộc vẫn dùng chính sách đo pháp lý bên dưới.

Lệnh `check` xác định khoản đủ điều kiện đo từ danh mục tham chiếu và cấu hình chứng cứ trước khi xét hồ sơ. Một phép kiểm thứ tự yêu cầu hai kênh đã duyệt ngữ nghĩa và xác nhận độ phủ của kênh kích hoạt. Bộ kiểm còn xét bằng chứng, phạm vi và độ phủ cần thiết cho từng kết luận trong hồ sơ. Với Điều 14(1), kết quả luôn dành cho người duyệt quyền rút. Nếu đã có chứng từ xác nhận hai mốc bắt đầu thì có thể hiển thị cửa sổ danh nghĩa để tra cứu.

Manifest của `check` lưu `measurement_policy`, số lượng theo luồng ở `routing_by_clause` và thông báo gộp theo khoản ở `reviewer_notifications`. Mỗi dòng cần duyệt trong CSV có `review_notice` cùng căn cứ và tác vụ cụ thể. Các con số trong `observable_credit_screening` mô tả bằng chứng điểm ghi trên offer. Trong cấu hình BPIC2017 gốc, cả sáu khoản đều chuyển duyệt ở mức kết luận pháp lý.

Lệnh `score` chỉ tính điểm thứ tự cho thành phần đủ điều kiện có nhãn độc lập `ORDER_ALERT` hoặc `ORDER_SATISFIED`. Báo riêng số dòng được chuyển duyệt, ngoài phạm vi, chưa gán nhãn, số có quyết định, độ phủ và mẫu số thực tế. `accuracy_on_decisions` đo độ đúng trên các ca đã kết luận và có tham chiếu phân định. `correct_fraction_on_decidable_reference` và recall giữ cả ca hệ thống chuyển duyệt khi tham chiếu đã phân định trong phạm vi đo. Mẫu số bằng 0 trả về `null`. Đầu ra cũ thiếu chính sách được ghi ở `units_without_recorded_policy`; chạy lại `check` để có phạm vi đo truy nguyên được. [Giới hạn dữ liệu theo khoản](BPIC2017_DATA_LIMITS.md)

[Pilot Điều 8(1)](BPIC2017_ART8_PILOT.md) ghi kết quả kiểm ngữ nghĩa sự kiện với chủ dữ liệu, khả năng ghép bằng chứng của 30 hồ sơ và thiết kế đánh giá tách pilot khỏi holdout.

Đơn vị kiểm là một bộ `case_id, offer_id, clause`. Hệ thống lập danh mục 32 điều và 3 phụ lục của PDF ban hành năm 2008. Trong 89 đơn vị văn bản ở cấp điều/khoản, một khoản có thể chứa nhiều nghĩa vụ, định nghĩa hoặc ngoại lệ. Chỉ số `units_with_executable_component` đếm các khoản có ít nhất một phép kiểm. Độ bao phủ từng nghĩa vụ nguyên tử cần một danh mục tách nghĩa vụ được thẩm định độc lập.

| Khoản | Thành phần được kiểm | Căn cứ nghiệp vụ cần có |
|---|---|---|
| 5(1), 6(1) | Thứ tự cung cấp thông tin trước lúc người tiêu dùng bị ràng buộc | Đúng mẫu thông tin, mốc ràng buộc đầu tiên, chế độ sản phẩm và ngoại lệ giao kết từ xa. Cần rà riêng nội dung, phương tiện giao và tính kịp thời. |
| 8(1) | Thứ tự đánh giá tín dụng và giao kết | Ngữ nghĩa sự kiện, cùng offer và độ phủ kênh. Mức đầy đủ của thông tin cần thẩm định riêng. |
| 8(2) | Thứ tự đánh giá và lần tăng đáng kể tổng tín dụng | Thỏa thuận sửa đổi, tính đáng kể, căn cứ ghép đánh giá với đúng lần tăng. |
| 11(1) | Thứ tự thông báo và thời điểm lãi suất mới có hiệu lực | Đúng lần thay đổi, phạm vi và ngoại lệ thông báo định kỳ. |
| 14(1) | Cửa sổ danh nghĩa để rà quyền rút | Ngày giao kết, ngày nhận điều khoản và kênh gửi thông báo. |

Danh mục tham chiếu nằm trong `configs/loan_rule_catalog.json`. Lệnh `prepare --catalog` đóng gói danh mục vào KG. Lệnh `inventory --kg ... --out ...` xuất văn bản, vị trí các điểm liệt kê, chứng từ cần tra và vai trò còn thiếu ánh xạ. Phụ lục được lưu riêng trong KG phục vụ tra cứu nội dung. Mỗi lần chạy `experiment` cũng lưu danh mục này. Dùng `rules --clauses` hoặc `experiment --clauses` để chọn một tập con rõ ràng. [Danh mục dựng từ PDF của dự án](../data/processed/loan_inventory_2008_48.json)

## Nguồn và phần tích hợp

| Nguồn | Phần dùng trong project |
|---|---|
| [Leonardi và cộng sự, OSF](https://osf.io/zbnd2/?view_only=ff4cd41b8cd348e9822ade6ade5049e) | Đã lấy hai chương trình Python. `trace_conformance.py` chứa XES tổng hợp và kiểm Rule 1 trên trace. Hệ thống vận dụng cách kiểm từng hồ sơ có nhân chứng sự kiện. Bộ suy luận khoản vay đọc sự kiện từ KG của offer. |
| [GraphCompliance, commit a061f94](https://github.com/CHUNG-JiSeong/GraphCompliance/tree/a061f94de1c86902a495f5693e54b08fe9c0fb0d) | Dùng trực tiếp hàm kiểm trích dẫn `checked_span` từ module MIT trong `src/loan_vendor`. Policy graph và context graph có định danh, liên kết kiểu và truy xuất khoản dẫn chiếu theo yêu cầu của BPIC2017. Bản alpha của tác giả chưa phát hành bộ checkpoint thực nghiệm; pipeline này dùng truy xuất theo cạnh. |
| [Rivas và cộng sự, commit fc7828c](https://github.com/arivasm/Neuro-Symbolic_Treatment-Response/tree/fc7828c4027c2d1557015347f8838387aa5a435a) | Đã lấy `deductive_system.py` và README. Áp dụng nguyên tắc phân biệt sự kiện quan sát được với quan hệ suy ra. Bộ kiểm khoản vay suy ra trạng thái thứ tự và cửa sổ thời gian từ các quan hệ trên KG. Mã suy diễn tương tác thuốc được lưu để đối chiếu phương pháp. |

Trên máy hiện tại mã tác giả nằm trong `downloads/loan_sources`. Lệnh `python scripts/fetch_loan_sources.py` tải lại hoặc xác minh SHA-256 của tám tệp nguồn cốt lõi. Mã upstream không tự chạy khi import pipeline.

## Đầu vào

Chạy lệnh từ thư mục gốc, trong môi trường đã cài `requirements-loan.txt`. Trên máy hiện tại có thể đặt `$py = "$env:USERPROFILE\.venvs\nsai-compliance\Scripts\python.exe"` trong PowerShell. Mặc định lệnh tìm PDF, schema và parquet trong `$env:USERPROFILE/nsai_archive_bpic2017`. Có thể truyền `prepare --pdf ... --schema ...`, hoặc dùng `--chunks ...` với các khoản đã tách. Lệnh `check` và `context` nhận `--events` là parquet, XES hoặc XES nén gzip có các cột BPIC2017 gốc.

Trong `configs/loan_evidence.json`, các ánh xạ mặc định là **ứng viên chưa duyệt**. Trước khi báo kết quả nghiệp vụ, lưu một bản mapping riêng. Với mỗi vai trò, ghi activity, lifecycle, bằng chứng cho ngữ nghĩa trong `source` và `approved`. Chỉ đặt `complete_history` khi có căn cứ kênh dữ liệu bao phủ vai trò đó trong toàn bộ quãng cần kiểm. Một sự kiện xác nhận offer không tự chứng minh hợp đồng đã giao kết.

Có thể nạp CSV phạm vi qua `check --scope ...` với các cột `case_id,offer_id,clause,applicable,basis`. Cột `clause` nhận ID khoản trong danh mục thực thi hoặc `*`. Giá trị `applicable` là `yes` hoặc `no`. Ghi căn cứ áp dụng hoặc loại trừ trong `basis`, bỏ dòng chưa duyệt. Với 5(1), 6(1), 8(2) và 11(1), cần căn cứ phạm vi riêng cho từng khoản. Với hai khoản còn lại, nếu thiếu dòng riêng có thể dùng dòng `*` hoặc định dạng cũ thiếu cột `clause`. Với nhiều lần điều chỉnh tín dụng hoặc lãi suất trên một offer, cần rà lại việc ghép sự kiện theo lần thay đổi.

## Chạy trong PowerShell

Mặc định, `experiment` và `rules` đều dùng chế độ `expert`. Quy tắc lấy từ danh mục đã cấu hình, KG được dựng bằng mã tất định và bộ kiểm chạy cục bộ, với 0 lần gọi LLM. Chọn đường dẫn thư mục đầu ra mới cho mỗi lần chạy. Có thể truyền `--kg`, `--events`, `--mapping`, `--scope`, `--event-links`, `--supplement`, `--observed-until` và `--labels`. Với nhãn độc lập, báo cáo điểm có mẫu số và ma trận theo từng khoản trong `by_clause`. Muốn đối chứng có LLM, chọn rõ `--modes expert graph` hoặc `--modes expert text graph`. Chỉ mục cuối cùng lưu SHA-256 từng đầu ra, còn manifest từng phương pháp ghi dấu các đầu vào.

```powershell
python scripts/run_pipeline.py experiment --out results/loan/run01
```

Nếu có chứng từ nối sự kiện cấp application với một offer cụ thể, truyền `--event-links links.csv` khi dựng `context`, hoặc khi dùng `check --events` để dựng KG trong bộ nhớ. CSV có các cột `case_id,event_id,offer_id,basis`. Offer phải xuất hiện trong chính application đó; liên kết mâu thuẫn với ID gốc khiến lệnh báo lỗi. Cột `link_basis` giữ căn cứ liên kết trong đầu ra. Khi so sánh các chế độ, dùng chung tệp liên kết và phạm vi.

```powershell
$py = "$env:USERPROFILE\.venvs\nsai-compliance\Scripts\python.exe"
$kg = 'data/processed/loan_policy_2008_48.json'
$run = 'results/loan'
$mapping = 'configs/loan_evidence.json'
& $py scripts/run_pipeline.py loan prepare --out $kg
& $py scripts/run_pipeline.py loan context --mapping $mapping --out "$run/context.jsonl"
& $py scripts/run_pipeline.py loan rules --kg $kg --mapping $mapping --out "$run/expert.json"
& $py scripts/run_pipeline.py loan check --context-graph "$run/context.jsonl" --kg $kg --mapping $mapping --rules "$run/expert.json" --out "$run/expert.jsonl"
```

Hai lệnh `rules --mode text/graph` dùng LLM thật. Mặc định cần `GROQ_API_KEY` trong môi trường hoặc `.env`. Có thể đổi `--model`, `--base-url`, `--key-var` và `--cache`. Dữ liệu gửi cho nhà cung cấp gồm văn bản, vai trò và danh mục hoạt động. Case và offer chỉ dùng ở bước kiểm cục bộ. Chế độ graph bổ sung các khoản dẫn chiếu và các khoản con của điều được dẫn. Mỗi quy tắc lưu trích dẫn nguyên văn, vị trí trích và ID của ngữ cảnh được truy xuất. Với Điều 8(1), nếu không có cạnh dẫn chiếu trực tiếp, hai chế độ có thể có cùng đầu vào.

## Đọc kết quả

`experiment` dựng KG bằng chứng một lần rồi đưa cùng tệp vào bộ suy luận cho từng phương pháp. Lệnh `check --context-graph` kiểm dấu SHA-256 của KG và cấu hình ánh xạ, sau đó đọc từng application. Có thể chạy lại từ KG ngay cả khi đã chuyển tệp XES/parquet gốc sang vị trí khác. Với ngữ cảnh xuất từ phiên bản cũ chỉ chứa sự kiện khớp ánh xạ, dựng lại bằng `context` để có đủ nút sự kiện và manifest định dạng mới.

Trong gói quy tắc, `GROUNDED_IN` nối quy tắc tới khoản nguồn, còn `PREREQUISITE` và `TRIGGER` chỉ ra hai vai trò của phép kiểm thứ tự. Bộ suy luận đi theo `HAS_OFFER`, `HAS_EVENT` và `SUPPORTS` hoặc `CANDIDATE_FOR` để tìm bằng chứng. Với mỗi offer có sự kiện kích hoạt, điều kiện thứ tự đạt khi có sự kiện tiên quyết sớm hơn lần kích hoạt đầu tiên. Hai mốc đầu trùng nhau dẫn tới yêu cầu rà soát. Trường `graph_path` lưu các cạnh dẫn đến từng bằng chứng. Cạnh vai trò tính theo một ánh xạ thay thế của LLM mang `role_edge_source=proposed_mapping`. Kết quả và manifest mang định danh bộ kiểm `loan-kg-symbolic-v1`.

- `context.jsonl` chứa một đồ thị bằng chứng mỗi application. Mọi sự kiện được lưu thành nút. Sự kiện có ID offer hoặc liên kết đã duyệt thuộc offer tương ứng. Sự kiện chưa xác định offer thuộc nút application. Cạnh `CANDIDATE_FOR` phân biệt với `SUPPORTS` đã duyệt.
- `check` ghi một dòng mỗi offer–khoản; hồ sơ chưa có offer ID cũng xuất dòng để rà. `rule_state` là kết quả của ràng buộc theo **ánh xạ đang xét**. `ORDER_ALERT` và `ORDER_SATISFIED` áp dụng riêng cho thứ tự đã kiểm, theo phạm vi và độ phủ đã duyệt. `REVIEW` đi kèm lý do, ví dụ hai sự kiện trùng thời điểm hoặc bằng chứng chưa gắn đúng offer. `OUT_OF_SCOPE` cần bản ghi loại trừ. Các lần chạy lưu manifest SHA-256 ngay cạnh JSONL.
- Điều 14 là quyền lựa chọn của khách. Thiếu thông báo rút không bị tính là vi phạm. Khi cả hai ánh xạ mốc đầu đã duyệt và ngày rõ ràng, hệ thống ghi ngày cuối danh nghĩa tính từ mốc muộn hơn theo giờ Amsterdam. Có thể truyền `--observed-until` với timestamp có múi giờ của lần trích xuất để nhận cờ cửa sổ bị cắt. Phần này hỗ trợ rà soát; cần kiểm chứng thêm kênh gửi thông báo, ngoại lệ, ngày nghỉ và luật áp dụng trước một kết luận pháp lý.
- `compare` báo mức đồng thuận và danh sách bất đồng trên cùng log, cùng mapping, cùng phạm vi. Chế độ `expert` dùng quy tắc tham chiếu viết tay cho các thành phần trong danh mục. Đánh giá độ chính xác cần nhãn hồ sơ độc lập.
- Khi có nhãn độc lập, chuẩn bị CSV `case_id,offer_id,clause,verdict`. Dùng đúng ID khoản đã chọn trong lần chạy và một trong bốn trạng thái nghiệp vụ trên. Chạy `& $py scripts/run_pipeline.py loan score --labels reviewed.csv --candidate "$run/expert.jsonl" --out "$run/score.json"`. Báo cáo giữ ma trận đầy đủ, số chưa gán nhãn, coverage và precision/recall cảnh báo theo mẫu số ghi trong tên chỉ số.

Kiểm tra cục bộ bằng `python -m pytest -q tests/test_loan_compliance.py`. Test dùng trace tổng hợp và phản hồi LLM giả lập, bao gồm trường hợp hai offer, thiếu khóa, trùng timestamp, thiếu độ phủ, quyền rút và trích dẫn sai.

## Rà soát từng hồ sơ

Để lập nhãn tham chiếu độc lập, lệnh `annotation` lấy mẫu theo application từ log và KG. Tất cả offer, sự kiện, thuộc tính gốc (kể cả hoạt động chưa ánh xạ), căn cứ nối sự kiện và chứng từ bổ sung của application được chọn xuất trong `evidence.jsonl`. Trường `verdict` và `basis` trong `labels.csv` ban đầu để trống. Người gán nhãn đọc văn bản, phạm vi và thành phần cần đánh giá trong `protocol.json`. Kết quả dự đoán, trạng thái suy luận và vai trò do mô hình gán đều nằm ngoài gói này. Vì đơn vị lấy mẫu là application nên mỗi application nhiều offer có thể sinh nhiều dòng nhãn. Cùng seed và cùng tập ID cho cùng mẫu application, kể cả khi thứ tự dòng log thay đổi.

```powershell
& $py scripts/run_pipeline.py annotation --kg $kg --size 30 --seed loan-study-1 --out "$run/annotation01"
```

`score` dùng được phiếu mới gán nhãn một phần, báo số dòng dự đoán chưa có nhãn, và đối chiếu dấu vết KG, log, liên kết sự kiện, chứng từ khi có `protocol.json` cùng thư mục với phiếu. Phiếu rà soát `*.review.csv` trong kết quả từng phương pháp có hiển thị dự đoán, phù hợp để giải thích kết quả sau khi đã khóa nhãn độc lập.

Với quy tắc thứ tự đã quan sát được sự kiện kích hoạt, `order_witness` trỏ tới sự kiện kích hoạt đầu tiên và lần xuất hiện sớm nhất của điều kiện tiên quyết trên offer, gồm cả các sự kiện đồng thời. `prerequisite_after_trigger` biểu thị có bản ghi điều kiện tiên quyết tới muộn. `prerequisite_not_observed` biểu thị chưa thấy bản ghi. Đây là hai tình huống thu thập chứng từ khác nhau, dù engine có thể cùng trả trạng thái hình thức `Violated`.

Khi hoạt động do mô hình đề xuất khác cấu hình, `mapping_comparison` giữ hai cách diễn giải cùng một quy tắc trên cùng offer. Mỗi cách có các sự kiện, thời điểm và bằng chứng chưa gắn offer. Hoạt động thay thế dùng lifecycle của vai trò trong cấu hình và mang trạng thái chưa duyệt. `order_flipped=true` nghĩa là hai cách ánh xạ cho kết quả thứ tự trái nhau. Giá trị `null` nghĩa là chưa có đủ hai kết quả thứ tự để so sánh. Manifest đếm các trường hợp này theo đơn vị offer–khoản.

Trường `review_tasks` ghi việc cần xác minh, chẳng hạn nối một sự kiện cụ thể với offer, kiểm tra căn cứ cho ánh xạ, hay thu thập chứng từ đến cuối cửa sổ quan sát. Lệnh sau xuất các dòng `REVIEW` và `ORDER_ALERT` của Điều 8, kèm trích dẫn và bằng chứng. Bỏ `--clause` để xuất mọi khoản đã chạy. CSV này hiển thị dự đoán của hệ thống và phục vụ người rà soát nghiệp vụ.

```powershell
& $py scripts/run_pipeline.py loan review --candidate "$run/expert.jsonl" --clause 'Art8(1)' --out "$run/review_art8.csv"
```

### Đọc danh mục nghĩa vụ

Tệp `data/review/loan_rule_reference.json` giữ nguyên 21 mục từ `gold_adjudicated.json` của kho BPIC2017 cũ, kèm SHA-256 bản gốc. Danh mục nối các mục này theo khoản khi dùng đúng nguồn PDF của bản dựng. Bộ cũ có 3 mục positive và 18 mục trap. P01 dùng hai kênh gửi offer, P02 dùng thứ tự xác thực và chấp nhận offer, còn P03 giữ điều kiện `Limit raise`. Đây là các giả thuyết đại diện đã phân xử ở cấp ràng buộc. Các mục được hiển thị để đối chiếu nghiên cứu và không cấp trạng thái `approved` cho kênh chứng cứ. Các lần sinh luật và phiếu gán nhãn hồ sơ dùng đầu vào riêng.

Mỗi đơn vị nguồn có văn bản đầy đủ. `printed_points` giữ khoảng ký tự từ nhãn điểm đến nhãn kế tiếp hoặc cuối đơn vị để người đọc mở đúng vị trí. Điểm cuối có thể đi kèm đoạn kết chung của khoản. `components` lưu các thành phần đã tách với trích dẫn và khoảng ký tự chính xác. Chẳng hạn, Điều 8(1) có một thành phần thứ tự và một thành phần yêu cầu thông tin đầy đủ. Các mục mặc định có nguồn `project_draft`. Việc thiếu một mục trong bản nháp chưa đủ để kết luận điều khoản không có nghĩa vụ khác.

Tệp thẩm định tùy chọn cho `inventory --component-reviews FILE` và `experiment --component-reviews FILE` có trường `source_sha256` lấy từ KG và danh sách `reviews`. Mỗi bản ghi cần `clause`, `reviewer`, `basis`, cờ boolean `exhaustive` và mảng `components`. Mỗi thành phần có `id`, `kind`, `description`, `quote`, `span` (đầu bao gồm, cuối loại trừ, tính trên văn bản của khoản). Loại cho phép gồm `executable`, `document_review`, `scope_review`, `institutional` và `reference`. Hệ thống kiểm phiên bản nguồn và trích dẫn trước khi nhập. Duyệt một phần giữ các mục nháp chưa xét. Duyệt toàn khoản thay các mục nháp bằng danh sách người duyệt đã xác nhận. Nhãn thành phần phục vụ thẩm định phạm vi, tách biệt với nhãn kết quả của từng offer.

Phụ lục I, II, III có nút riêng trong KG. Khi một khoản dẫn chiếu đích danh phụ lục và có cạnh `REFERS_TO`, chế độ `graph` đưa văn bản đích vào ngữ cảnh. Ví dụ khoản 5(1) truy xuất Phụ lục II. `retrieved_clause_ids` ghi cả ID phụ lục. Cần đối chiếu phiên bản áp dụng, luật triển khai tại quốc gia và ngoại lệ ở cấp hồ sơ trước khi diễn giải cảnh báo cho dữ liệu lịch sử.

## Bổ sung chứng từ cho sự kiện ngoài BPIC2017

Nếu có chứng từ giao điều khoản hoặc gửi thông báo rút, có thể bổ sung sự kiện cho một cặp case–offer đã xuất hiện trong log. CSV có các cột `case_id,offer_id,event_id,activity,lifecycle,time,basis`. Thời điểm phải có múi giờ. Ghi mã chứng từ có thể tra cứu trong `basis`. Dùng ID sự kiện duy nhất trong case và tên hoạt động riêng cho từng kênh bổ sung. Tệp BPIC2017 gốc được đọc riêng.

Ví dụ dưới đây dùng hai tên hoạt động do người nghiên cứu đặt. Trong bản mapping dùng cho lần chạy này, gán chúng cho `terms_received` và `withdrawal_dispatched` nếu ý nghĩa chứng từ đã được xác minh. Vai trò `agreement_concluded` cũng cần bằng chứng đã duyệt để tính mốc đầu. Khi so sánh các phương pháp trên log bổ sung, dùng cùng KG, tệp chứng từ và cấu hình cho cả ba chế độ.

```powershell
$kgDoc = "$run/policy_with_documents.json"
$mapDoc = "$run/reviewed_document_mapping.json"
& $py scripts/run_pipeline.py loan prepare --extra-activity 'Terms delivery receipt' --extra-activity 'Withdrawal dispatch receipt' --out $kgDoc
& $py scripts/run_pipeline.py loan rules --mode expert --kg $kgDoc --mapping $mapDoc --out "$run/expert_with_documents.json"
& $py scripts/run_pipeline.py loan check --kg $kgDoc --mapping $mapDoc --rules "$run/expert_with_documents.json" --supplement reviewed_events.csv --out "$run/with_documents.jsonl"
```

Mỗi sự kiện bổ sung giữ căn cứ trong `document_basis`. `context` cũng nhận `--supplement` để xuất các chứng từ này lên đồ thị. Khi biết cả hai mốc đầu và kênh gửi đã duyệt, `dispatch_timing` ghi từng thông báo nằm trước, trong hay sau cửa sổ danh nghĩa. Danh sách rỗng biểu thị chưa quan sát thấy thông báo trong kênh đã ánh xạ. Giá trị `null` biểu thị chưa xác định được thời điểm tương đối. Nếu truyền `--observed-until`, dùng mốc trích xuất bao trùm toàn bộ nguồn của lần chạy.
