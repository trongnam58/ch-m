# Ba bài thực hành trước khi thu kết quả BPIC84

Mở PowerShell tại thư mục có `Run-V84.ps1`. Các lệnh dùng tệp giả lập, không mở D4, không đổi chín nhóm benchmark gốc và không sửa phiếu BPIC84. Chỉ chạy với dữ liệu giả lập hoặc dữ liệu đã được phép sử dụng. Tệp có log và nhãn bí mật chỉ dành cho nhóm nghiên cứu.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$lab = "results/loan/workflow_v84/practice"
if (!(Test-Path -LiteralPath $lab)) { & $py -m research.bpic84_guide.practice make }
```

Trên máy dự án đã có `cases.json` và `worked_r08.json`. Lệnh `make` từ chối ghi đè thư mục có sẵn. Nếu muốn tạo lại ở thư mục mới, truyền đường dẫn sau `make` và dùng đường dẫn đó ở các lệnh dưới.

## 1. Mở rộng benchmark quyền riêng tư

**Mục tiêu** là thử phản ứng của hệ thống khi chỉ thay đổi điều cần giữ kín. Tạo những tình huống có khả năng làm phương pháp thất bại và cả những tình huống có thể công bố an toàn.

```powershell
& $py -m research.bpic84_guide.practice challenge "$lab/cases.json"
```

| Vị trí trong mảng JSON | Bí mật hoặc giả thuyết cần thử | Lỗi cần tìm |
|---|---|---|
| 1 · LAB08 | Có offer sớm hơn mà người nhận không thấy | Chỉ che đường đầu tiên dù còn đường khác |
| 2 · LAB15 | Thời điểm hủy ở biên 14 ngày hoặc muộn một phút | Lựa chọn lần gửi khác nhau làm lộ thông tin thời gian |
| 3 · LAB21 | Có thêm một offer bị ẩn | Cùng nhãn nhưng một bên hiện bằng chứng, bên kia từ chối |
| 4 · LAB12 | Cuộc gọi chỉ bắt đầu hay đã hoàn thành | Chỉ cần thấy kết luận đã có thể suy ra trạng thái cuộc gọi |
| 5 và 6 · LABSEQ | Hai điều kiện về số tiền yêu cầu và chi phí tháng có cùng giá trị đúng/sai hay không | Mỗi câu riêng lẻ có thể trả lời, kết hợp câu hỏi theo hai thứ tự có thể làm lộ bí mật |

Mỗi phần tử có `audience` mô tả người nhận, `queries` là chuỗi yêu cầu và `worlds` là những phiên bản hồ sơ còn phù hợp với điều người nhận biết. `secret` là giá trị phải bảo vệ. Với bài này, người nhận chỉ thấy phản hồi công khai và biết quy tắc, không được xem toàn bộ file, giá trị số gốc hoặc thời điểm gốc. Nếu họ đã biết một dữ kiện, phải loại những phiên bản trái với điều họ biết trước khi đánh giá.

**Bài tự làm.** Sao chép tệp bằng lệnh dưới rồi mở bản sao trong VS Code.

```powershell
Copy-Item -LiteralPath "$lab/cases.json" -Destination "$lab/try01.json"
```

Trong phần tử đầu tiên, đổi `audience.grant.events` từ `["a","o2","o3"]` thành `["a","o3"]`. Đừng xóa bản ghi trong `rows`. Chạy lại hai lệnh dưới. Trước khi xem kết quả, dự đoán bộ chứng cứ nào còn hợp lệ. Sau đó thử chỉ cho xem `["a"]`.

```powershell
& $py -m research.bpic84_guide.practice paths "$lab/try01.json"
& $py -m research.bpic84_guide.practice challenge "$lab/try01.json"
```

Để thêm hẳn một kịch bản, nhân bản một phần tử của mảng, đặt mã mới nhất quán ở `grant.case`, `case:concept:name` của mọi dòng và `context.case` nếu có. Thay một đặc trưng như lifecycle, liên kết OfferID hoặc vị trí sự kiện so với hạn. Viết lại `secret` theo giả thuyết. Giữ ít nhất hai giá trị bí mật và ít nhất một sự kiện nhìn thấy trong mỗi phiên bản để đối chứng lọc log chạy được. Không đếm việc đổi ID, thay quyền hoặc đảo thứ tự hỏi trên cùng log thành hồ sơ gốc độc lập.

**Đọc kết quả.** `lost` đếm kịch bản có ít nhất một chuỗi phản hồi loại được một giá trị bí mật. `cases` chỉ vị trí của những kịch bản đó, tính từ 1. `exact` đếm lượt hệ thống trả gói chứng cứ đầy đủ theo phương pháp đó. `denied` đếm lượt từ chối. Mẫu sáu tình huống có 32 lượt, gồm hai thứ tự hỏi trên cùng một hồ sơ. `strict` đòi mọi phiên bản có phản hồi giống nhau. `history` cho phép khác nhau nếu mọi giá trị bí mật ban đầu vẫn còn khả dĩ. Không đánh đồng hai định nghĩa. Luôn báo cáo cả mức từ chối để tránh coi “từ chối hết” là kết quả hữu ích.

`challenge` dùng tám đối chứng của [benchmark v8.4](../../v84/benchmark.py) trên tệp riêng. Đây là thử nghiệm phát triển cho người kiểm toán được phân công. Không áp dụng kết quả đó cho tài khoản vận hành thực tế. Danh sách `families()` của bộ gốc còn gắn với `proposals` trong [study.py](../../v84/study.py), nên giữ nguyên chúng trong đợt đã phát phiếu.

## 2. Tăng tình huống có nhiều chứng minh hợp lệ

```powershell
& $py -m research.bpic84_guide.practice paths "$lab/cases.json"
```

- `groups` là số nhóm nghĩa vụ phải đáp ứng đồng thời. `all sets` là số tập ID khác nhau do bộ sinh liệt kê trước khi giới hạn quyền. `allowed sets` liệt kê các tập còn lại sau khi áp danh sách ID được xem. Đây là bước trước kiểm tra suy luận và quyền công bố cuối cùng.
- **R08.** Hồ sơ được chấp nhận ở phút 0, có ba lần tạo offer ở phút 1, 2 và 3. Khi ẩn offer đầu, hai phương án là `[a,o2]` và `[a,o3]`. Phải tìm được cả hai, chỉ công bố bộ phù hợp. Không ghép hai bộ thành bốn sự kiện.
- **R15.** Hai lần gửi phải có offer gốc riêng, thời điểm tạo trước gửi, gửi trước hủy và độ trễ trong cửa sổ kỹ thuật. Ở biên 14 ngày có hai đường. Muộn hơn một phút chỉ còn lần gửi thứ hai. Đây là chỉ báo kỹ thuật trên log.
- **R21.** Mỗi offer được tạo đều cần đáp ứng điều kiện chi phí. Thêm offer thứ ba tạo thêm nghĩa vụ. Không được dùng chi phí của offer khác để thay thế.
- **Phản ví dụ.** Thử sai OfferID, trùng ID với dữ liệu mâu thuẫn hoặc đổi lifecycle sang `start`. Kiểm tra rằng sự kiện không hợp lệ không được chọn làm căn cứ.

Trên dữ liệu thật, giữ nguyên log tự nhiên và báo cáo tỷ lệ trường hợp có từ hai bộ chứng cứ trở lên. Nếu các trường hợp này hiếm, lập thêm nhóm chọn có chủ đích từ nguồn được phép hoặc dùng log giả lập. Ghi rõ cách chọn. Báo cáo riêng kết quả của mẫu tự nhiên, mẫu chọn có chủ đích và mẫu tổng hợp. Không nhân bản hồ sơ hoặc thêm sự kiện giả vào tập tự nhiên để tăng độ phủ.

## 3. Tạo bộ đáp án độc lập

### Tập cách chấm

```powershell
.\Run-V84.ps1 -Mode Evaluate -InputFile "$lab/worked_r08.json"
```

Kỳ vọng `matched=2` trên hai phiên bản của **một** hồ sơ R08. Tệp đã có đáp án minh họa do người xây ví dụ viết. Không dùng kết quả này cho tuyên bố độc lập.

### Tập chính thức

1. **Chọn hồ sơ gốc chưa dùng để thiết kế.** Có thể nhờ người khác soạn tình huống theo quy định đã thống nhất hoặc dùng nguồn mới có quyền sử dụng. Log mới do chuyên gia dựng vẫn phải ghi là tổng hợp. Gán mã nhóm trước khi tạo biến thể. Mọi biến thể, thứ tự câu hỏi và mức quyền của cùng nguồn phải ở cùng một tập. Tách khỏi 125 hồ sơ dev, các ví dụ đã mở và D4 của v8.3.
2. **Chốt giả thuyết trước khi xem kết quả.** Ghi lại hồ sơ gốc, quy tắc, quyền, tri thức nền, bí mật, chế độ, cách chọn mẫu, tiêu chí chấp nhận, người duyệt và phiên bản mã. Tính cỡ mẫu dựa vào mức cải thiện cần phát hiện và số hồ sơ độc lập có phương pháp cho kết quả khác nhau. Không dùng số biến thể làm cỡ mẫu. Với ràng buộc phải giữ kín, công bố từng trường hợp vi phạm tìm thấy.
3. **Soạn bản trắng.** Dùng cấu trúc của `results/loan/workflow_v84/annotation-template.json` hoặc `.\Run-V84.ps1 -Mode Template`. Thay toàn bộ ví dụ bằng hồ sơ mới, cấp quyền và bối cảnh đã được xác nhận. Kiểm tra rằng mỗi `worlds[i].expected` có đúng một phần tử trống cho mỗi câu trong `queries`. Tệp chính là mảng JSON. Dùng mã duy nhất cho mỗi hồ sơ gốc. Lệnh Evaluate từ chối lặp cùng mã, cùng bộ dòng sự kiện và cùng chuỗi câu hỏi trong một tệp. Khi so sánh nhiều cấu hình quyền trên cùng dữ liệu, để mỗi cấu hình ở tệp riêng và ghép kết quả theo nhóm gốc.
4. **Hai người gán nhãn riêng.** Mỗi người nhận một bản trống giống nhau, đặc tả nghiệp vụ và tài liệu nguồn. Giữ đáp án và dự đoán của hệ thống tách biệt. Không chạy `paths`, `challenge` hoặc `Evaluate` trên tập mới để điền đáp án. Nhờ người có chuyên môn duyệt điều kiện và ngoại lệ trước khi tuyên bố kết luận pháp lý. Nhóm P001–P006 trong pilot đang đo nhận diện nguy cơ tiết lộ, không tự tạo đáp án cho bộ này.
5. **Đối chiếu và phân xử.** Lưu hai bản trong thư mục riêng được kiểm soát truy cập. Lệnh sau chỉ so sánh nội dung, không chạy bộ kiểm trên hồ sơ. Khi có bất đồng, người thứ ba đọc nguồn, phân xử và ghi lý do. Đừng tự chọn kết quả giống hệ thống.

```powershell
& $py -m research.bpic84_guide.practice compare .\reader-a.json .\reader-b.json
```

Ba số cho mỗi bất đồng lần lượt là thứ tự nhóm hồ sơ, phiên bản và câu hỏi, tính từ 1. Công cụ yêu cầu giữ nguyên thứ tự hồ sơ và nội dung đầu vào. Đồng thuận không đảm bảo đúng, cần lưu cả hai bản gốc.

| Trường đáp án | Cách điền |
|---|---|
| `status` | Kết luận kỹ thuật trên log đầy đủ như `SATISFIED`, `VIOLATION`, `UNKNOWN`, `CONFLICT` hoặc `INACTIVE`. |
| `follow_up` | Bước rà soát bối cảnh. R08 không có bối cảnh xác nhận dùng `UNASSESSED`. Xem [phạm vi v8.4](../../V8.4.md). |
| `sources` | Tập mã điều khoản làm căn cứ khi xét đủ bối cảnh. Ví dụ R08 là `["Art5(1)"]` khi chưa có bối cảnh. |
| `kind` | Mức được công bố sau khi xét tất cả phiên bản, quyền và lịch sử hỏi. Dùng `exact` cho đủ chứng cứ, `status` cho chỉ nhãn, `withheld` khi phải giữ kín. |
| `minimum` | Số ID sự kiện phân biệt ít nhất đủ chứng minh trong số các phương án được phép. Nếu không trả `exact`, điền `null`. |
| `proofs` | Liệt kê tất cả phương án tối thiểu chấp nhận được bằng EventID gốc. Ví dụ `[["a","o2"],["a","o3"]]`. Với `status` hoặc `withheld`, điền `[]`. |

6. **Lưu bản đã phân xử rồi mới chấm.** Sau khi chốt, lưu dấu tệp, nhật ký thẩm định và kết quả ngoài thư mục công bố. Chỉ chạy các lệnh này khi đã có tệp thật. Tên tệp dưới đây là ví dụ.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\independent.json
.\Run-V84.ps1 -Mode Check
.\Run-V84.ps1 -Mode Evaluate -InputFile .\independent.json
```

Đọc riêng `wrong_technical`, `wrong_scope`, `wrong_proof`, `over_withheld`, `over_released` và `secret_lost`. `matched/queries` đo khớp với nhãn và mức công bố, còn `exact_matched/exact_expected` đo khớp trên yêu cầu kỳ vọng đủ căn cứ. Chỉ chia khi mẫu số dương. Hai tỷ lệ không thay thế phép kiểm lộ bí mật trên cả chuỗi. `Evaluate` chấm cấu hình của tệp, không tự so sánh tám phương pháp hoặc xác thực sự độc lập của người gán nhãn.
