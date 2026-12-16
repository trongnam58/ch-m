# BPIC2017 v3 · Hướng dẫn chạy và phân tích kết quả

**Đã hoàn tất phần kỹ thuật trên dev.** Phiên bản v3 giữ nguyên mã khóa v2, dùng điểm vào riêng `scripts/run_loan_v3.py`. D4 đo liên kết và chứng cứ nghiệp vụ ở mốc chấp nhận offer. Người nghiên cứu giữ quyền mở tập đánh giá, thu nhãn và đo thời gian thực tế. V3 chưa xác lập độ chính xác phát hiện vi phạm pháp luật trên BPIC2017.

[Giao thức D4](../configs/loan_v3_protocol.json) · [Dấu vân tay dev](../configs/loan_v3_design.json) · [Khóa nguồn v3](../configs/loan_v3_lock.json) · [Phản biện](BPIC2017_V3_PEER_REVIEW.md) · [Hàng đợi](BPIC2017_V3_QUEUE.md) · [Nghiên cứu người duyệt](BPIC2017_V3_HUMAN.md)

## 1. Trên máy đã chuẩn bị

Chạy ở thư mục gốc bằng PowerShell, Python 3.11.9. Dùng chung biến trong các khối lệnh sau. Khóa v3 gồm dấu vân tay 17 tệp chương trình, cấu hình và kiểm thử, cùng mã khóa v2. Lệnh kiểm tra xác minh dữ liệu dev, bộ mã hóa và phiên bản thư viện, chạy lại dự đoán, tính lại chỉ số và kiểm tra bất biến. Lệnh này chỉ dùng D4 dev.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$cli = "scripts/run_loan_v3.py"
$lock = "79523646258a5dde341a11cec33eeed0e92d0c604b74581e22c65548a992169e"
$root = "results/loan/workflow_v3"
& $py $cli preflight --lock-sha256 $lock
if ($LASTEXITCODE -ne 0) { throw "Không mở tập đánh giá khi preflight thất bại" }
```

**Đọc kết quả đã có.**

| Tệp dưới `results/loan/workflow_v3/` | Nội dung |
|---|---|
| `queue_dev/index.html` | Giao diện cục bộ để tra cứu 125 application, từng offer, sáu thành phần đã mô hình hóa và chứng cứ còn thiếu |
| `queue_dev/summary.json` | Tín hiệu điểm, trạng thái pháp lý, số yêu cầu trước và sau khi gộp |
| `queue_dev/mapping_review.jsonl` | Yêu cầu thẩm định theo vai trò và bối cảnh |
| `dev/inputs/design.json` | Cỡ mẫu thực, số trường hợp loại và phân bố kịch bản |
| `dev/results/metrics.json` | Từng phương pháp, từng kịch bản, từng nhóm, bất biến và bootstrap theo application |
| `dev/results/shortcut_audit.json` | Đối chứng đoán nhãn ngoài nhóm, kiểm tra mẫu trùng |
| `dev/results/predictions.jsonl` | Kết quả và yêu cầu bổ sung theo từng mã truy vấn |
| `dev/results/rankings.json` | Hai bảng xếp hạng hoạt động MiniLM chạy trên CPU |

Các tệp nằm trên máy nghiên cứu. Không đưa dữ liệu hồ sơ, tài liệu, trọng số mô hình, nhãn riêng hay kết quả test vào gói mã nguồn. Mã băm giúp phát hiện thay đổi so với bản đã biết. Giữ bản ghi mã khóa bên ngoài thư mục làm việc khi đăng ký trước.

## 2. Cách hoạt động

- **Hồ sơ thực.** `workflow` dựng kết quả chuyên gia của v2 từ log, sau đó dựng hàng đợi v3. `queue` dùng lại một lần chạy v2 có manifest. Mỗi mốc được kiểm tra trên các sự kiện đến mốc đó và các sự kiện có liên quan chưa rõ thời gian. Không lấy dữ kiện về chủ offer từ tương lai. Các trạng thái pháp lý, trích dẫn, đường dẫn và đích xác minh được giữ riêng. Mặc định không gọi LLM, không cần MiniLM cho hàng đợi.
- **Liên kết có căn cứ.** Dùng mã nguồn và quan hệ tạo–chấp nhận sau kiểm tra chủ sở hữu, vòng đời, thời gian và xung đột. Khi thiếu chủ, giữ các khả năng quan sát được và khả năng chưa thấy trong log. Tín hiệu điểm có thể là `POSITIVE` hoặc `ZERO`. Không đủ căn cứ dẫn đến `INSUFFICIENT`, có xung đột là `CONFLICT`, thiếu mốc là `NOT_ACTIVATED`. Đây đều là trạng thái kỹ thuật. Một offer có điểm 0 chưa xác lập vi phạm.
- **Yêu cầu chứng cứ.** [Bộ suy luận](../src/loan_v3/reasoning.py) biểu diễn nhiều thiếu hụt bằng AND, các phương án thay thế bằng OR. Sau khi trừ chứng cứ đã xác minh, bộ giải giữ các tập tối thiểu theo bao hàm, sắp theo chi phí quy ước. Đây là chi phí minh họa để so thứ tự. Tính tối thiểu chỉ đúng trong tập phương án đã cấu hình cho câu hỏi hiện tại. Sau khi xác nhận chủ, cần kiểm tra lại vì có thể phát sinh thiếu thời gian hoặc điểm.
- **Kiểm duyệt.** Gộp yêu cầu tìm tài liệu theo nhóm. Không gộp phạm vi áp dụng. Với Điều 5(1) và 6(1), xem dấu vết gửi và trả. Với 8(1), kiểm tra dòng tạo và tín hiệu điểm. Với 8(2), chỉ xem nhãn yêu cầu tăng hạn mức như gợi ý. Với 11(1) và 14(1), báo chứng cứ còn thiếu cho người duyệt. Duy trì phần xác minh riêng về sản phẩm, hợp đồng, ngoại lệ và hiệu lực. Xem [giới hạn dữ liệu](BPIC2017_DATA_LIMITS.md).
- **Đối chứng.** B1 dùng toàn application, B2 nối SQL, B3 dùng KG theo định danh và B4 lấy Top-3 MiniLM giao với kết quả KG của v2. B5 dùng KG, kiểm chứng ký hiệu, xử lý xung đột và lập yêu cầu chứng cứ. B6 xếp lại ứng viên chưa có liên kết bằng độ tương đồng hoạt động với truy vấn về trả và chấp nhận offer. B6 bị chặn nếu thay đổi căn cứ, danh tính xác nhận, yêu cầu hay trạng thái của B5. Tập đối chứng bổ sung gồm `latest`, `one_returned`, `exact_name` và `sql_guard` có khả năng báo xung đột. Hai cách đầu chỉ xếp hạng gợi ý. Không diễn giải điểm phân loại của chúng như hệ thống kết luận đầy đủ.

Ví dụ chạy luồng quan sát trên một tệp bất kỳ ở thư mục đầu ra mới. Đường dẫn dưới đây dùng dev. Nếu dùng toàn log, đây là một phần thực nghiệm do người nghiên cứu quyết định chạy.

```powershell
& $py $cli workflow --events results/loan/qa_v2_dev/dev.parquet --out "$root/workflow_replay" --lock-sha256 $lock
```

## 3. Phép đo D4 và giới hạn

Chọn lần chấp nhận hoàn tất có thời gian đầu tiên của mỗi hồ sơ, yêu cầu mã sự kiện, mã offer và một dòng tạo trước đó đúng mã, có điểm hữu hạn không âm. Mọi biến đổi cùng hồ sơ ở một tập. D4 xây lại dữ kiện từ log, không sao chép cạnh KG, mã application, cờ Selected/Accepted hay dữ liệu sau mốc. Mỗi truy vấn độc lập có mã giả riêng và sáu trường sự kiện. Nhãn và danh sách ứng viên thật được giữ ngoài đầu vào dự đoán. Người có quyền đọc thư mục vẫn có thể xem tệp tham chiếu, do đó cần quản lý quyền trong thực nghiệm.

| Kịch bản | Dữ kiện |
|---|---|
| G1 | Tiền tố log gốc |
| G2, G3 | Ẩn chủ ở lần chấp nhận, có thể ẩn thêm lần trả offer đúng |
| G4, G5, G6 | Tạo xung đột định danh, làm mất thời gian hoặc tạo hai điểm trái nhau |
| G7 | Thêm ứng viên cùng có dấu vết trả và ẩn chủ chấp nhận. Hai khả năng có cùng quan sát chỉ phát một lần |
| G8 | Cắt trước lần chấp nhận |
| G9 | Thêm nhiễu không liên quan cho từng biến thể G1–G8 |
| G10 | Dev mất điểm cùng một offer gây nhiễu. Tập dành riêng kết hợp mất điểm và thời gian |

G4, G5, G6, G10 có hai phiên bản cùng hình dạng. Lỗi ở offer đích hoặc chỉ ở offer khác. Chấm riêng `by_group.on_target` và `by_group.off_target`. Có tối đa 24 biến thể trên hồ sơ, gộp quan sát trùng sau khi chuẩn hóa mã. Đối chiếu số thực trong `design.json`. Không cộng các biến thể như hồ sơ độc lập. Bootstrap ghép cặp 500 lượt trên application gốc. Đọc chênh lệch theo thứ tự `method` trừ `minus`. Các khoảng này có tính thăm dò trên mẫu phát triển.

Hàm tham chiếu gán nhãn theo can thiệp, tách khỏi bộ suy luận. Cả hai dùng chung từ điển yêu cầu chứng cứ. Độ khớp trên D4 đo triển khai theo đặc tả. Khi cần đánh giá sự phù hợp của yêu cầu đối với nghiệp vụ thực, phải có chuyên gia thẩm định các phương án thay thế và tập kiểm tra độc lập.

## 4. Kết quả kiểm tra kỹ thuật trên dev

- 125 application, 168 offer, 4.800 sự kiện. 64 application có mốc phù hợp cho D4. 61 không có lần chấp nhận hoàn tất có giờ. Trên hồ sơ gốc có 50 tín hiệu điểm dương, 14 điểm 0 và 61 hồ sơ không kích hoạt. 1.008 dòng offer–khoản vẫn ở trạng thái REVIEW. Có 4.460 phần tử công việc được nhóm thành 3.461 nhóm trong hồ sơ, giữ đích của từng yêu cầu. Có 22 nhóm thẩm định liên hồ sơ cho 11 vai trò và hai loại đơn. Chưa đo thời gian tiết kiệm.
- 1.536 truy vấn D4 dev, gồm 704 cặp thêm nhiễu, 448 mẫu tác động đúng đích và 448 mẫu tác động ngoài đích nếu tính cả biến thể nhiễu của các cặp này. Các nhóm đếm có giao nhau. Có 576 trường hợp đủ căn cứ trả tín hiệu điểm, 832 cần hỏi thêm hoặc đối chiếu xung đột và 128 không kích hoạt.
- Trong lúc phát triển, phép đoán chỉ dựa vào dạng trường thiếu, mã lặp và loại hoạt động đạt 97,43% trên bản thử 1.088 mẫu. Đã thêm đối chứng ngoài đích trước khi chốt v3. Kết quả trên bản đã khóa là 69,01%. Đây là điều chỉnh dựa vào dev. Vẫn có tín hiệu từ cấu trúc mẫu, không khẳng định đã loại hết đường tắt. Không có đầu vào trùng sau chuẩn hóa mã trên dev.

| Phương pháp | Đúng trạng thái kỹ thuật | Ghi chú |
|---|---:|---|
| B1 | 44,53% | Không xác nhận đúng chủ từ liên kết độc lập |
| B2 và B3 | 83,33% | Khi thiếu dữ kiện, không có nhánh nhận diện xung đột riêng |
| B4 và exact_name | 82,36% | Cùng độ chính xác tổng hợp |
| B5 và B6 | 100% | Đúng đặc tả trên dev, không có xác nhận thiếu căn cứ trong thử nghiệm này |
| sql_guard | 100% | Thêm điều kiện xung đột vào SQL cũng khớp nhãn |

B5 và B6 trả đúng tập phương án tối thiểu cho 832 mẫu có yêu cầu theo từ điển cấu hình. Các phương pháp khác chưa triển khai đầu ra này. Không dùng điểm của chúng ở trường này để khẳng định B5 vượt thuật toán có chức năng tương đương. Trong 256 lượt xếp hạng có thể đối chiếu với chủ ẩn, B5 đứng đầu đúng 238, B6 đúng 240, chọn dòng mới nhất cũng đúng 240. G7 và biến thể G9 tương ứng bị loại khỏi điểm này. Thứ hạng không xác nhận danh tính. Chưa có bằng chứng cần dùng neural trong hàng đợi mặc định.

## 5. Lệnh dành riêng cho người mở đánh giá

**Không chạy các lệnh sau trong quá trình phát triển.** Chốt nghiên cứu trước khi chạy. Dùng hai protocol gốc theo [dấu vân tay đã ghi trước](BPIC2017_ART8_PILOT.md). Bộ dựng kiểm tra mã băm và lấy danh sách loại trừ, không đọc câu trả lời của người duyệt. Nguồn là bản Parquet gốc và hai tập D1 của v2 đã chuẩn bị. Loại cả D1 dev, D1 test, pilot và mẫu Điều 8 đã dành riêng, sau đó chọn 512 application hợp lệ theo thứ tự băm. Đây là cỡ mẫu kỹ thuật do dự án chọn, chưa tính lực thống kê cho kết quả pháp lý hiếm. Không dùng các hồ sơ này để tinh chỉnh sau khi mở.

```powershell
$log = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
$pilot = "results/loan/art8_pilot_v1/packet/protocol.json"
$reserved = "results/loan/art8_holdout_v1/packet/protocol.json"
$opts = @("--root",$root,"--split","heldout_test","--events",$log,"--exclude-protocol",$pilot,"--exclude-protocol",$reserved,"--lock-sha256",$lock)
& $py $cli prepare @opts
if ($LASTEXITCODE -ne 0) { throw "Không tạo được dữ liệu chính thức" }
& $py $cli run @opts
if ($LASTEXITCODE -ne 0) { throw "Không ghi đè kết quả, kiểm tra lỗi" }
& $py $cli verify --root $root --split heldout_test --lock-sha256 $lock
```

Lệnh `prepare` kiểm tra dev, dựng đầu vào và tham chiếu. `run` dựng lại đầu vào trong thư mục tạm để đối chiếu trước khi đánh giá. `verify` tái lập kết quả của lần đã hoàn thành. Không có lệnh mặc định mở tập dành riêng. D1, D2 và D3 vẫn dùng [điểm vào v2](BPIC2017_WORKFLOW_V2.md), với phạm vi tái hiện, hồi quy và độ phủ tương ứng.

## 6. Bổ sung chứng cứ và đánh giá con người

Xem [hướng dẫn thử nghiệm](BPIC2017_V3_HUMAN.md) trước khi tạo phiếu. Dùng mẫu độc lập khi đo chính thức. Hai người lập tham chiếu từ log, phân xử, khóa tham chiếu rồi mới phát phiếu so sánh cho người rà khác. Chỉ số chính là số application giải quyết đúng và đủ mỗi giờ theo ngân sách đã cấp, kèm bỏ sót và khẳng định sai. Không chuyển nhãn máy thành nhãn người. Thời gian là số tự ghi. Hai người rà phù hợp cho pilot.

Lệnh `recheck` chỉ xác minh lại tín hiệu kỹ thuật khi đã có người duyệt liên kết còn thiếu. Mỗi dòng trong `links.jsonl` dùng dạng sau, thay tất cả giá trị minh họa bằng giá trị đã kiểm tra. Thư mục chứa tệp này giữ các tài liệu cục bộ. Mỗi phương án cần một bản ghi chấp nhận gốc, hoặc hai chứng từ riêng `signed_offer` và `transaction_bridge`. Ghi SHA-256 bằng chữ thường cho từng tệp. Giao dịch, hồ sơ và offer phải khớp. Một mã giao dịch trong cùng application chỉ được xác nhận cho một chủ.

```json
{"queue_sha256":"sha256-cua-queue.jsonl","case_id":"app","event_node":"event:a","event_id":"a","time":"2016-01-07T00:00:00+00:00","offer_id":"x","transaction_id":"tx","reviewer":"R","reviewed_at":"2026-12-01T00:00:00Z","basis":"Đã đối chiếu giao dịch trong nguồn tiếp nhận","documents":[{"role":"acceptance_record","file":"receipt.pdf","sha256":"sha256-cua-tep","case_id":"app","offer_id":"x","transaction_id":"tx"}]}
```

```powershell
& $py $cli recheck --queue "$root/queue_dev/queue.jsonl" --links "results/loan/reviewed/links.jsonl" --out "$root/technical_recheck"
```

Gói dev nguyên bản chủ yếu minh họa tín hiệu đã liên kết. Không tạo liên kết giả cho các mốc đã có chủ. Lệnh yêu cầu mã đã nằm trong danh sách ứng viên và một lần chấp nhận chưa có định danh offer. Kết quả trước và sau lưu riêng, không thay thế KG gốc hoặc quyết định pháp lý. Chương trình đối chiếu mã băm và nội dung khai báo của người duyệt. Xác thực bản thân tài liệu, sản phẩm và phạm vi hiệu lực vẫn cần người có thẩm quyền.

## 7. Tái lập dev trên máy mới

Dùng mã nguồn đầy đủ hoặc `archive/bpic2017-workflow-v3.zip`, chuẩn bị Python 3.11.9, thư viện, MiniLM và D1 của v2 theo [hướng dẫn máy mới](BPIC2017_WORKFLOW_V2.md). Đặt Parquet gốc trong thư mục lưu trữ đã nêu. Chạy ở thư mục chưa có `workflow_v3/dev`. V3 lọc 125 hồ sơ dev công khai từ log khi truyền Parquet gốc. Không cần nhãn kín để tái lập dev.

```powershell
$log = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
& $py $cli prepare --events $log --lock-sha256 $lock
& $py $cli run --lock-sha256 $lock
& $py $cli preflight --lock-sha256 $lock
& $py $cli workflow --events "$root/dev/dev.parquet" --out "$root/sample" --lock-sha256 $lock
& $py -m pytest -q tests/test_loan_v3_core.py tests/test_loan_v3_metrics.py tests/test_loan_v3_queue.py tests/test_loan_v3_human.py
```

Trên máy dự án đã có bộ dev cục bộ tại `results/loan/qa_v2_dev/dev.parquet`, nên lần chuẩn bị mặc định không sao chép thêm log. Kiểm thử tích hợp dùng đường dẫn này và có thể tự bỏ qua khi không có bộ dev hoặc encoder. Không chỉnh tệp khóa khi muốn chạy lại. Dùng thư mục mới và truyền cùng `--root` cho các bước D4.
