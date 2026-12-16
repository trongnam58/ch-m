# Thực nghiệm kiểm tra nghiệp vụ BPIC2017

> **Tài liệu lưu trữ v1.** Dùng [hướng dẫn v2](BPIC2017_WORKFLOW_V2.md) với mã nguồn hiện tại. Các lệnh v1 bên dưới chỉ áp dụng khi giải nén [bản mã nguồn v1](../archive/bpic2017-workflow-v1.zip) sang thư mục riêng. Giữ nguyên thư mục kết quả v1.

Câu hỏi chính là bộ kiểm ký hiệu trên KG tái hiện được bao nhiêu nhãn của các quy tắc đã biết. Hai câu hỏi bổ sung là bao nhiêu hồ sơ có đủ dữ liệu để kích hoạt phép kiểm và bao nhiêu kết quả thay đổi khi tính cả kênh gửi online. Phiên bản `bpic2017-workflow-v1` chạy cục bộ, không gọi LLM.

## Chọn đúng phép đo

| Mục tiêu | Đơn vị | Dữ liệu tham chiếu | Lệnh |
|---|---|---|---|
| Đối chiếu với benchmark công khai | Một hồ sơ và một quy tắc được giao | Nhãn nghiệp vụ công khai | `benchmark run` |
| Đếm hồ sơ có thể rà trong log gốc | Một hồ sơ được xét với 22 quy tắc | Không có gold toàn log, chỉ đo độ phủ và cảnh báo | `benchmark screen` |
| Đánh giá thành phần pháp lý | Hồ sơ, offer nếu có và khoản | CSV do người duyệt độc lập lập từ bằng chứng | `experiment`, `annotation`, `score` |

**Giới hạn suy luận.** Các quy tắc R01–R22 có liên kết tham chiếu tới 11 khoản theo cách gán của tác giả bộ dữ liệu. Chúng mô tả dấu vết nghiệp vụ. Chúng không làm tăng số khoản pháp lý đã được xác thực của dự án. Ví dụ, R15 so thời điểm gửi đề nghị và hủy hồ sơ. Điều đó không xác nhận việc người vay có thực hiện quyền rút hay không. Khi thiếu bằng chứng sau hợp đồng, phần rà pháp lý vẫn chuyển người duyệt.

## Chạy trên máy đã chuẩn bị

Dùng môi trường Python 3.11.9 của dự án. Thư mục `results/loan/workflow_v1` đã có đầu vào và kết quả kiểm tra kỹ thuật trên dev. Ba lệnh dưới đây lần lượt kiểm tra tính toàn vẹn, chạy phần đánh giá công khai còn lại và xác minh đầu ra.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$bundle = "results/loan/workflow_v1"
& $py scripts/run_pipeline.py benchmark verify --out $bundle
& $py scripts/run_pipeline.py benchmark run --split heldout_test --out $bundle
& $py scripts/run_pipeline.py benchmark verify --out $bundle
```

Xem `heldout_test/metrics.json` trong thư mục trên. `all.mail_and_online` là kết quả chính. `by_origin.real` tách hồ sơ thật. `by_stratum` tách quy tắc thường, xét phạm vi thủ công và bẫy bằng chứng. `by_rule_id` cho phép tra riêng từng phép kiểm. Mỗi dòng trong `predictions.jsonl` cho biết nhãn, lý do, số lần kích hoạt, số lần vi phạm và các vị trí sự kiện đại diện. `witness_rows` bắt đầu từ 0 theo thứ tự ban đầu trong hồ sơ, có thể rỗng khi sự kiện cần tìm vắng mặt.

Để đo trên log gốc, chạy riêng hai lệnh sau. Mặc định đọc `~/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet`. Có thể dùng `--events` để trỏ tới bản sao cùng mã băm.

```powershell
& $py scripts/run_pipeline.py benchmark screen --out results/loan/workflow_screen_v1
& $py scripts/run_pipeline.py benchmark verify --out results/loan/workflow_screen_v1
```

Trong `coverage.json`, đọc `active_applications` để biết số hồ sơ phân biệt có ít nhất một phép kiểm kích hoạt. Đọc thêm `active_excluding_existence` để loại ảnh hưởng của R20 và R21 vốn có thể kích hoạt trên mọi hồ sơ có lược đồ phù hợp. `applications_with_alert` đếm hồ sơ có ít nhất một cảnh báo. `applications_with_label_change` đếm hồ sơ có nhãn thay đổi khi thêm kênh online. Mỗi hồ sơ chỉ được đếm một lần trong từng chỉ số. Các dòng trong `workflow.jsonl` là cặp hồ sơ và quy tắc. Không cộng số dòng để báo cáo số hồ sơ. Dùng `--exploratory` cho Parquet khác, kết quả sẽ mang cờ khảo sát riêng.

## Dựng lại từ đầu trên máy khác

```powershell
python -m pip install -r requirements-loan.txt
python scripts/fetch_loan_benchmark.py
python scripts/run_pipeline.py benchmark prepare --out results/loan/workflow_replica
python scripts/run_pipeline.py benchmark run --split dev --out results/loan/workflow_replica
python scripts/run_pipeline.py benchmark verify --out results/loan/workflow_replica
```

Chỉ bước tải ba tệp JSON cần Internet. Lệnh `prepare` tạo một thư mục mới và kiểm mã băm đầu vào. Lệnh `run` mặc định dùng dev, yêu cầu chỉ định rõ `--split heldout_test` để chấm tập còn lại. Hệ thống từ chối ghi đè kết quả đã có. Khi cần tái lập, chọn một thư mục mới và ghi nhận lần chạy. Không chọn kết quả tốt nhất giữa nhiều lần chạy.

## Căn cứ và tính công bằng

Các nguồn được cố định tại commit `1310a415d62762b0df2e1bc46ebd0692ad97dd23` của kienquang/neuron_symbolic_MDE. Xem [30 quy tắc](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/data/processed/benchmark_rules_30.json), [300 mẫu](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/data/processed/benchmark_items.json) và [bảng đối chiếu của tác giả](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/results/real_vs_injected_audit.json). Bộ kiểm ở đây được viết riêng theo ngữ nghĩa các [mẫu ràng buộc](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/src/symbolic/declare4py_verifier.py) và [điều kiện về bằng chứng](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/src/evaluation/trace_safety_classifier.py).

| Tập | Hồ sơ thật theo nguồn | Hồ sơ chỉnh sửa hoặc tổng hợp | Tổng | Quy tắc |
|---|---:|---:|---:|---:|
| dev | 125 | 25 | 150 | 15 |
| heldout_test | 99 | 51 | 150 | 15 |

Mỗi tập có 50 mẫu cho từng nhãn. Giữ nguyên phân hoạch, kiểm hồ sơ và mã quy tắc không trùng giữa hai tập. Phân loại nguồn dùng `trace_origin` ở bước chuẩn bị. Đầu vào dự đoán chỉ gồm mã băm `uid`, biểu thức ứng viên và trường sự kiện cần thiết. Mã gốc có tiền tố gợi nhãn, tên tập, cờ bẫy, nguồn dấu vết, mô tả, đáp án và mã quy tắc đều được bỏ khỏi dữ liệu dự đoán. Bản đối chiếu trong `*.workflow_gold.jsonl` chỉ được ghép sau khi ghi dự đoán. Cơ chế này tách luồng dữ liệu trong mã. Người có quyền đọc thư mục vẫn có thể xem đáp án.

### Kiểm tra kỹ thuật trên dev

| Cấu hình | Khớp nhãn công khai | Có kích hoạt | Thỏa rỗng | Từ chối |
|---|---:|---:|---:|---:|
| Kênh gốc | 150/150 | 91 | 9 | 50 |
| Thêm online | 133/150 | 94 | 13 | 43 |
| Kênh gốc, bỏ lọc phạm vi | 124/150 | 111 | 15 | 24 |

Trong 50 lần từ chối ở kênh gốc, 26 đến từ danh mục được lập thủ công, 12 do thiếu trường và 12 do thiếu hoạt động có điều kiện. Khi thêm kênh online, 17 nhãn đổi ở R07 (5), R09 (5) và R29 (7). Mức khớp với nhãn gốc không quyết định cách ánh xạ nào đúng trong thực tế.

Kiểm tra chéo riêng trên 125 hồ sơ thật của dev từ Parquet gốc, với 4.800 sự kiện, tạo 2.750 cặp hồ sơ và quy tắc. Trong số này có 75 cặp được giao quy tắc thường ở benchmark. Cả 75 đều khớp giữa hai đường đọc dữ liệu về nhãn, trạng thái kích hoạt, lý do, số lần kích hoạt và số lần vi phạm ở từng cấu hình kênh. 50 hồ sơ còn lại được giao tình huống bẫy nên không có quy tắc tương ứng trong đường rà 22 quy tắc. Kết quả này đo tính nhất quán của bộ đọc dữ liệu.

**Cùng dữ liệu, khác đầu vào mô hình.** Đây là phép chạy lại với biểu thức cho trước và danh mục do con người thiết lập sau khi đã đọc bộ quy tắc công khai. Một phần mẫu công khai đã được khảo sát trước khi khóa. Điểm số chỉ đo khả năng thực thi và kiểm điều kiện bằng chứng theo cấu hình đó. Hệ thống đối chiếu có cả bước suy ra quy tắc từ văn bản. Chênh lệch điểm không chứng minh ưu thế toàn quy trình hoặc khả năng suy ra luật mới.

* `reported_only_not_paired` đối chiếu số liệu công bố của từng mô hình trên đúng 150, 99 và 51 mẫu. Bộ chấm kiểm tra số mẫu và số lượng từng nhãn. Các bảng công bố không cung cấp dự đoán từng dòng, nên không suy ra số ca hai hệ thống bất đồng từ đó.
* Khi có kết quả từng mẫu, thêm `--external peer.jsonl` vào lệnh `benchmark run` ngay từ đầu. Đưa cho hệ thống độc lập tệp `*.blind.jsonl` của cùng tập, nhận lại từng dòng dạng `{"uid":"…","label":"ENTAILED"}`. Cũng có thể ghép bản xuất từ hệ thống nguồn bằng `benchmark_id` thay cho `uid`. Mỗi mẫu phải có đúng một nhãn. `primary_vs_external` báo chuyển nhãn và số ca đúng riêng của mỗi bên.
* Không dùng nhãn tự sinh từ phép kiểm để lấp phần gold pháp lý còn thiếu. Luồng `score` nhận CSV có `case_id,offer_id,clause,verdict` và căn cứ `basis` khi dùng gói gán nhãn. Các trạng thái `ORDER_SATISFIED`, `ORDER_ALERT`, `REVIEW`, `OUT_OF_SCOPE` chỉ áp dụng cho thành phần được thẩm định. Xem [quy trình bằng chứng](BPIC2017_EVIDENCE_WORKFLOW.md).

## Quy tắc và các phép đối chứng

[Danh mục](../configs/loan_workflow.json) được biên dịch thành `workflow_kg.json`. Nút quy tắc liên kết với nút nguồn trong KG qua `REFERENCES`, hoạt động A và B, bộ lọc trên A và giới hạn thời gian khi có. Đồ thị hồ sơ lập chỉ mục sự kiện theo hoạt động và thứ tự. Giữ tất cả sự kiện, sắp theo thời gian có múi giờ, giữ thứ tự nguồn khi trùng mốc. Cửa sổ thời gian tính theo ngày 86.400 giây, bao gồm biên. Mẫu công khai không có OfferID, EventID và lifecycle. Hai hoạt động khớp trên cùng application có thể thuộc hai offer khác nhau. Dùng luồng `experiment` để rà liên kết offer trên log đầy đủ.

| Mã | Điều kiện để thỏa trên dấu vết |
|---|---|
| R01, R07, R12 | Trước mỗi B có A, lần lượt là tạo hồ sơ trước concept, gửi trước chấp nhận offer và gọi sau đề nghị trước validating |
| R02, R06, R10 | Không có pending sau denied, không có refused trước pending, không đồng hiện cancelled và pending ở cấp hồ sơ |
| R03, R04 | Sau mỗi accepted của offer phải có pending liền kề, trước mỗi created của offer phải có create offer liền kề |
| R05, R08, R09, R11 | Sau mỗi A có B, lần lượt là created rồi gửi, accepted của hồ sơ rồi tạo offer, tạo offer rồi gửi, hủy hồ sơ rồi hủy offer |
| R13 | Hồ sơ tạo với loại Limit raise phải có accepted của hồ sơ sau đó |
| R14, R17, R19 | Trước mỗi pending có một sự kiện tạo offer thỏa điều kiện tương ứng về số tiền dương, điểm tín dụng dương hoặc Selected bằng true |
| R15, R16 | Trước mỗi lần hủy hồ sơ hoặc hủy offer có gửi trong vòng 14 hoặc 30 ngày tương ứng |
| R18 | Trước mỗi lần gửi có tạo offer với số kỳ dương |
| R20, R21 | Có ít nhất một lần tạo hồ sơ với số tiền yêu cầu dương hoặc tạo offer với chi phí tháng dương, xét riêng từng quy tắc |
| R22 | Sau mỗi lần hủy hồ sơ có hủy offer trong vòng 30 ngày |

Năm đề xuất R23, R24, R25, R26 và R28 nằm ngoài danh mục quan hệ nghiệp vụ được chấp nhận. Bộ kiểm xét nội dung biểu thức, không rẽ nhánh theo mã đề xuất. Việc từ chối ở đây phụ thuộc phạm vi đã thiết lập thủ công. Phép đối chứng `without_curated_scope` thực thi mọi đề xuất ở kênh gốc, giữ nguyên kiểm tra dữ liệu. Đọc `scope_effect` để lượng hóa đóng góp của bước lọc. Chỉ chạy phép đối chứng này trong benchmark.

Ba đầu dò còn lại xét trường phí thiếu trong lược đồ (R27), vắng hoạt động gửi có điều kiện (R29) và số kỳ bị thiếu giá trị (R30). Các kiểm thử bổ sung bằng chứng giả lập để xác nhận có thể đổi từ `BASELESS` sang một trong hai nhãn quyết định. Chúng không được đưa vào 22 quy tắc rà log gốc.

## Đọc điểm và kiểm tra phiên bản

- Cấu hình chính `mail_and_online` chỉ nhận `O_Sent (mail and online)`. Cấu hình `either` tính thêm `O_Sent (online only)` ở cả hai vai trò A và B. Giữ nguyên gold để đo độ nhạy. `sensitivity` ghi cả thay đổi nhãn lẫn thay đổi kích hoạt. Sự khác biệt với gold gốc khi mở rộng kênh cần được thẩm định về nghiệp vụ.
- Chỉ số chính là Macro-F1 ba nhãn trên toàn bộ 150 mẫu đánh giá công khai ở cấu hình gốc. Ma trận nhầm lẫn có hàng là nhãn chuẩn và cột là dự đoán. Tỷ lệ từ chối đúng dùng mẫu có gold `BASELESS`. Tỷ lệ từ chối nhầm dùng hai nhãn còn lại. Giá trị không xác định có dạng `null`.
- `decision_coverage` tính mọi kết quả khác `BASELESS`. `active_coverage` loại tiếp trường hợp thỏa rỗng `VACUOUS` do không có kích hoạt. `active_accuracy` chỉ chấm các phép có kích hoạt. Với quy tắc tồn tại, sự vắng mặt của sự kiện trong lược đồ đủ trường là một kết quả kiểm nghiệp vụ. Điều này không chứng minh sự kiện ngoài log chưa hề xảy ra.
- [Giao thức](../configs/loan_benchmark_protocol.json) và [khóa SHA-256](../configs/loan_benchmark_lock.json) ghi đầu vào, mã thực thi, cấu hình, KG nguồn, môi trường Python, pandas, pyarrow và tệp đã chuẩn bị. Khóa chuẩn hóa kết thúc dòng mã nguồn về LF. Mỗi lần chạy ghi thêm `manifest.json` kèm mã băm đầu ra. Đây là kiểm soát thay đổi cục bộ, không phải đăng ký nghiên cứu độc lập. Nếu thay đổi thiết kế, cần tạo phiên bản nghiên cứu mới và bảo toàn khóa cũ.
