# BPIC2017 v3.9 · Kiểm tra bằng chứng theo hồ sơ và offer

[Giao thức](protocol.json) · [Khóa nguồn](lock.json) · [Phương pháp đối chứng](../v38/README.md) · [Hợp đồng 22 quy tắc](../v37/contracts.json)

## Quy trình

1. Đọc Parquet và đối chiếu SHA-256. Giữ số dòng gốc từ 0. Cấm trộn nguồn và phiên bản trong một hồ sơ.
2. Biên dịch từ KG chính sách, kiểm hợp đồng 22 quy tắc, dựng đồ thị sự kiện từng hồ sơ. Dùng hai định nghĩa gửi offer riêng như v3.8. Kênh chính là `mail_and_online`.
3. Đánh giá 22 quy tắc cùng lúc. Mỗi quy tắc giữ kết quả cấp hồ sơ. Sáu quy tắc được kiểm lại theo offer. Ba quy tắc khác dùng đường đi qua quyết định. Không cộng các biến thể thành quy tắc mới.
4. Đối chiếu tính nhất quán của liên kết. Đánh dấu thiếu, mâu thuẫn, mất mốc và trường hợp cần nguồn độc lập. Gợi ý học máy không được ghi thành bằng chứng.
5. Lập kế hoạch lấy tài liệu dùng chung theo từng hồ sơ và kênh. Xuất nhật ký, hàng đợi và trang xem cục bộ. Phán quyết pháp lý luôn để người có thẩm quyền đánh giá.

| Phạm vi chính | Mã |
|---|---|
| Cấp hồ sơ, 13 quy tắc | R01, R02, R03, R06, R08, R10, R11, R12, R13, R15, R20, R21, R22 |
| Liên kết trực tiếp theo offer, 6 quy tắc | R04, R05, R07, R09, R16, R18 |
| Qua sự kiện chấp nhận, 3 quy tắc | R14, R17, R19 |

Các quan sát phụ `additional_evidence` tách riêng ngữ nghĩa mới. R03 kiểm tính liền kề và đường liên kết. R06 tìm việc từ chối cùng offer trước quyết định. R11 và R22 tìm lần hủy của từng offer đã tạo và chưa có kết thúc quan sát được trước khi hủy hồ sơ, R22 giới hạn 30 ngày. R21 kiểm chi phí tháng từng offer. Các quan sát này chưa được chấm như các quy tắc mới có tham chiếu độc lập.

## Cách đọc

| Trường | Cách hiểu |
|---|---|
| `original_status` | Kết quả cấp hồ sơ theo phiên bản trước |
| `status` | Kết quả kỹ thuật trên vết đã nhận trong phạm vi chính |
| `supported` | Đánh giá theo bằng chứng trên những mốc đã thấy. Không bảo đảm mọi mốc trong thực tế đã được ghi |
| `path` | Dòng quyết định, dòng chấp nhận, dòng tạo offer |
| `structural_warning` | Nghi ngờ liên kết, không tự đổi mã |
| `requires_external_reconciliation` | Kiểm tra sổ liên kết hoặc hồ sơ gốc bên ngoài log |
| `unverified_candidates` | Tài liệu gợi ý, tối đa hai lựa chọn, chưa được xác thực |
| `legal_verdict` | Để trống, không xác nhận tuân thủ pháp luật |

`INACTIVE` nghĩa là không thấy mốc kích hoạt. `CONFLICT` là dữ liệu mâu thuẫn. `UNKNOWN` là thiếu căn cứ để quyết định. `SATISFIED` và `VIOLATION` chỉ áp dụng cho phép kiểm kỹ thuật tương ứng. Tổng hợp ưu tiên mâu thuẫn, phản ví dụ, chưa rõ, sau cùng là đạt. Trên log thiếu, không thấy sự kiện yêu cầu chưa đủ để kết luận vi phạm. Bằng chứng xác nhận sự liền kề cũng cần kiểm độ đầy đủ của log. Đọc cả kết quả từng mốc.

R14, R17 và R19 yêu cầu đúng một O_Accepted hoàn tất trước A_Pending. OfferID của sự kiện đó phải khớp EventID của O_Create Offer trước nó. Không suy thứ tự từ số dòng nếu trùng giờ. Các guard lần lượt là OfferedAmount > 0, CreditScore > 0 và Selected = true. Điểm 0 làm sai phép so sánh số học, không chứng minh thẩm định tín dụng chưa diễn ra. R19 xem cờ hồi cứu. Không dùng Selected hoặc Accepted để chọn offer. Cảnh báo về cờ khác sự kiện không phải vi phạm.

Ở hồ sơ nhiều offer, kiểm tra thêm bằng chứng O_Returned trong phần log tính đến lúc chấp nhận. Chỉ công nhận đối chiếu nội bộ nếu có đúng một ứng viên còn mở đã trả, đúng ID, có một lần trả hợp lệ ở thời gian phân biệt sau lúc tạo và trước chấp nhận. Thiếu bằng chứng hoặc nhiều ứng viên cần xác minh. Nếu cả hai sự kiện trỏ nhầm cùng ID thì log có thể tự nhất quán. Vì thế vẫn yêu cầu nguồn định danh độc lập cho cầu nối đa offer. Đây là kiểm tra bổ sung được thiết kế từ dev.

## Tái lập và chạy

Chạy PowerShell từ thư mục gốc, Python 3.11. Cài theo `requirements-dev.txt` nếu chưa có môi trường. Không dùng LLM và không tải log lên dịch vụ. Bản ZIP chứa nguồn, tài liệu và kiểm thử. Dữ liệu, mô hình và mã GitHub dùng đối chứng là tài sản cục bộ riêng. Để tái lập trên máy khác cần phục hồi môi trường v3.8, gồm đầu ra dev của các phiên bản trước, `results/loan/qa_v2_dev/dev.parquet`, `results/loan/encoder`, kết quả `results/loan/workflow_v38/dev/full` và bốn tệp GitHub đã kiểm SHA-256. Xem [hướng dẫn v3.8](../v38/README.md). Khi cần tạo lại tập kết quả v3.8 full, dùng `--profile full benchmark` sau các tùy chọn chung của v3.8. Nếu dùng bản clone ngoài đường dẫn mặc định thì thêm `--upstream` trước tên lệnh.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$pin = "ddb10377950d5e6fff3491ada90c26d2ce8a5586f0600dd03601a1a8027419c0"
$v39 = @("-X","utf8","-B","-m","v39","--lock-sha256",$pin)
& $py @v39 check
& $py @v39 preflight
```

`check` kiểm dấu nguồn LF và chuỗi v3.8 trở về trước. `preflight` yêu cầu v3.8 tái lập dev, kiểm hai dấu đầu ra full cũ đã ghim, chạy lại v3.9 dev ở thư mục tạm và đối chiếu toàn bộ đầu ra. Chỉ tiếp tục khi lệnh thành công. Lệnh ghi từ chối ghi đè. Nếu muốn tái lập ở thư mục mới, chạy `& $py @v39 --root results/loan/replay_v39 dev` rồi `& $py @v39 --root results/loan/replay_v39 verify-dev`. Để chạy kiểm thử đơn vị, dùng `& $py -X utf8 -B -m pytest -p no:cacheprovider -q v39/tests`.

### Tập thực nghiệm chính thức do người nghiên cứu chạy

Chỉ sử dụng sau khi quyết định chốt giao thức và các giả thuyết. Hai đường dẫn sau là giao thức lấy mẫu cũ để loại trừ, không phải đáp án của lần chạy này. `heldout-test` tự chạy lại preflight trước khi mở dữ liệu dành riêng. Để tránh chạy thừa, có thể bỏ qua lệnh preflight riêng nếu thực hiện quy trình dưới đây.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$pin = "ddb10377950d5e6fff3491ada90c26d2ce8a5586f0600dd03601a1a8027419c0"
$v39 = @("-X","utf8","-B","-m","v39","--lock-sha256",$pin)
$exclude = @("--review-protocols","results/loan/art8_pilot_v1/packet/protocol.json","results/loan/art8_holdout_v1/packet/protocol.json")
& $py @v39 heldout-test @exclude
if ($LASTEXITCODE -eq 0) { & $py @v39 verify-heldout @exclude }
```

Đầu ra ở `results/loan/workflow_v39/heldout_test`. Phép kiểm lại chạy lại cùng thiết kế và so từng dấu tệp. Không đổi tham số theo kết quả heldout. Mỗi lần chạy và kiểm lại có thể lâu hơn dev đáng kể. Không tạo trước thư mục đích. Không chạy `dev` lên thư mục đã có dữ liệu.

Tập được rút từ nguồn đã ghim của v2 theo giao thức v3.8, lấy 512 hồ sơ **trước lọc**. Loại các tập đã sử dụng theo giao thức cũ, thiếu điều kiện tham chiếu, trùng cấu trúc và các vết đổi ID hoặc tịnh tiến cả trục thời gian. Không lấy bù. Báo số hồ sơ thực dùng và lý do loại từ `manifest.json`. Chỉ đánh giá độ bền có kiểm soát trên mẫu đủ điều kiện, không ngoại suy tỷ lệ vi phạm của ngân hàng.

### Kiểm log riêng

```powershell
$log = "results/loan/qa_v2_dev/dev.parquet"
$digest = (Get-FileHash -LiteralPath $log -Algorithm SHA256).Hash.ToLowerInvariant()
$screen = @("--log",$log,"--input-sha256",$digest,"--output","results/loan/example_v39")
& $py @v39 screen @screen
if ($LASTEXITCODE -eq 0) { & $py @v39 verify-screen @screen }
```

Lệnh này nhận Parquet cùng schema BPIC2017 và không cần tham chiếu sạch. Mặc định ưu tiên tài liệu tạo gần nhất. Thêm `--neural` vào cả hai lệnh để dùng MLP huấn luyện từ dev, với kiểm tra tách tập. Khi đầu vào chính là dev, mỗi hồ sơ chỉ nhận mô hình được huấn luyện ngoài nhóm của nó. Cấm dùng bản sao hồ sơ huấn luyện làm mẫu đánh giá độc lập.

## Tệp kết quả

- `review.html` là trang xem ngoại tuyến. Lọc theo hồ sơ, kênh, trạng thái rồi chọn đường dẫn để đánh dấu dòng nguồn. Tệp có mã định danh và dữ liệu nội bộ. Không gửi cho người tham gia thí nghiệm mù.
- `records.jsonl`, `review.jsonl` và `summary.json` lưu kết quả, kế hoạch lấy tài liệu và thống kê. Mỗi hồ sơ có hai kênh riêng. Không cộng số hồ sơ qua các kênh.
- `comparison.json` là bảy đối chứng v3.8. Dev dùng lại kết quả đã ghim. Trên tập chính thức, cả bảy phương pháp chạy lại trên chính các hồ sơ còn lại.
- `stress.json` có 301 kịch bản cho sáu quy tắc theo offer. Đối chiếu B4 và B6 với v3.8. So sánh SQL và KG với cùng chính sách bằng chứng, sau đó thêm kiểm cấu trúc cho KG. `all` gồm toàn mẫu, `affected` chỉ gồm hồ sơ bị thay đổi. E12 còn tách theo hồ sơ đổi sang offer đã tạo trước, tạo sau hoặc trùng giờ, và nhóm hỗn hợp.
- `decision_paths.json` đánh giá riêng ba quy tắc qua A_Pending. Mỗi offer thay thế hợp lệ về thời gian được thử một lần. `other_offer` đếm các kết luận dẫn nhầm offer. `correct_label_wrong_witness` đếm nhãn tình cờ đúng nhưng dẫn sai. `wrong_path` đếm sai đường dẫn trọn vẹn. Không coi các bản thay thế trên cùng hồ sơ là quan sát độc lập.
- `retrieval.json` đánh giá E03 MCAR 20% với ba seed. Xếp tài liệu theo thời gian, heuristic, mô hình tuyến tính có tương tác và MLP 8 nút ẩn trên đặc trưng lân cận quan hệ và thời gian. Chỉ dùng phần lịch sử trước mốc bị che. Không dùng thuộc tính hậu nghiệm để chọn liên kết. Dev dùng 5 nhóm tách theo hồ sơ, tập chính thức chỉ dùng mô hình học từ dev. Báo riêng trường hợp nhiều ứng viên và trên hai ứng viên, dùng khoảng bootstrap ghép theo hồ sơ. Đây là bài toán xếp hạng tài liệu, không tự động sửa liên kết.
- `ledger.jsonl` ghi nhận biến thể và dự đoán. `comparison.jsonl` xuất thêm cho đối chứng chính thức. `manifest.json` ghi danh mục và dấu tệp.

Kế hoạch lấy bằng chứng chọn hợp tài liệu có tổng chi phí nhỏ nhất theo các phương án đã mô hình hóa, trong từng hồ sơ và từng kênh. Một tài liệu chỉ tính một lần nếu cùng loại và cùng đối tượng. Giả định một lần đối chiếu độ đầy đủ có thể dùng chung cho cả dòng thời gian hồ sơ. Đơn vị chi phí do giao thức quy định, không phải phút công thực tế. Khi các giả định này thay đổi phải đánh giá lại.

## Thực nghiệm với người duyệt

[Bộ pilot ba điều kiện v3.8](../v38/README.md) vẫn áp dụng cho sáu quy tắc gốc, đo hỗ trợ của giao diện cũ so với log và GitHub. Tách người tham gia, người lập tham chiếu và người phân xử. Chưa có số liệu người thật. Không gán hiệu ứng pilot đó cho 22 quy tắc, cho mô hình mới hoặc cho trang xem v3.9.
