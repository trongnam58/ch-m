# Kiểm tra tuân thủ hồ sơ vay bằng Knowledge Graph và AI nơ-ron–ký hiệu

**[V9.0 · Phục hồi sự kiện mất, báo vi phạm không kèm bằng chứng](BPIC90.md)** suy lại sự kiện bị mất từ dấu vết ghi trùng, bớt nói "đạt" khi thiếu bằng chứng, và cho vai trò được duyệt biết có vi phạm hay không mà không đưa bằng chứng. Chạy `.\Run-Study90.ps1 -Mode Verify` để kiểm tra kết quả dev. Giữ v8.9 làm đối chứng. V9.0 không mở D4.

**[V8.9 · Bằng chứng bị mất và bị giấu, một cơ chế](BPIC89.md)** trả lời về một hồ sơ trong đúng phần người hỏi được xem, kể cả khi nhật ký có lỗi. Quyền được đề xuất từ nhật ký sự kiện và do quản trị viên duyệt; lời giải thích dựng từ đồ thị có kiểm quyền từng bước. Chạy `.\Run-Study89.ps1 -Mode Verify` để kiểm tra kết quả dev. Giữ v8.8 làm đối chứng. V8.9 không mở D4.

**[V8.8 · Kết luận tuân thủ có giả định tường minh](BPIC88.md)** gắn mỗi kết luận với một tập giả định có tên và giữ lại kết luận khi một giả định bị bác. Chạy `.\Run-Study88.ps1 -Mode Verify` để kiểm tra kết quả dev. Lệnh D4 của v8.8 thay cho lệnh D4 của v8.4.1; chỉ chủ dự án chạy, đúng một lần.

**[V8.7 · Xác nhận phạm vi và đối soát tài chính](BPIC87.md)** tách việc người duyệt khỏi việc tìm nguồn, kiểm tra tác động của bằng chứng thiếu trên 125 hồ sơ dev. Chạy `.\Run-Study87.ps1 -Mode Verify` để kiểm tra báo cáo. V8.7 giữ v8.6 làm đối chứng và không mở D4.

**[V8.6 · Chọn bằng chứng, lập lịch kiểm duyệt và kiểm soát quyền](BPIC86.md)** chạy offline trên 125 hồ sơ dev. Dùng `.\Run-Study86.ps1 -Mode Check` để kiểm tra đầu vào hoặc `.\Run-Study86.ps1 -Mode Verify` để kiểm tra báo cáo đã tạo. Giữ [v8.5](BPIC85.md) làm đối chứng. V8.6 không mở D4.

**[V8.4 · Giải thích theo quyền người nhận](V8.4.md)** bổ sung kiểm tra toàn bộ phản hồi và lịch sử truy vấn sau bộ kiểm v8.3. Chạy `.\Run-V84.ps1 -Mode Demo` để xem hai chính sách cho cùng hồ sơ hoặc `.\Run-V84.ps1 -Mode Preflight` để kiểm thử, đối chứng giả lập và đánh giá dev. [Hướng nghiên cứu](research/recipient_xref_v83/DIRECTION.md) và [đánh giá khả năng viết bài](research/recipient_xref_v83/CONFERENCE_REVIEW.md) được tách khỏi thực nghiệm D4 của v8.3.

**[Việc chủ dự án cần làm trước và sau D4](BPIC83.md)** · [Kế hoạch phân tích](research/bpic83/ANALYSIS.md) · [Bản thảo và số liệu dev](research/bpic83/PAPER.md). Chạy `.\Run-Study83.ps1 -Mode Ready` để kiểm tra trước khi mở D4.

**[V8.3 · Điều phối bằng chứng và thực nghiệm BPIC 2017](V8.3.md)** giữ 22 quyết định v5.5, bổ sung kiểm tra mâu thuẫn, đối soát tài chính và gợi ý liên kết cần xác minh. Chạy `.\Run-V83.ps1 -Mode Smoke` cho dữ liệu giả. Xem [giao thức](v83/protocol.json) và [pilot người duyệt](v83/STUDY.md). Dùng duy nhất runner v8.3 cho đợt chính thức sau khi kiểm tra hai dấu bàn giao.

**[V8.2 · Sàng lọc và kiểm chứng bằng chứng](V8.2.md)** giữ bộ quyết định v5.5, thêm đối chứng SQL, kiểm tra nguồn và [pilot BPIC82](v82/STUDY.md). Chạy `.\Run-V82.ps1 -Mode Smoke` để thử dữ liệu tổng hợp. [Giao thức](v82/protocol.json) · [Đối chứng](v82/BENCHMARK.md). Lệnh nghiên cứu chính của v8.2 điều phối việc tái sử dụng v8.0. Không mở cùng tập bằng nhiều phiên bản.

**[V8.1 · Trợ lý LLM cục bộ](V8.1.md)** hỗ trợ đề xuất quy tắc để người duyệt xem xét, hỏi đáp trên KG và diễn đạt kết quả của v8.0. Chạy `.\Run-V81.ps1 -Mode Demo` để xem giải thích với mô hình Sailor2 trên hồ sơ minh họa. Trợ lý v8.1 dùng kết quả kỹ thuật của v8.0.

**[V8.0 · Kiểm tra hồ sơ và đối soát bằng chứng](V8.0.md)** kế thừa bộ quyết định v5.5. Chạy `.\Run-V80.ps1 -Mode Check` để xác minh nguồn mà không mở tập dự trữ. [Giao thức thực nghiệm](v80/protocol.json) · [Bộ suy luận](v80/core.py) · [Phân quyền và giải thích](v80/explain.py). Hướng dẫn v8.0 tách riêng các lệnh chạy dev, dữ liệu mở rộng và 512 hồ sơ dành cho chủ dự án.

**V7.0 · GraphRAG với Cerebras** · [Báo cáo và cách tính điểm](V7.0.md) · [PDF](output/pdf/Ket-qua-BPIC2017-v70.pdf) · [Kết quả 300 mẫu](research/iciit2027/v70/items.csv) · [224 mẫu thật](research/iciit2027/v70/real_224.csv) · [So sánh v6.9 và MDE](research/iciit2027/v70/comparison.csv)

**Nghiên cứu ICIIT 2027** · [V6.9 về chứng minh và độ nhạy khi thiếu sự kiện](V6.9.md) · [So sánh v6.8, v6.9 và số liệu MDE (PDF)](output/pdf/Ket-qua-BPIC2017-v69.pdf) · [Bốn mẫu v6.8 bỏ ngỏ](research/iciit2027/v69/remaining.csv) · [V6.8](V6.8.md) · [V6.7](V6.7.md) · [V6.6](V6.6.md) · [V6.5](V6.5.md) · [V6.4](V6.4.md)

Hệ thống hỗ trợ rà soát hồ sơ **BPIC2017** theo bản ban hành năm 2008 của **Directive 2008/48/EC**. Danh mục nguồn bao gồm 32 điều, 89 đơn vị văn bản ở cấp điều/khoản và ba phụ lục. Sáu khoản có thành phần kiểm được mô hình hóa. Với các khoản còn lại, danh mục lưu nội dung và loại chứng từ cần tra. Việc tính độ chính xác trên hồ sơ thật cần ánh xạ nghiệp vụ có căn cứ và nhãn độc lập. [Danh mục nguồn, chứng từ và độ phủ](data/processed/loan_inventory_2008_48.json)

KG pháp lý giữ các điều khoản và dẫn chiếu. Ba chế độ gồm quy tắc viết tay (`expert`), LLM đọc khoản luật (`text`) và LLM đọc thêm các khoản truy xuất từ KG (`graph`). Mỗi quy tắc có cạnh nối tới khoản nguồn và các vai trò bằng chứng. Bộ kiểm ký hiệu truy vấn các cạnh của đồ thị hồ sơ để tìm sự kiện thuộc đúng offer và đúng vai trò, sau đó xét thứ tự hoặc cửa sổ thời gian. Kết quả lưu đường đi qua đồ thị tới từng sự kiện làm căn cứ. [Phương pháp, phạm vi và mã nguồn của ba công trình tham chiếu](docs/BPIC2017_LOAN_COMPLIANCE.md)

## Tái hiện phiên bản cũ v3.6

**[BPIC2017 v3.6](docs/BPIC2017_WORKFLOW_V36.md)** dùng lệnh `workflow` để chạy bộ kiểm ký hiệu cho sáu nghĩa vụ trên KG và kiểm tra 22 quy tắc quy trình. Với R12, hệ thống phân biệt lịch gọi, hoạt động đã bắt đầu và hoàn tất. Mở `technical/review/index.html` để rà soát hồ sơ, xem `screen/r12_review.jsonl` để biết cần bổ sung bằng chứng gì cho từng hồ sơ. Luồng này không gọi LLM.

Trên môi trường có dữ liệu dev và encoder cục bộ, kiểm tra nguồn và tái lập dev bằng lệnh sau.

```powershell
python scripts/run_loan_v36.py preflight --lock-sha256 24c97758d3c806d26408950d2abe2a558b1a2ad9ade966589a8724d250f184f0
```

[Giao thức v3.6](configs/loan_v36_protocol.json) tách riêng kết quả quan sát, kết luận khi log có thể thiếu và yêu cầu cho người duyệt. B6 chỉ xếp hạng ứng viên. Không dùng kết quả kỹ thuật làm nhãn pháp lý. Xem [hướng dẫn cài đặt, kiểm thử và đóng gói](docs/BPIC2017_WORKFLOW_V36.md).

**[BPIC2017 v3.5](docs/BPIC2017_WORKFLOW_V35.md)** là bản đối chứng đã lưu tại tag cục bộ `v3.5-frozen`. Chạy `python scripts/run_loan_v35.py preflight --lock-sha256 d7b8ca7192991050ebfd06d625d5c7c48014972372edcf8666d135842f3a6cfa` để kiểm tra khóa và tái lập dev. Luôn truyền dấu khóa ghi ở đây: thiếu nó, một file khóa đã bị tạo lại cùng mã nguồn đã sửa vẫn qua được bước kiểm. Lệnh `workflow` dùng KG và quy tắc chuyên gia, không gọi LLM. B6 chỉ xếp hạng ứng viên. Báo cáo `neural_study` so sánh B6 với B5 và các đối chứng trên các hồ sơ có ít nhất hai offer phân biệt được tạo trước mốc chấp nhận. Nghiên cứu hai lượt khóa câu trả lời trước khi hiện hỗ trợ và dùng `human-finalize` để xử lý căn cứ bổ sung ở cả hai lượt. Dấu điểm không tự xác lập vi phạm. Các bản đối chứng [v3.4](docs/BPIC2017_WORKFLOW_V34.md), [v3.3](docs/BPIC2017_WORKFLOW_V33.md), [v3.2](docs/BPIC2017_WORKFLOW_V32.md), [v3.1](docs/BPIC2017_WORKFLOW_V31.md) và [v3.0](docs/BPIC2017_WORKFLOW_V3.md) chạy độc lập.

## Đối chứng v2 và các lệnh dùng chung

**Bắt đầu với [quy trình thực nghiệm BPIC2017 v2 đã khóa](docs/BPIC2017_WORKFLOW_V2.md)**. Dùng `python scripts/run_pipeline.py preflight --strict` trên môi trường đã chuẩn bị. Lệnh `benchmark run` chạy riêng từng tập của D1 (300 mẫu công khai) và D2 (1.760 mẫu tổng hợp theo nhóm). Lệnh `benchmark screen` kiểm 22 quy tắc trên từng application ở D3 và báo riêng những kết luận còn đứng vững khi lịch sử có thể thiếu. Nhãn pháp lý của người duyệt cho từng offer và khoản luật dùng đường chạy `experiment` riêng bên dưới.

[Hướng dẫn KG pháp lý, MiniLM, phép kiểm trên offer và đánh giá bằng chứng](docs/BPIC2017_EVIDENCE_WORKFLOW.md) mô tả cách dựng tri thức một lần, chạy cục bộ và mở báo cáo HTML của một hồ sơ. Mặc định `expert` không cần mô hình. Khi thêm `--encoder`, MiniLM chỉ xếp hạng các gợi ý để người duyệt đối chiếu. Bộ kiểm ký hiệu dùng các kênh bằng chứng được xác nhận riêng.

Từ thư mục gốc, dùng môi trường Python 3.11.9 đã kiểm thử. Tệp KG đã dựng có tại `data/processed/loan_policy_2008_48.json`. Nếu muốn dựng lại, lệnh `prepare` nhận PDF hoặc các khoản đã tách cùng lược đồ hoạt động.

```powershell
python -m pip install -r requirements.txt
python scripts/run_pipeline.py --help
```

Lệnh dưới đây chạy cục bộ ở chế độ `expert`. Quy tắc lấy từ danh mục của dự án và bộ suy luận ký hiệu kiểm trên KG, với **0 lần gọi LLM**. Truyền `--events` nếu log nằm ngoài thư mục mặc định `~/nsai_archive_bpic2017/data/interim`.

```powershell
python scripts/run_pipeline.py experiment --out results/loan/run01
```

Mỗi lần chạy tạo `retrieval.json` để so sánh truy xuất theo application, SQL và KG. Thêm `--encoder results/loan/encoder` để đo cả MiniLM kết hợp KG. Mở `expert.cases.jsonl` để xem các phép rà nghiệp vụ và kết quả từng thành phần trên cùng hồ sơ. Lệnh sau xuất báo cáo HTML cho application đầu tiên trong lần chạy. Dùng mã hồ sơ cụ thể nếu cần.

```powershell
$caseId = (Get-Content -Encoding utf8 results/loan/run01/expert.cases.jsonl -TotalCount 1 | ConvertFrom-Json).case_id
python scripts/run_pipeline.py case --candidate results/loan/run01/expert.jsonl --case-id $caseId --out results/loan/run01/review.html
```

Thêm `--stress` vào lệnh `experiment` để đánh giá E1–E11 bên cạnh E0 trên bản sao của phép rà điểm tín dụng. Điểm truy xuất đo việc ghép đúng bản ghi tạo offer. Việc đánh giá kết luận pháp lý và tác động lên thời gian duyệt cần nhãn và quan sát độc lập.

Thư mục của lần chạy chứa đồ thị bằng chứng, quy tắc, kết quả từng offer–khoản và CSV rà soát. Nếu có nhãn độc lập, truyền `--labels reviewed.csv` để tính điểm tổng hợp và điểm riêng từng khoản. Khi chủ động đối chứng với LLM, thêm `--modes expert graph` hoặc `--modes expert text graph` để sinh thêm quy tắc ứng viên và so sánh từng cặp phương pháp. Chỉ mục `experiment.json` ghi các chế độ đã chạy. [Định dạng chứng từ, ánh xạ đã duyệt và hướng dẫn chạy từng bước](docs/BPIC2017_LOAN_COMPLIANCE.md)

Để phát triển và chạy bộ kiểm thử, cài `requirements-dev.txt`, sau đó chạy `python -m pytest -q`.

## Phạm vi mã nguồn

| Thành phần | Vị trí |
|---|---|
| Điều phối lệnh, đọc XES/parquet, chấm điểm | `scripts/run_loan_compliance.py` |
| Kiểm nghiệp vụ, benchmark chung và phân tích độ nhạy | `src/kg/loan_workflow.py`, `src/evaluation/loan_benchmark.py`, `scripts/loan_benchmark.py` |
| Danh mục nghiệp vụ, tiêu chí và mã băm đã khóa | `configs/loan_workflow.json`, `configs/loan_benchmark_protocol_v2.json`, `configs/loan_benchmark_lock_v2.json` |
| Dữ liệu đối chứng theo nhóm và kiểm tra trước thực nghiệm | `src/evaluation/loan_counterfactual.py`, `scripts/loan_preflight.py` |
| Truy xuất khoản, sinh và kiểm quy tắc, liên kết sự kiện với offer | `src/evaluation/loan_compliance.py` |
| Dựng KG và kiểm ký hiệu trên đồ thị | `src/kg/legal_graph_builder.py`, `src/kg/loan_reasoner.py` |
| Ánh xạ bằng chứng mặc định | `configs/loan_evidence.json` |
| Phạm vi phép kiểm và thành phần có trích dẫn | `configs/loan_rule_catalog.json`, `configs/loan_components.json` |
| Danh mục nguồn và các thành phần chờ thẩm định | `data/processed/loan_inventory_2008_48.json` |
| Kiểm thử hồ sơ tổng hợp | `tests/test_loan_compliance.py` |

[Thiết kế sau phản biện](docs/BPIC2017_V31_DESIGN_REVIEW.md) · [Kiểm thử mốc v3.0](docs/BPIC2017_V3_POSTLOCK_QA.md)
