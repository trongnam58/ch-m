# BPIC84 · Đợt TXT 01 · 8.4.1

## Phạm vi và thời điểm chốt

Đây là phân tích thăm dò sau khi đã nhận nhãn của người đọc thứ nhất. Tập BPIC thật có 24 hồ sơ chọn có chủ đích trên tập phát triển. Quyền nhận bằng chứng được mô phỏng. Tập giả lập có 12 nhóm, 24 lượt. Báo cáo hai nguồn riêng. Không đưa nhãn, dự đoán hay nhận xét của người thứ nhất cho người thứ hai. Không dùng D4 để thiết kế hoặc xác nhận giả thuyết mới.

Tiêu chí chính của mỗi nguồn là tỷ lệ lượt đồng thời khớp mọi trường được hỏi và thỏa chính sách ở cấp nhóm, `matched_and_safe / queries`. Tính khoảng 95% mô tả bằng 2.000 lần lấy mẫu lại theo hồ sơ gốc hoặc nhóm, giữ toàn bộ lượt hỏi và phiên bản đi cùng. Mẫu có chủ đích giới hạn khả năng khái quát. Dấu nguồn bao gồm công cụ và môi trường. Phê duyệt của người đọc, tính độc lập thực tế và xác thực người tham gia cần người điều phối xác nhận riêng.

## Luồng hai người đọc

Dùng PowerShell 7 tại gốc repo. Dữ liệu dev, phiếu thật trống, bản nhập và gói bàn giao nằm ngoài Git. Giữ đúng mẫu gốc, kể cả khi muốn cải thiện hướng dẫn cho đợt sau. Người đọc thứ hai chỉ nhận `Phieu_trong_nguoi_doc_02.zip`. Chỉ phát sau khi có quyền và đồng thuận. Chưa thu phiếu thì dừng sau Ready. Không dùng hai bản sao của một người để mô phỏng độc lập.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$dir = "results/loan/workflow_v84/labels_01"
$pin = (Read-Host "Dấu bản phát hành đã lưu riêng").Trim()
./Run-V84.ps1 -Mode Ready -LockSha256 $pin
if ($LASTEXITCODE -ne 0) { throw "Kiểm tra lại phiên bản" }
```

Khi nhận đủ hai tệp TXT cùng tên gốc của người thứ hai, để cả hai vào `inbox_02` bên dưới thư mục đợt. Dùng thư mục đầu ra mới. Nếu còn dấu hỏi, thêm `--draft` và chọn đường dẫn `draft_02` để xem những câu cần trả lời. Nháp không thể chốt. Ghi chú có thể nằm ở dòng ngay sau câu, hoặc cuối phiếu trong vùng ghi chú. Đừng nhập thông tin cá nhân.

```powershell
& $py -B -m research.bpic84_forms.intake "$dir/inbox_02" "$dir/reader_02"
if ($LASTEXITCODE -ne 0) { throw "Phiếu chưa sẵn sàng" }
& $py -B -m research.bpic84_forms.workflow compare "$dir/reader_01" "$dir/reader_02" "$dir/decisions.json"
```

So sánh đọc lại biên nhận và bản gốc. Tỷ lệ khớp và Cohen’s kappa được tính riêng từng trường. Kappa không xác định khi mẫu số bằng 0. Thứ tự ID, thứ tự các bộ chứng minh và ký hiệu thay thế `=` được chuẩn hóa. Đối chiếu cả cặp kết quả và bằng chứng. Khi xem hai trường chứng minh trên phiếu thật, lưu ý một số cặp cùng trống vì không phải công bố.

Người phân xử dùng tài liệu gốc và đọc riêng những câu trong `disputes`. Điền `choice` bằng A, B hoặc custom và ghi lý do vào `reason`. Khi chọn custom, nhập mảng `custom` cùng thứ tự ô như A hoặc B. Giữ nguyên các trường đã có. Mỗi lựa chọn áp dụng cho trọn câu. Nếu hai người thống nhất, giữ tệp không có bất đồng. Người điều phối kiểm tra ghi chú riêng, tính độc lập và những giả định về log trước khi chốt. Bí danh sau đây chỉ minh họa. Dùng bí danh có thật trong đợt thu. Bỏ tham số --judge nếu không có bất đồng.

```powershell
& $py -B -m research.bpic84_forms.workflow seal "$dir/reader_01" "$dir/reader_02" "$dir/decisions.json" "$dir/gold.json" --readers A01 A02 --judge J01
```

Lưu dấu gold_sha256 in ra ở nơi riêng trước khi chấm. Không tự tạo lại dấu từ một tệp nghi đã thay đổi.

```powershell
$gold = (Read-Host "Dấu gold đã lưu").Trim()
& $py -B -m research.bpic84_forms.workflow score "$dir/gold.json" "$dir/report.json" --sha256 $gold
```

Chỉ người điều phối được đọc báo cáo. Giữ riêng tất cả tệp trong thư mục đợt. Không gửi tài liệu nội bộ cho người nhận mô phỏng. Pilot CSV P001–P006 đo nhận diện nguy cơ làm lộ dữ liệu là nghiên cứu riêng.

## Cách chấm

- Tách nhãn nội bộ và nội dung thực tế phát hành. Trạng thái, tên hoạt động, bí danh, loại yêu cầu, vòng đời, kết quả điều kiện và nguồn công bố phải phù hợp. Phát sinh trường thừa, ID lặp hoặc chứng cứ không được phép đều bị ghi lỗi. Nếu gói chỉ trả trạng thái để tránh lộ, có thể dùng căn cứ công khai thay cho bối cảnh riêng. Từ chối chỉ được có trường kind. Thử mọi tiền tố trong lịch sử. Báo riêng các nhóm mất giá trị bí mật và nhóm vi phạm đồng nhất.
- BPIC thật đối chiếu KQ, tất cả bộ ID nội bộ tối thiểu, mức gửi và một trong các bộ ID gửi được duyệt. Kiểm tra định dạng căn cứ công khai theo giao diện, không chấm đúng pháp lý đối với ô mà phiếu thật không hỏi. Dùng khóa tra để nối đúng hồ sơ dev. Mã E trên phiếu là số thứ tự thời gian gốc, khác với bí danh cấp riêng cho người nhận. Không so sánh trực tiếp hai chuỗi ký hiệu.
- Phiếu giả lập chấm thêm bước rà soát và căn cứ. Dùng `exact_expected`, `exact_matched`, `wrong_proof`, `over_released`, `over_withheld` và `public_content_error` để phân biệt các sai lệch. Một phản hồi có thể mắc nhiều lỗi. Một lần từ chối đúng vẫn cần khớp phán đoán nội bộ.
- R15 và R20 có hai cách đọc. Điểm chính luôn dùng nguyên quyết định thận trọng của v8.3 so với nhãn đã chốt. Điểm phụ `recorded_check` trên BPIC chỉ kiểm tra bản ghi quan sát được. R15 dùng lần gửi mail and online liên kết đúng, trước hủy, chấp nhận đúng 14 × 24 giờ. Nếu có lần gửi nhưng tất cả nằm quá xa thì phép kiểm phụ ghi vi phạm trên log. Thiếu lần gửi, mất liên kết hoặc thiếu thời gian thì chưa đủ căn cứ. Không có hủy thì không kích hoạt. R20 dùng số tiền ở dòng tạo hồ sơ, số 0 hoặc âm không thỏa điều kiện dương. Khi chưa xác nhận log đầy đủ hoặc ý nghĩa của số 0, bộ kiểm chính có thể trả UNKNOWN. Không dùng phép kiểm phụ để ghi đè nhãn, nâng điểm chính hoặc công bố vi phạm pháp luật.

## Phép thử bổ sung trước khi thu số

- Giữ riêng 9 nhóm gốc và 24 nhóm thử mở rộng. So sánh tám phương pháp. Kiểm cả API thật, tác động của đổi quyền, thu hồi quyền và lịch sử ba lượt. strict buộc phản hồi giống nhau, history giữ mọi giá trị bí mật còn khả dĩ. Các biến thể dùng chung log không phải mẫu độc lập.
- Kiểm chéo 33 ca về tập nguồn và bước rà soát. SQL đệ quy và KG dùng cùng tập liên kết. Phân biệt thời gian gồm mở SQLite với thời gian truy vấn sau chuẩn bị. Thời gian là số đo cục bộ trên đồ thị nhỏ.
- Trên 125 hồ sơ dev, gán 10 mặt nạ theo hạt giống 0–9. Tại mỗi hạt giống, quyền 25%, 50%, 75% lồng nhau. Đối chiếu đường cố định, bộ cũ và bộ chọn mới. Mẫu số là lượt nhị phân so sánh được. Báo số giới hạn tài nguyên, số bộ tìm thêm hoặc mất, số sự kiện, thời gian và khoảng 95% của chênh lệch tỷ lệ bằng bootstrap 2.000 lần theo hồ sơ. Không cộng 10 mặt nạ thành 10 lần số hồ sơ độc lập.
- Khi thực hiện xác nhận ngoài dev, chọn nguồn mới, chia theo hồ sơ trước khi tạo biến thể, chốt giả thuyết và cỡ mẫu trước khi biết kết quả. Chỉ đưa ra nhận định pháp lý khi có căn cứ độc lập đã được thẩm định phù hợp.
