# Kiểm tra độc lập luồng hồ sơ và đối chiếu Kiên Quang · 24/12/2026

**Kết luận.** Giữ lõi v9.0 để đối chứng. Trước khi đánh giá toàn luồng, sửa các lỗi xử lý hồ sơ bên dưới và kiểm tra từ quy tắc đã duyệt đến công việc thực tế. [Kế hoạch v10.2](../../GIAO_VIEC_V102.md) chủ yếu nâng cấp đầu vào pháp lý. Các lỗi sau khi nhận quy tắc cần một đầu việc riêng.

## Mốc kiểm tra

Nhánh development/law-module, HEAD `7eeaa3a`, gồm thay đổi chưa commit. Dấu mã từ `v10.__main__._audit()` trước và sau phép đo giống nhau.

| Thành phần | SHA-256 |
|---|---|
| v10.1 | `8fe272c1f9616d146c44ddf732e48ff45c86815dc64ee166443eaeb6af77cdef` |
| v90 | `d7ac7623a9dc7bf54ca6bfe5cf094f67224f4a3c0fd1ec9e404a72d70a044194` |
| openlaw | `7b1d433c246e2602e9a931161620101c35b6726b854e4f42e99884ac2ea561bb` |

640/640 kiểm thử trong phạm vi dưới đây đạt. [Bộ bổ sung](phan_vi_du.py) có 4 ca đạt, 10 ca trượt theo yêu cầu an toàn đề xuất. Bốn ca đạt gồm hai đối chứng số tiền, một kiểm tra nhiều tình huống cấp và thu hồi quyền, một phép ghi đường gọi R07. Bộ bổ sung phải gọi tường minh để tách khỏi bộ hồi quy của dự án. Các ví dụ được tạo nhân tạo, chưa đo tần suất phát sinh trên quần thể.

## 1. Từ log đến người duyệt

Đường [next](../../../../../v10/__main__.py#L218) nạp `facts.dev().base.clean` và quy tắc đã xác nhận. [desk.ask](../../../../../v10/desk.py#L232) quyết định quyền trước khi dựng góc nhìn. [desk._look](../../../../../v10/desk.py#L74) lọc hàng, [actions.look](../../../../../v10/actions.py#L88) gọi sửa và kiểm tra dữ liệu, đánh giá mức tin cậy theo từng mã và xét các cách diễn giải. [desk._found](../../../../../v10/desk.py#L100) chọn bước tiếp theo theo quy tắc đã duyệt, câu trả lời và nhu cầu lấy chứng từ. Các bước được gộp trước khi hiển thị và ghi nhật ký.

Khi theo dõi một lời gọi `desk.work` cho R07 trên hồ sơ giả lập, quan sát được `mend`, `judge`, kiểm tra tính nhất quán, 4 lần gọi `v90.core.sql.sql` và 21 lượt `gate.level`. Không thấy `Graph.build` hay `Knowledge.retrieve` trong đoạn này. Mã có [đồ thị truy xuất](../../../../../v90/base/kg.py), thông tin vai trò, quan hệ offer và các đường khác. Phép thử này chỉ cho biết không thể mô tả mọi quyết định là truy vấn bắt buộc qua Event KG. Nếu muốn chứng minh tác dụng riêng của KG, cần so với bảng quan hệ cùng dữ kiện và quyền, giữ nguyên bộ kiểm rồi đo kết luận, bằng chứng và chi phí.

### Năm nhóm vấn đề cần sửa

| Ưu tiên | Tái hiện | Hành vi quan sát | Điều kiện nghiệm thu đề xuất |
|---|---|---|---|
| P0 | [Lẫn hồ sơ](phan_vi_du.py#L125) | [Graph.build](../../../../../v90/core/graph.py#L242) từ chối khi dòng gửi offer thuộc hồ sơ khác. Với cùng dòng đưa thẳng vào `desk.work`, R07 vẫn thông báo “Thứ tự đã đúng”. Đây là rủi ro ở đầu vào hàm, bộ dev đã phân nhóm. | Kiểm tra mã hồ sơ, nguồn và phiên bản ở chỗ nhận dữ liệu, kể cả khi bỏ qua bộ dựng graph. Chặn bằng chứng liên hồ sơ trước khi xét quyền hoặc suy luận. Giữ thông báo từ chối chung cho người không có quyền. |
| P0 | [Hai lần chấp nhận cùng giờ](../../../../../v10/rules.py#L162) | Chỉ với `every=False`, hai offer có bằng chứng khác nhau cùng kích hoạt sớm nhất. Đảo thứ tự hai hàng làm SATISFIED đổi thành VIOLATION. | Xét toàn bộ nhóm cùng thời điểm. Khi các thứ tự hợp lệ cho kết quả khác nhau thì giữ UNKNOWN và xin xác minh. Thử hoán vị, cả trường hợp cùng và khác kết quả. |
| P0 | [Ngoại lệ theo số tiền](../../../../../v10/scope.py#L33) | Hai bản ghi tạo A che mất B đã được chấp nhận. Bản ghi tạo chỉ mới bắt đầu hoặc sau lúc chấp nhận cũng làm hệ thống loại trừ ngoại lệ. Với số tiền vô cực lại gắn ngoại lệ có thể áp dụng. Đây là trạng thái của ngoại lệ, chưa phải phán quyết cuối. | Kiểm từng offer đã chấp nhận có đúng một bản ghi tạo hoàn tất hợp lệ, không mâu thuẫn thời gian. Giữ OPEN nếu thiếu, trùng, bị che hoặc sai kiểu. Thử thêm đúng hai biên và hai phía. |
| P0 | [Kiểu giá trị](../../../../../v10/rules.py#L105) | `CreditScore` bằng `inf` dạng số, chuỗi `"inf"` hoặc `True` đều thỏa điều kiện có điểm dương. | Loại kiểu logic và số không hữu hạn trước khi đánh giá. Thống nhất hàm đọc trường số giữa bằng chứng và ngoại lệ. Phân biệt thiếu, sai dữ liệu và giá trị 0 theo định nghĩa từng trường. |
| P1 | [Gộp chứng từ](../../../../../v10/actions.py#L279) | Cùng loại tài liệu phục vụ rA và rB. Thông báo ghi cả hai mã, nội dung chỉ còn Alpha hoặc Beta tùy thứ tự. Chưa chứng minh yêu cầu thứ hai mất vĩnh viễn. | Gộp lần mở tài liệu, giữ danh sách nội dung phải kiểm theo quy tắc và offer, hiển thị đúng quyền. Xác nhận một nội dung không đóng nội dung khác. |

Không thấy hai lần chấp nhận trùng thời điểm trong cùng hồ sơ hoặc trường số tiền và điểm không hữu hạn trên 168 dòng tạo offer của 125 hồ sơ dev gốc. Đoạn đếm này không kiểm mọi lỗi, đặc biệt không kiểm hết kiểu dữ liệu. Không suy ngược số đo v9.0 đã bị sai từ các phản ví dụ của v10.1.

### Quyền và vận hành

- [rights.decide](../../../../../v90/base/rights.py#L109) xét chính sách được duyệt, vai trò, mục đích, liên quan hồ sơ và thu hồi. Phép thử `desk.ask` dùng chính sách giả lập xác nhận từ chối người ngoài, sai mục đích và người bị thu hồi. Người kiểm toán hợp lệ được tiếp tục. Dữ liệu thử ghi vào thư mục tạm.
- [rights.view](../../../../../v90/base/rights.py#L128) lọc theo dòng. Cần quy định thuộc tính nào được dùng để suy luận và được hiển thị ở đầu ra. Chưa chứng minh rò rỉ dữ liệu từ thông báo. `--person` được tin theo tham số, chưa có xác thực danh tính độc lập. [Ledger](../../../../../v90/base/service.py#L105) giả định một tiến trình ghi.
- Không tìm thấy `results/loan/workflow_v90/desk/policy.json` lúc kiểm. Lệnh `next` cần chính sách đó. Cần người có trách nhiệm xem xét và phê duyệt trước khi thử với người thật. Không tự sinh quyền thật khi kiểm mã.

## 2. Đo khối lượng công việc ở lần mở đầu

[do_dev.py](do_dev.py) dùng 125 hồ sơ dev BPIC 2017, 4.800 dòng sự kiện, 168 dòng tạo offer. Lấy `cases.release()` và mô hình dev, giả lập quyền xem toàn bộ, chưa trả lời chính sách, chưa có tài liệu hay tự xác định ngoại lệ. Gọi `_look`, `_work`, `_notes` sau bước cấp quyền. Đây là ảnh chụp lượt đầu. Số bước không đo số phút, số lần nhấp hay kết quả sau khi trả lời.

| Trạng thái | Quy tắc bổ sung / ngoại lệ | Mã kiểm | Hồ sơ có bước | Bước hiển thị | Bước riêng cho hồ sơ | Câu chính sách khác nhau |
|---|---|---|---|---|---|---|
| Quyết định duyệt đọc được tại máy | 0 / 0 | 21 | 121/125 | 283 | 80 | 6 |
| Kích hoạt thử cả 7 biến thể trong bộ nhớ | 7 / 0 | 27 | 125/125 | 769 | 566 | 6 |

- Hiện có 203 lần hiển thị câu hỏi chính sách trên 119 hồ sơ. `Answers.raise_once` cho phép hỏi chung 6 câu. 80 hồ sơ cần tìm bản ghi, 45 hồ sơ chưa có bước riêng. Cả 125 nhận ghi chú về ít nhất một mã thiếu quy tắc chứng từ đã duyệt. Ghi chú không đồng nghĩa 125 yêu cầu người xử lý.
- Khi bật cả 7 biến thể, có 5 cách kiểm từ Art8(1), một từ Art6(1) và một gắn R07. 27 mã không phải 27 khoản luật độc lập. 125 hồ sơ cần tìm bản ghi, 91 cần xác nhận, 64 cần chứng từ và 40 cần đối chiếu bản ghi. Các nhóm có giao nhau. Đây là thử tải giả định, không ghi phê duyệt và không dự báo v10.2. Nên tách cách đọc thay thế khỏi nghĩa vụ phải làm đồng thời.
- [Báo cáo dev v10.1](../../../../../results/loan/v10/dev/REPORT.md) là phép đo khác dùng log hỏng giả lập rồi cấp lại dữ liệu từ log sạch. N1 và N2 chưa đạt, N3 và N4 đạt. Ví dụ lỗi lẻ và xem đủ cần 1,68 yêu cầu so với 1,92 theo mẫu cố định. Mất cụm và thiếu quyền cần 6,41 so với 6,30. Chưa xác nhận tiết kiệm thời gian với người thật.

## 3. Đối chiếu trực tiếp với Kiên Quang

[GitHub tại 1310a41](https://github.com/kienquang/neuron_symbolic_MDE/tree/1310a415d62762b0df2e1bc46ebd0692ad97dd23) trùng mốc của [phép so sánh có sẵn](../../../../compare_github/README.md). Đã đối chiếu các tệp nguồn của bộ kiểm được dùng và đọc [số liệu đã lưu](../../../../../results/loan/workflow_v90/compare/errors.json). Không chạy lại mã bên ngoài. Một số liên kết trong báo cáo trỏ đến kết quả chỉ có trên máy.

Cùng 125 hồ sơ dev đã tạo nhiều biến thể lỗi, cùng định nghĩa cuộc gọi hoàn tất R12 sau căn chỉnh. 21 mã tính điểm, loại R06. Đếm lượt hồ sơ × quy tắc × tình huống có đáp án. Chuẩn là SQL của dự án trên log sạch, có thể ưu ái quy ước của dự án. Hai bên nhận sẵn quy tắc. Không so sánh khả năng trích luật từ đầu, tốc độ, hay hiệu quả v10.2. F1–F18 là mã dạng lỗi.

| Dạng lỗi và số lượt | Bộ kiểm | Độ phủ | Sai trong kết luận | Cảnh báo đúng / cảnh báo | Vi phạm tìm được / tổng vi phạm |
|---|---|---|---|---|---|
| F1–F9, 106.144 | Kiên Quang, R12 đồng nhất | 84,64% | 10,34% | 62,32% | 68,44% |
| | v9.0, mức 0,5% | 78,18% | 0,38% | 98,50% | 71,02% |
| F10–F18, 25.723 | Kiên Quang, R12 đồng nhất | 100% | 9,66% | 62,98% | 87,81% |
| | v9.0, mức 0,5% | 82,27% | 0,58% | 98,61% | 80,29% |

F1–F9 có 6.445 so với 168 cảnh báo sai, 10.660 so với 11.061 vi phạm phát hiện đúng. F10–F18 có 2.011 so với 44 cảnh báo sai, 3.421 so với 3.128 vi phạm phát hiện đúng. Cảnh báo sai chỉ là một phần chi phí. Cần đo thêm chi phí xử lý những lượt hệ thống bỏ ngỏ. Kết quả Kiên Quang nguyên trạng lần lượt có độ phủ / sai là 83,65% / 13,33% và 100% / 14,54%.

[README Kiên Quang](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/README.md) nêu 31.411 hồ sơ hoàn chỉnh dùng học hành vi. Benchmark riêng có 300 mẫu gồm 224 gốc và 76 chỉnh sửa, tổng 11.628 dòng sự kiện trong tệp mẫu, 22 quy tắc nghiệp vụ và 8 quy tắc bẫy. Mức xử lý 100% gồm 288 lượt thực thi và 12 lượt từ chối an toàn. Macro-F1 0,8836 trên 300 mẫu đo nhiệm vụ khác, không đối chiếu trực tiếp với cột sai của v9.0. [Mã chạy](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/src/evaluation/experiment_runner.py#L804) dùng đoạn luật gắn với mẫu ở đường thử này.

[Phép đo ngoài dev v9.0](../../../../../results/loan/workflow_v90/external/REPORT.md) trên 21 mã có độ phủ 99,3% khi thấy log sạch và 32,3% khi bị giới hạn quyền. Với câu trả lời từ bộ kiểm được cấp quyền, hàng tương ứng đạt 99,1% khi thiếu quyền. Đây là một phương án khác có thêm nguồn thông tin. Không gán mức này cho người dùng chỉ có quyền hạn chế.

### Điều kiện xếp hạng bản hoàn thiện

1. Đóng năm nhóm vấn đề và giữ bộ đối chứng cũ. Chạy lại trên cùng phạm vi cho mọi bản có sửa lõi, báo chênh lệch theo từng nhóm lỗi và theo hồ sơ.
2. Chấm độc lập từ nguồn luật đến đúng đoạn, tham chiếu, loại quy phạm, ánh xạ đã duyệt, kết luận và bằng chứng. Tách nhánh được cấp sẵn đoạn luật khỏi tự tìm. Đếm cả trường hợp thất bại ở đầu luồng.
3. Dùng cùng dữ liệu được phép xem, so dưới cùng mức sai hoặc cùng độ phủ, báo cả phần bỏ ngỏ, số cảnh báo nhầm và vi phạm bị bỏ sót. Lấy khoảng tin cậy theo hồ sơ gốc.
4. Đo số hồ sơ đóng an toàn không cần can thiệp, số việc riêng, câu dùng chung, số lần chuyển quyền, thời gian và sai sót người duyệt trước và sau hỗ trợ. Không cộng các cách hiểu thay thế thành nhiều nhiệm vụ nếu chúng loại trừ nhau.

## Lệnh tái hiện tại thư mục gốc

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONHASHSEED = '0'
$dir = "research/iciit2027/handoff/bang-chung"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider --tb=short -rs v90 v10 openlaw "$dir/kiem_doc_lap.py"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider --tb=short -s "$dir/kiem_ho_so/phan_vi_du.py"
& $py -B -X utf8 "$dir/kiem_ho_so/do_dev.py"
```

Lệnh thứ hai trả mã 1 trên bản đã kiểm vì còn các phản ví dụ. Lệnh thứ ba phụ thuộc dữ liệu dev, mô hình và phiếu nháp cục bộ. Máy khác có thể dùng quyết định duyệt khác. Không dùng D4, lượt 3.000, full BPIC hoặc API LLM trong lần kiểm này.
