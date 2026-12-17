# Kiểm thử độc lập sau khóa BPIC2017 v3.3

**Khuyến nghị tạm hoãn thực nghiệm chính thức.** Giữ bản v3.3 làm mốc tái lập kỹ thuật. Cần sửa và kiểm tra lại việc chấm căn cứ, bảo toàn hai lượt đánh giá, xử lý phản chứng và tính bất biến theo thời gian trước khi dùng số liệu để so sánh hiệu quả.

Ba agent kiểm tra độc lập phần chứng cứ, quy trình người duyệt và chọn chứng từ. Lượt kiểm tra tổng hợp tái hiện các phản ví dụ và bổ sung phép thử xếp hạng, dữ liệu dev và tính tái lập. [Bộ kiểm tra mới](../qa/audit_loan_v33_postlock.py) chạy riêng, nằm ngoài bản khóa. Chỉ dùng dữ liệu tự tạo trong thư mục tạm và phần phát triển. Không mở tập dành riêng cho thực nghiệm, không sử dụng nhãn thật của người tham gia.

## Bản kiểm tra và kết quả

| Hạng mục | Đã xác minh |
|---|---|
| Khóa nguồn v3.3 | `452f44c56b8c2310697440ba22bbe69d6f82a74a798292679d409391279b55d4` |
| Preflight | PASS, 64 hồ sơ ghép cặp với v3.2, 40 cặp gốc, 40 cặp xen kẽ, 16 cặp đổi mã, 256 cấu hình. Đối chiếu thành công kết quả dev đã lưu |
| Kiểm thử chuẩn | 356 đạt, một cảnh báo từ pm4py về trình đọc XES |
| ZIP v3.3 | Đúng SHA-256 trong tệp kèm, kiểm khóa và chạy 20/20 ca tích hợp ở thư mục giải nén sạch. 20 ca này cũng có trong 356 ca trên |
| Kiểm tra bổ sung | 22 ca, 2 đối chứng đạt và 20 ca chưa đạt, gộp thành 14 nhóm phát hiện. Ruff đạt |

Bộ mới chủ đích tìm phản ví dụ. 20/22 không phải tỷ lệ lỗi trên hồ sơ nghiệp vụ. Một lỗi có thể xuất hiện ở nhiều ca. Một số tiêu chí đánh giá thiết kế thí nghiệm hoặc chính sách xử lý, cần chốt trước khi sửa. Hai đối chứng đạt là luồng lấy chứng từ thông thường và rà soát dev kèm thử bỏ tín hiệu.

## P1 · Có thể gây dừng xử lý, làm sai kết luận hoặc sai điểm

| Nhóm và số ca chưa đạt | Kết quả tái hiện | Điều kiện nghiệm thu |
|---|---|---|
| 1. Chi phí khi phạm vi thay đổi · 2 | Dòng tạo x chưa có giờ. Mở chứng từ xác nhận giờ sau mốc, dòng bị loại trước khi ghi lịch sử. Cả 5 chế độ đều lỗi `KeyError` với giá thường và `ValueError` với giá riêng. [Nơi cập nhật](../src/loan_v33/acquisition.py#L224) | Chụp chi phí trước khi mở. Giữ lịch sử kể cả khi hành động biến mất khỏi menu. Tính phí đúng một lần và từ chối xác nhận nếu không còn căn cứ. |
| 2. Dừng kiểm tra chéo · 2 | Đã biết chủ x. Thiếu biên nhận R, bản nối B và bản ký S chỉ y. Tự động chuyển duyệt sau một lượt, mở thủ công đủ ba lượt tìm được mâu thuẫn. Khi chính R chỉ y và ngân sách 1, tự động dừng ở 0 lượt. [Bộ lập kế hoạch](../src/loan_v33/acquisition.py#L38) | Tách chi phí xác nhận đầy đủ và chi phí đủ phát hiện xung đột. Không coi một chứng từ vắng mặt là lý do bỏ mọi đường tìm phản chứng. |
| 3. Minimax chịu tác động của tương lai · 1 | Cùng seed `trial`, tiền tố và menu. Chỉ thêm dòng tạo sau mốc làm nhánh B rồi S thiếu chứng từ chuyển thành R rồi C và trả dương. [Cách tạo phân bổ](../src/loan_v33/acquisition.py#L93) | Chỉ dùng quan sát được phép tại mốc khi tạo seed và kiểm điều kiện. Thêm hoặc xóa phần đuôi phải giữ nguyên phân bổ, lịch sử và kết luận. Lỗi xảy ra khi API nhận cả phần đuôi. D4 dev đã cắt tiền tố. |
| 4. Mã chứng từ dùng chung giữa hai nguồn · 1 | Nguồn A có e cho x thiếu điểm, B có e cho y điểm 0. Mở thủ công `creation/e` cho x sinh `CONFLICT` do không rõ nguồn. [Menu](../src/loan_v33/acquisition.py#L31) và [phép gắn tài liệu](../src/loan_v32/acquisition.py#L113) | Dùng mã yêu cầu gồm cả nguồn và phiên bản. Nếu chưa xác định được bản ghi, báo mơ hồ và yêu cầu định danh. |
| 5. Trùng mã mốc chấp nhận · 3 | Hai mốc cùng EventID và giờ nhưng khác nguồn, khác phiên bản hoặc một bản khuyết OfferID. KG báo xung đột chủ, bộ kiểm phiếu bác chính lý do đó. [KG](../src/loan_v3/reasoning.py#L212) và [tham chiếu](../src/loan_v33/study.py#L83) | Xét cùng khóa nguồn cho cả CREATE và ACCEPT. Phân biệt giá trị chưa biết với hai giá trị đã biết trái nhau. |
| 6. Thiếu lifecycle · 1 | Trong 10.440 cấu hình, 687 trường hợp KG và SQL cùng báo mâu thuẫn nhưng bộ kiểm tham chiếu coi là thiếu dữ kiện. [Logic tham chiếu](../src/loan_v33/study.py#L106) và [suy luận](../src/loan_v3/reasoning.py#L269) | Khóa quy tắc với dòng chưa rõ trạng thái hoàn tất. Đề xuất ghi nhận phản chứng tiềm năng, yêu cầu xác minh lifecycle và tránh kết luận chắc chắn từ dòng chưa xác nhận. |
| 7. Chấp nhận trích dẫn thiếu đường nối · 2 | Cùng EventID b. Có một dòng nối b với x, hai dòng trống chủ có điểm 0 và 700, rồi mốc chấp nhận x. Chỉ dẫn hai dòng điểm và mốc làm KG trả thiếu căn cứ khi xét riêng. Bộ chấm vẫn ghi nhận chuyển duyệt đúng 4/4 khi gold dẫn đủ bốn dòng. [Kiểm trích dẫn](../src/loan_v33/study.py#L171) và [so tập con](../src/loan_v33/study.py#L367) | Kiểm tra tính đủ của đúng nhóm trích dẫn, gồm các dòng nối và mốc. Sau đó kiểm phản chứng trên toàn bộ phạm vi. Chỉ công nhận tương đương sau khi cả hai phép kiểm đạt. |
| 8. CSV hai lượt có thể dùng lẫn · 1 | Chép nguyên phiếu trả lời lượt đầu sang lượt hai. Hệ thống chấm đúng 4/4 dù chưa thực hiện lượt hai. [Mẫu phiếu](../src/loan_v33/human.py#L168) và [kiểm tra lượt hai](../src/loan_v33/study.py#L574) | Ràng buộc từng phiếu với mã nghiên cứu, lượt và mã gói riêng được ghim trong manifest. Chấp nhận câu trả lời giống nhau nếu nhập trên đúng mẫu. Kiểm soát này phát hiện nhầm tệp, không xác minh người dùng thực sự đọc gợi ý. |
| 9. Căn cứ ngoài danh sách chưa được kết thúc phân xử · 1 | Hai dòng tạo độc lập cùng chủ và điểm. Người đọc dẫn dòng hợp lệ khác gold. Điền kết quả ở `.pending` và chấm lại sang tệp mới vẫn 4/4 chờ, 0 đúng. [Xuất phiếu](../src/loan_v33/study.py#L469) và [chấm](../src/loan_v33/study.py#L624) | Cần bước nhập quyết định đã ghim mã băm, kiểm đúng người, hồ sơ và nhóm chứng cứ, xuất kết quả cuối riêng và bảo toàn điểm ban đầu. Nếu giữ thiết kế điểm bảo thủ, chỉ công bố đây là điểm tạm. |

### Chi tiết lưới 10.440 cấu hình

Tạo 144 dòng CREATE khả dĩ từ 4 giá trị EventID, 3 OfferID, 3 trạng thái điểm và 4 cấu hình nguồn, giờ, lifecycle. Lấy các cặp có lặp, thêm một ACCEPT cố định chủ x nguồn A phiên bản 1 phút 3. Đối chiếu trạng thái KG, SQL và KG sau khi tạo phiếu. Dùng [bộ kiểm tham chiếu](../src/loan_v33/study.py#L50) để phân loại độc lập, sau đó kiểm lý do thiếu lifecycle với `study.problems` trên các trường hợp lệch.

| KG và SQL | Bộ kiểm tham chiếu | Cấu hình |
|---|---|---:|
| Thiếu căn cứ | Thiếu căn cứ | 7.134 |
| Xung đột | Xung đột | 1.527 |
| Dương | Dương | 546 |
| Bằng 0 | Bằng 0 | 546 |
| Xung đột | Thiếu căn cứ | **687** |

687 cấu hình gồm 492 xung đột chủ và 195 xung đột điểm. Tất cả có dòng thiếu lifecycle. Tỷ lệ này chỉ mô tả lưới giả lập. Hai bộ kiểm KG và SQL cùng cho một đáp án chưa đủ chứng minh đáp án đó đúng theo giao thức người đọc.

## P2 · Cần chốt cách xử lý và đo lường

| Nhóm và số ca chưa đạt | Hiện tượng | Hành động đề xuất |
|---|---|---|
| 10. Bản nối chưa đủ cặp · 1 | B mang giờ trái mốc. B rồi R cho kết luận dương, B rồi S báo mâu thuẫn. [Xử lý bản nối](../src/loan_v32/acquisition.py#L147) | Quy định rõ thời điểm xác thực từng trường. Nếu B chưa đủ thẩm quyền, vẫn hiển thị bất đồng chưa xác minh. |
| 11. Chọn mốc đầu đồng thời · 1 | Hai ACCEPT cùng giờ. Đổi tên EventID p và q làm nhiệm vụ chuyển từ x dương sang y bằng 0. [Chọn mốc](../src/loan_v33/human.py#L67) | Gộp, tách hoặc loại ca đồng hạng theo tiêu chí đã công bố. Báo mẫu số. |
| 12. Phân tầng sai số offer · 1 | Một offer x, dòng tạo b có một bản sao khuyết chủ. Cả 4 hồ sơ bị đưa vào nhóm nhiều offer. [Phân tầng](../src/loan_v33/human.py#L234) | Giải quyết bản sao theo nguồn trước khi đếm. Dành nhóm riêng cho số offer chưa xác định. |
| 13. Mẫu số cho mức độ làm theo gợi ý · 1 | Bốn hồ sơ trả lời ban đầu sai. Hai câu được trả lời lại đều sửa đúng, hai câu hết giờ. Chỉ số hiện tại là 2/4. [Tính tỷ lệ](../src/loan_v33/study.py#L529) | Giữ 2/4 cho toàn bộ cơ hội được giao và báo thêm 2/2 cho câu có lượt hai, kèm số timeout. Không thể suy ra người đọc đã xem lời khuyên ở dòng bỏ trống. |
| 14. Đối chứng theo thời gian phụ thuộc tên ID · 2 | Đổi tên hai RETURN đồng thời làm `last_return` đổi sai thành đúng, `fixed_return` đổi từ hết ngân sách sang giải được. Đổi tên hai CREATE đồng thời làm B1 và latest đổi đúng thành sai. B5/B6 ghi hòa trong ví dụ này. [Sắp xếp](../src/loan_v32/dataset.py#L81) và [đối chứng](../src/loan_v32/benchmark.py#L37) | Thống nhất quy tắc hòa và quyền truy cập dữ liệu. Kiểm cả xếp hạng và lịch sử tra dưới phép đổi tên, kể cả khi khử trùng đã bất biến. |

## Ảnh hưởng quan sát được trên dev

Trong 125 hồ sơ dev không thấy nhiều ACCEPT trong một hồ sơ hoặc sự kiện thiếu giờ. Trong 64 phiếu đủ điều kiện, không thấy trùng giờ hoặc ID trong cùng loại CREATE, RETURN, ACCEPT, cũng không có dòng thiếu lifecycle trong ba loại này. Cả 64 gợi ý đều vượt qua kiểm tra cấu trúc câu trả lời. Chưa có nhãn từ người đọc để ước lượng hiệu quả thực tế.

Thử bỏ tín hiệu trong bộ nhớ trên **14 hồ sơ có nhiều dòng tạo**. Không thay tập chọn, không huấn luyện lại và không ghi đè dự đoán. Mỗi ô là số top-1 đúng trên 14 hồ sơ.

| Quan sát đưa vào xếp hạng | B1 | B5 | B6 | latest | last_return |
|---|---:|---:|---:|---:|---:|
| Truy vấn đã che như giao thức | 10 | 14 | 14 | 10 | 14 |
| Bỏ O_Returned | 10 | 10 | 8 | 10 | 0 đề xuất |
| Xóa trường OfferID ở mọi dòng, giữ EventID | 10 | 10 | 10 | 10 | 0 đề xuất |

Khi bỏ O_Returned, B5 thắng B6 trên 3 hồ sơ, thua 1 và bằng nhau ở 10 hồ sơ. Đây là phép thử độ nhạy sau khi đã xem dev. Mẫu nhỏ và có can thiệp. Chưa có cơ sở khẳng định neural tốt hơn hoặc kém hơn nói chung. Nên đăng ký trước phép thử này trên tập đánh giá độc lập và báo riêng khỏi dữ liệu tự nhiên.

## Điều kiện chạy lại

1. Sửa nhóm P1 trước khi khóa lại. Với Minimax, nếu chưa sửa thì loại chế độ này khỏi mọi kết luận dựa vào luồng có thể nhận sự kiện sau mốc.
2. Chốt quy tắc đồng thời, phân tầng, timeout và giá trị của tài liệu chưa đối chiếu. Dùng kết quả được duyệt để cập nhật tiêu chí P2.
3. Chạy lại cả kiểm thử chuẩn và kiểm tra bổ sung trên phiên bản sửa, xác nhận từng phản ví dụ theo đúng dữ liệu đầu vào. Giữ v3.3 và bộ thử này để tái hiện.

### Tái hiện trên bản hiện tại

Dùng môi trường [v3.3](BPIC2017_WORKFLOW_V33.md) với các đầu ra sample và dev hiện có. Lệnh cuối cố ý trả mã 1 khi phản ví dụ còn tồn tại. Bộ kiểm tra bổ sung dùng các hàm tạo dữ liệu của `tests/test_v33_integration.py`.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lock = "452f44c56b8c2310697440ba22bbe69d6f82a74a798292679d409391279b55d4"
& $py -X utf8 scripts/run_loan_v33.py preflight --lock-sha256 $lock
& $py -X utf8 -m pytest tests qa/test_loan_preflight.py -q -rs --tb=short
& $py -X utf8 -m pytest qa/audit_loan_v33_postlock.py -q -s --tb=short --show-capture=no
```
