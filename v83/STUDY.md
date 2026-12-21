# BPIC83 · Thử nghiệm hỗ trợ người duyệt

Mục tiêu là đo khả năng sử dụng gợi ý về các dòng bằng chứng. Thử nghiệm này chạy riêng trên dev và bốn hồ sơ mô phỏng. D4 không tham gia. Không cần kết quả người duyệt để chạy thí nghiệm kỹ thuật. Các nhãn chỉ đánh giá chỉ báo trên phần nhật ký được xem.

## Thiết kế

- Cùng một giao diện, quy ước đọc, sự kiện, câu hỏi và đồng hồ. Nhánh `log` chỉ có nhật ký và hướng dẫn. Nhánh `assisted` hiển thị thêm các dòng gợi ý do KG và bộ kiểm ký hiệu truy xuất, kèm số dòng. Không gợi ý đáp án, hành động hoặc nguồn. Gợi ý có thể sai. Người làm bài thấy khi nào có gợi ý nên không thể làm mù hoàn toàn. Hai người đọc lập đáp án và người phân xử không thấy gợi ý, nhánh hay nhận định của người khác.
- Mỗi người thử làm 16 nhiệm vụ dev trên 16 hồ sơ khác nhau. Mỗi quy tắc R05, R07, R09, R12, R15, R16, R17, R21 có một hồ sơ có một offer và một hồ sơ có nhiều offer. Cách chọn theo sự kiện kích hoạt và số offer giữ nguyên BPIC82. Không lấy kết quả máy để chọn. Tuyển người chưa xem bộ hồ sơ đó hoặc ghi nhận nguy cơ nhớ đáp án.
- Bốn bài tập mô phỏng ở cuối có tình huống thiếu thời điểm, thiếu thuộc tính và có dữ kiện mâu thuẫn. Chấm tách biệt. Không dùng chúng để ước tính tỷ lệ trong dữ liệu thực. Không đưa tài liệu thiết kế hoặc mã nguồn cho người làm bài.
- Mỗi người nhận một bài mỗi nhánh trong từng cặp cùng quy tắc và chỉ đọc mỗi hồ sơ một lần. Mỗi bài được phân cho cả hai nhánh qua những người khác nhau, chênh lệch tối đa một lượt. Thuật toán thử tối đa 256 cách chọn hướng phân cặp bằng độ dài phần nhật ký hiển thị. Ưu tiên cân bằng tổng số dòng, rồi giảm độ lệch lớn nhất và tổng độ lệch giữa hai nhánh trong từng người. Thứ tự trong nhánh xáo theo bí danh. Bốc thăm bí danh trước khi phát phiếu.
- Với ba người thử mặc định, kiểm tra phân bổ trên dev cho 24 lượt và 120 dòng mỗi nhánh. Phần mô phỏng có 6 lượt và 15 dòng mỗi nhánh. Đây là số liệu thiết kế. Độ khó vẫn có thể khác dù số dòng bằng nhau. Bản chiếu R17 giữ các dòng hủy và từ chối để đọc được tình huống chưa rõ đối tượng.
- Giao diện chỉ hiển thị bí danh offer cục bộ, hoạt động, vòng đời, giây tương đối, tham chiếu và trường số cần thiết. `Trống` chỉ liên kết trống, X1, X2… chỉ tham chiếu không tìm thấy lần tạo, dấu hỏi chỉ thời điểm chưa biết. Gợi ý chỉ được tính lại từ các trường hiển thị. Mã sự kiện trùng hoặc thiếu trong bản chiếu làm dừng chuẩn bị.

## Quy trình riêng của điều phối viên

Dùng Python của dự án tại thư mục gốc. Chọn thư mục riêng có kiểm soát truy cập, ngoài thư mục đồng bộ công khai và ngoài Git. Các lệnh bên dưới minh họa quy trình tuần tự, có thao tác của người thật giữa các bước. Không tự động phê duyệt, gửi hay thu phiếu. Mỗi lệnh xác minh phiên bản bằng dấu đã lưu. Trước khi phát bất kỳ phiếu nào, đối chiếu dấu với bản lưu riêng của điều phối viên.

### 1. Khóa danh sách và phạm vi

```powershell
$home83 = Join-Path $env:USERPROFILE 'BPIC83-private'
$plan83 = Join-Path $home83 'grant.json'
$run83 = Join-Path $home83 'round01'
python -B -m v83.study plan --out $plan83
```

Mặc định P001–P003 thử, P004–P005 đọc độc lập, P006 phân xử. Khi có người thứ tư, có thể thêm `--testers P001 P002 P003 P007` vào bước lập kế hoạch. Có thể dùng `--readers` và `--judge` với các bí danh riêng khác. Không dùng tên thật. Giữ bảng đối chiếu danh tính riêng tại điều phối viên.

Kế hoạch ghi dấu nguồn, giao diện, phạm vi dữ liệu, chỉ số chính, bí danh và dấu từng bản chiếu. Người quản lý kiểm thẩm quyền chia sẻ, mục đích, thời hạn giữ dữ liệu, cách rút lui, thiết bị và quy trình đồng thuận. Chỉ sau khi duyệt đúng kế hoạch mới đổi riêng trường `approved` trong tệp kế hoạch từ `false` sang `true`. Lưu riêng bản đã phê duyệt. Công cụ không xác thực danh tính hoặc quyền ký của người phê duyệt.

### 2. Lập đáp án độc lập

```powershell
python -B -m v83.study prepare --grant $plan83 --root $run83
```

Giữ lại `design_sha256` và chỉ phát đúng một HTML trong `readers` cho từng người đọc. Trang chạy ngoại tuyến. Mỗi người đọc chọn trạng thái và một hoặc nhiều phương án bằng chứng tương đương. Mỗi phương án gồm tập dòng, tập offer và một hành động. Thu tệp JSON đã đồng ý vào `inbox` theo đúng tên bí danh. Người đọc không có giới hạn giờ.

```powershell
python -B -m v83.study adjudicate --root $run83
```

Nếu có bất đồng, chỉ phát tệp HTML trong `adjudication` cho người phân xử, sau đó đặt câu trả lời vào `inbox`. Nếu không có bất đồng thì không nhận phiếu phân xử. Khi có một phương án được chọn khác nhau dù cùng trạng thái, toàn bộ câu được chuyển phân xử.

### 3. Khóa đáp án trước khi phát phiếu thử

```powershell
python -B -m v83.study seal --root $run83
```

Lưu riêng giá trị `gold_sha256`. Mỗi người thử chỉ nhận HTML của chính mình trong `sealed/forms`. Không chia sẻ thư mục `private`, kết quả hay tệp của người khác. Tập luyện trên hồ sơ khác. Dùng cùng hướng dẫn, thiết bị và điều kiện đọc. Mỗi câu tối đa 120 giây, kể cả khi chuyển thẻ. Tải lại trang sẽ mất tiến độ. Người thử tích đồng thuận trước khi bắt đầu, có thể dừng và xóa lựa chọn bất kỳ lúc nào. Điều phối viên xử lý yêu cầu rút lại tệp đã tải. Thu tệp JSON qua kênh riêng và đặt vào `inbox`.

### 4. Chấm và diễn giải

```powershell
$gold83 = Read-Host 'Nhập dấu gold_sha256 đã lưu ở bước seal'
python -B -m v83.study score --root $run83 --gold-sha256 $gold83
```

- `report/summary.json` báo riêng `strata.dev` và `strata.synthetic`. Chỉ số chính là `strata.dev.delta_equal_task.exact`, tỷ lệ đúng trọn bộ của nhánh hỗ trợ trừ nhánh chỉ đọc log khi mỗi nhiệm vụ được tính trọng số bằng nhau. Nhân 100 để đọc theo điểm phần trăm. Đúng trọn bộ đòi hỏi đúng trạng thái và khớp trọn một phương án đã duyệt. Không ghép các phần đúng từ nhiều phương án.
- `raw` gồm tổng số, thời gian, số lần hết giờ, chuyển thẻ, lỗi cho qua và số lượt đúng mỗi giờ. `false_satisfaction_rate` lấy mẫu số là đáp án khác SATISFIED. `false_closure_rate` xét các đáp án không cho phép kết thúc kiểm tra. Không có mẫu số thì để null. `equal_task` và `equal_person` lần lượt tính trung bình trong mỗi nhiệm vụ hoặc mỗi người, sau đó lấy trung bình đều. Năng suất chuẩn hóa bằng tỷ lệ đúng chia thời gian trung bình của cùng trọng số, quy về giờ.
- Hết giờ tính là chưa đúng, thời gian 120.000 ms. Giữ cả lượt sai và hết giờ khi tính thời gian. Phiếu có dấu riêng theo bí danh và thiết kế. Nhiều người cùng hết giờ tất cả câu vẫn được chấm. Kiểm tra `all_timeout_testers` và `duplicate_non_timeout_patterns` trước diễn giải. Tệp thiếu, sai bí danh, sai dấu, trang bị đổi hoặc câu trả lời chưa đồng ý sẽ chặn chấm. Với người rút lui, giữ quyền rút lui và không điền phiếu thay. Ghi nhận đợt chưa đủ dữ liệu hoặc lập đợt mới theo kế hoạch được duyệt.
- Giữ `report/private/by_task.json` riêng cho đối soát. Các tệp đầu ra được tạo một lần. Không sửa đè dữ liệu đã khóa.

## Trước một nghiên cứu xác nhận

BPIC83 là thử nghiệm khả dụng. Không suy ra ưu thế riêng của KG, SQL hay neural, hiệu quả pháp lý hoặc mức tiết kiệm ngoài thực tế. Để kiểm định lợi ích hỗ trợ, đăng ký trước đợt mới với hồ sơ độc lập và người mới. Chốt chỉ số chính, mức cải thiện nhỏ nhất có ích, giới hạn sai khi cho qua, tiêu chí loại dữ liệu, cách xử lý bỏ cuộc và kiểm định trước khi xem kết quả mới.

Dùng pilot ước tính khoảng hợp lý của tỷ lệ đúng, độ khác biệt giữa người và giữa nhiệm vụ, thời gian và tỷ lệ hết giờ. Mô phỏng nhiều tổ hợp số người và hồ sơ theo thiết kế phân cặp, có hiệu ứng ngẫu nhiên của cả người và nhiệm vụ. Phân tích từng mô phỏng bằng đúng mô hình dự kiến cho đợt mới. Chọn cỡ nhỏ nhất đạt công suất đã đăng ký trên dải giả định, kiểm tra tỷ lệ báo sai dưới giả thuyết không hiệu ứng và dự phòng bỏ cuộc. Ví dụ có thể đặt công suất 80% và mức ý nghĩa hai phía 5% nếu nhóm nghiên cứu chấp thuận. Không đếm 48 lượt dev của ba người như 48 người độc lập. Cỡ mẫu, mô hình xác nhận và danh sách hồ sơ lớn hơn phải được khóa bằng giao thức riêng.
