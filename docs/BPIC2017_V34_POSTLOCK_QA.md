# Kiểm thử độc lập sau khóa BPIC2017 v3.4

**Nên hoãn thực nghiệm chính thức với người duyệt và các kết luận về độ an toàn của hệ thống.** Bản v3.4 tái lập được trên dev. Bảy nhóm P1 có thể làm sai căn cứ, bỏ sót phản chứng, chặn việc xác minh hoặc làm lẫn phiếu giữa hai nghiên cứu. Bảy nhóm P2 liên quan đến chi phí, kế hoạch bổ sung chứng cứ, phân tầng và tiêu chí đo. Hai nhóm cuối nêu vấn đề thiết kế so sánh, cần chốt tiêu chí trước khi dùng tập riêng.

Ba agent phụ trách chứng cứ, tra tài liệu và nghiên cứu người duyệt. Lượt tổng hợp kiểm tra thêm luồng xác minh lại, đánh giá xếp hạng, chạy lại toàn bộ ca bổ sung và đối chiếu với dev. Chỉ dùng dữ liệu tự tạo và dev, không mở tập thực nghiệm dành riêng hay gold thật của người tham gia. Mã hệ thống, giao thức, khóa, ZIP và kết quả dev được giữ nguyên. Các tệp QA bổ sung nằm ngoài bản khóa.

## Bằng chứng kiểm thử

| Phép kiểm | Kết quả |
|---|---|
| [Khóa nguồn](../configs/loan_v34_lock.json) | `53874ad176126671be20fef75606af8ef30a85ecc83151a4d141c63aac2a0d03` |
| ZIP | 180 tệp, SHA-256 `1fe581ca7dfbe118abb1ebeace95cc7fa644058df6037ae5dfcb5434e9562888`. Giải nén sạch, kiểm khóa và chạy lại 25/25 ca hồi quy đạt. |
| Preflight | PASS, 64 hồ sơ ghép cặp với v3.3, xác minh lại đầu ra dev, 40 cặp gốc, 40 xen kẽ, 16 đổi mã và 256 cấu hình mô phỏng. |
| Bộ chuẩn và dev | 381 ca chuẩn cùng 1 ca dev đạt. Một cảnh báo của pm4py về trình đọc XES. 25 ca trong ZIP đã được tính trong bộ chuẩn. |
| Độ phủ | 68% khi đo kết hợp câu lệnh và nhánh trên riêng `src/loan_v34` bằng 25 ca hồi quy v3.4 và 1 ca dev. Các tệp `limits.py`, `release.py`, `workflow.py` lần lượt đạt 8%, 12%, 55%. Phép đo này chưa gồm các lần chạy CLI riêng hoặc bộ bổ sung. |
| Ruff | Đạt trên 5 tệp Python bổ sung. |

| Bộ ca bổ sung | Đạt | Không đạt | Nhóm phát hiện |
|---|---:|---:|---:|
| [Chứng cứ](../qa/audit_v34_evidence.py) | 3 | 6 | 4 |
| [Tra tài liệu](../qa/audit_v34_acquisition.py) | 3 | 8 | 4 |
| [Người duyệt](../qa/audit_v34_human.py) | 4 | 4 | 3 |
| [Xác minh lại và xếp hạng](../qa/audit_v34_workflow.py) | 3 | 3 | 3 |
| **Tổng** | **13** | **21** | **14** |

Bộ bổ sung chủ đích tìm phản ví dụ. Nhiều ca thử cùng một cơ chế với các giá trị khác nhau. Một ca tổng hợp kiểm thêm 288 cấu hình và lặp lại hai nhóm đã tìm được. Không suy ra tỷ lệ lỗi thực tế từ 21/34 hay 16/288.

## P1 cần xử lý trước khi lấy kết quả chính thức

| Nhóm | Phản ví dụ đã chạy | Điều kiện nghiệm thu |
|---|---|---|
| 1. Dòng nối chưa được xác minh | CREATE b→x thiếu lifecycle, hai bản b khuyết chủ có điểm 700 và 0. KG và SQL yêu cầu bổ sung. [Bộ kiểm tham chiếu](../src/loan_v33/study.py#L93) vẫn cho phép gán mâu thuẫn điểm. | Chỉ dùng liên kết đã xác nhận để kết luận. Khi bản nối là căn cứ duy nhất và chưa rõ trạng thái hoàn tất, yêu cầu xác minh. Giữ đối chứng với dòng nối hoàn tất. |
| 2. Dòng nối không có điểm | [Bước chọn lần đánh giá](../src/loan_v33/evidence.py#L31) lọc mất b→x thiếu điểm, dù bản sao b ghi 700. Có thêm c→x điểm 0 ở giờ khác làm hai bộ kiểm báo mâu thuẫn sai. Nếu c cùng giờ và d→x có điểm 700 ở giờ khác, cả hai lại bỏ sót mâu thuẫn thật. | Tách xác định chủ theo nguồn, phiên bản và mã bản ghi khỏi lọc giá trị điểm. Kiểm tra cặp cùng giờ trước khi chuyển sang yêu cầu lịch sử đánh giá. |
| 3. ACCEPT chưa rõ trạng thái hoàn tất | CREATE có EventID x và chủ y, ACCEPT ghi chủ x nhưng thiếu lifecycle. [KG và SQL](../src/loan_v34/evidence.py#L95) lẫn [tham chiếu](../src/loan_v33/study.py#L113) cùng xác nhận xung đột chủ chỉ dựa vào mốc chưa hoàn tất. | Áp dụng quy tắc của [giao thức](../configs/loan_v34_protocol.json) cho cả mốc. Giữ xung đột chỉ khi các dòng đã xác minh đủ tự chứng minh. |
| 4. Dừng sớm khi có thể bác thời điểm | Mốc ngày 02/01, biên nhận R vắng, bản nối B ghi 03/01. Với ngân sách 2, tự động chỉ đọc R rồi dừng. Thủ công đọc R rồi B phát hiện mâu thuẫn. [Bộ lập kế hoạch](../src/loan_v34/acquisition.py#L147) vẫn tính cả chi phí bản ký S. | Tách đường bác từng trường khỏi đường xác nhận đầy đủ. Kiểm lại chủ đã biết, chưa biết và chi phí khác nhau. |
| 5. Dữ kiện khuyết bị xem là phản chứng | `review-step` với ACCEPT thiếu EventID hoặc lifecycle và chứng từ khớp các trường đã biết đổi `INSUFFICIENT` thành `CONFLICT`. [Ghép biên nhận](../src/loan_v32/acquisition.py#L119) và [ghép bản nối](../src/loan_v32/acquisition.py#L154) coi thiếu khóa như khác khóa. | Tách không thể xác minh, dữ liệu không hợp lệ và hai giá trị đã biết trái nhau. Từ chối gắn hoặc giữ yêu cầu bổ sung khi chưa đủ định danh. |
| 6. Nhận nhầm phiếu phân xử gold | Hai nghiên cứu khác mã và điểm nguồn 700 so với 701, cùng bốn tranh chấp và cùng người phân xử. Chép CSV phân xử cũ sang nghiên cứu mới vẫn khóa gold 4/4. Chép phiếu tham chiếu bị chặn. [Lệnh tạo phiếu phân xử](../src/loan_v34/study.py#L84) chưa truyền mã nghiên cứu và lượt. | Ràng buộc phiếu phân xử với `study_id`, `phase`, `packet_id` và nội dung nguồn như các phiếu còn lại. Thử sao chép chéo nghiên cứu kể cả khi câu trả lời hợp lệ ở cả hai. |
| 7. Xác minh lại mất phạm vi nguồn | Parquet có hai nguồn cùng dùng EventID b cho x và y. Hàng đợi v3.4 cho x là ứng viên. Sau khi nộp biên nhận đúng x, [recheck](../src/loan_v34/workflow.py#L257) gọi lại [bộ kiểm cũ](../src/loan_v3/adjudication.py#L28) gộp hai nguồn, ném `ValueError`. Đổi b ở nguồn thứ hai thành c thì chạy được. | Dùng danh sách ứng viên cùng phiên bản trong toàn bộ luồng. Giữ kiểm tra chứng từ, mã băm, thời gian và giao dịch riêng. |

### Vì sao lưới cũ đạt nhưng vẫn có lỗi

Lưới cũ kiểm 10.440 cặp CREATE với một ACCEPT cố định. [Lưới mới](../qa/audit_v34_evidence.py#L138) dùng ba CREATE để đồng thời có bản nối, bản sao khuyết chủ và một lần đánh giá khác. Biến thiên trạng thái hoàn tất, điểm, giờ, mã bản ghi và nguồn.

| Kết quả trên 288 cấu hình | Số cấu hình |
|---|---:|
| KG, SQL và tham chiếu thống nhất trạng thái | 272 |
| KG và SQL báo thiếu, tham chiếu báo mâu thuẫn | 6 |
| KG và SQL báo mâu thuẫn, tham chiếu báo thiếu | 10 |

KG và SQL dùng chung một số bước chuẩn hóa và chọn lần đánh giá. Bộ tham chiếu cũng có lỗi như nhóm 1. Cần kiểm cả bất biến nghiệp vụ trên phản ví dụ cụ thể. Nhóm 3 cho thấy ba bộ kiểm có thể đồng ý nhưng vẫn trái quy tắc đã chốt.

## P2 cần chốt trước khi đo hoặc công bố

| Nhóm | Kết quả và hướng xử lý |
|---|---|
| 8. Tập bằng chứng tối thiểu | Khi có cả `score` và `assessment_selection`, [minimal_requests](../src/loan_v33/evidence.py#L65) chỉ trả `assessment_history`. Thêm dòng thiếu lifecycle lại có `original_score`. Tách gợi ý bước kế tiếp khỏi tập đầy đủ, kiểm mỗi tập có thể giải hết các thiếu hụt được tuyên bố. |
| 9. Bảng giá không khớp phạm vi | Khi đã biết giờ, khóa cũ `creation/x` bị bác đối với bản ghi có nguồn. Nếu chưa biết giờ, sau khi mở R, [bảng giá](../src/loan_v34/acquisition.py#L401) bỏ qua mức 5 đã khai và tính mặc định 1 cho khóa mới. Xác thực lại các khóa chờ ngay khi biết phạm vi. |
| 10. Điều kiện Minimax | Hai nguồn có hai bản sao cùng chủ x được [nhận vào mô hình hai offer](../src/loan_v34/acquisition.py#L228). Kiểm số chủ phân biệt và điều kiện mô hình trước phân bổ. |
| 11. Báo cáo cuối còn căn cứ chờ | Tám câu lượt đầu có `initial.pending=true` vẫn cho [báo cáo cuối](../src/loan_v34/study.py#L455). Khi cùng phương án được duyệt ở lượt hai, tám câu đầu vẫn chờ. Cần xử lý cả hai lượt hoặc công bố rõ trạng thái cuối chỉ áp dụng lượt hai. Chưa thấy bằng chứng điểm chính lượt hai sai vì trường này. |
| 12. Bản sao mốc đầu | [Bộ chọn mốc](../src/loan_v34/human.py#L68) loại cả bản sao trùng hoàn toàn, trong khi giao thức ghi chỉ loại các mốc đầu đồng thời khác biệt. Chốt quy tắc đồng nhất và báo số loại riêng. |
| 13. Hai cách xác định lần trả cuối | Có RETURN x trước ACCEPT và thêm RETURN y cùng giờ ACCEPT. [last_return](../src/loan_v34/benchmark.py#L45) giữ x nhưng [fixed_return](../src/loan_v34/acquisition.py#L111) ưu tiên y, chuyển từ giải được sang hết ngân sách. Chốt việc dùng sự kiện cùng giờ ở từng phương pháp trước so sánh. |
| 14. Mẫu số hồ sơ cạnh tranh | Một CREATE trước mốc, một CREATE cùng giờ mốc. [neural_study](../src/loan_v34/benchmark.py#L386) vẫn tính là nhiều offer dù B5 chỉ có một ứng viên hợp thời gian. Đây là phép kiểm tiêu chí nghiên cứu đề xuất. Báo thêm tầng có ít nhất hai ứng viên trước mốc và giữ nguyên mẫu chính đã khóa nếu chưa sửa giao thức. |

**Ghi nhận thêm về hết giờ.** Nếu toàn bộ lượt đầu hết giờ, lượt hai vẫn có thể xem hỗ trợ, đạt 4/4 và không có cơ hội đo mức làm theo gợi ý. Đây là hành vi đã tái hiện trong [ca đối chứng](../qa/audit_v34_human.py#L117). Nên báo riêng hồ sơ chưa có đáp án ban đầu. Không suy diễn người đọc đã sửa quyết định trên những hồ sơ đó.

## Đối chiếu tác động trên dev

[Chương trình rà soát dev](../qa/screen_v34_dev.py) kiểm 125 hồ sơ, 64 hồ sơ có mốc chấp nhận. Trong số này có 5 hồ sơ với ít nhất ba dòng tạo. Không ghi nhận mã dòng tạo lặp ở phần log được xét, dòng tạo thiếu lifecycle, thiếu trường trên mốc, nhiều mốc, nhiều phạm vi nguồn hay đồng thời thiếu điểm và lịch sử đánh giá. Trong D4 dev không thấy CREATE hoặc RETURN cùng giờ ACCEPT. Không có dữ liệu người tham gia thật trong phép kiểm.

Trong 14 hồ sơ nhiều offer đều có ít nhất hai ứng viên B5. B1 đúng 10, quy tắc chỉ chọn khi có đúng một chủ đã trả lại đúng 9, còn B5, B6 và lần trả cuối cùng đúng 14. Không có cặp bất đồng B5 và B6 để kiểm định ưu thế. Cần giữ riêng kết luận về xếp hạng, chất lượng bằng chứng, hiệu quả người duyệt và tuân thủ pháp lý. Không có bằng chứng các phản ví dụ mới làm đổi điểm dev đã lưu. Chưa đo được tần suất ngoài dev.

## Tái hiện

Dùng PowerShell tại thư mục gốc với môi trường và dữ liệu dev như [sổ tay v3.4](BPIC2017_WORKFLOW_V34.md). Bốn tệp `audit_v34_*` dùng hồ sơ giả lập, không yêu cầu chuẩn bị phiếu thật. Lệnh cuối cố ý trả mã 1 trên bản khóa nếu còn phản ví dụ.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lock = "53874ad176126671be20fef75606af8ef30a85ecc83151a4d141c63aac2a0d03"
& $py -X utf8 scripts/run_loan_v34.py preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py qa/dev_loan_v34.py -q -rs --tb=short
& $py -X utf8 -m qa.screen_v34_dev
& $py -X utf8 -m pytest qa/audit_v34_evidence.py qa/audit_v34_acquisition.py qa/audit_v34_human.py qa/audit_v34_workflow.py -q --tb=short --show-capture=no
```

Ưu tiên sửa nhóm 1–3 và 6 trước khi lập gold, nhóm 4–5 và 7 trước khi đánh giá trợ giúp thực tế. Chốt điều kiện mẫu và cách báo các nhóm 8–14 trước khi mở tập riêng. Giữ bản v3.4 để đối chứng. Nghiệm thu lại cả các ca gây lỗi và đối chứng, đối chiếu từng hồ sơ dev và ghi nhận mọi thay đổi mẫu số.
