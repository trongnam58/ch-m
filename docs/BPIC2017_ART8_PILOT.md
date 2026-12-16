# BPIC2017 · Kiểm tra khả năng quan sát Điều 8(1)

**Quyết định sau pilot.** Giữ hai ánh xạ ở trạng thái ứng viên. Hiện có thể dùng BPIC2017 để đo phần bằng chứng mà log cung cấp và chỉ ra chứng từ cần tìm thêm. Việc đánh giá khả năng phát hiện hồ sơ sai thứ tự cần tập tham chiếu độc lập có đủ căn cứ phân định. Pilot này chỉ xét thành phần thời gian trong Điều 8(1) của bản chỉ thị dùng để dựng KG. Việc xác nhận đối tượng áp dụng, luật triển khai cho hồ sơ lịch sử và tính đầy đủ của thông tin đánh giá cần căn cứ riêng. [Directive 2008/48/EC](https://eur-lex.europa.eu/eli/dir/2008/48/oj/eng)

## Ý nghĩa của hai ánh xạ

| Vai trò cần kiểm | Bằng chứng công khai của đơn vị cung cấp | Quyết định |
|---|---|---|
| Đã đánh giá khả năng trả nợ | Chủ dữ liệu mô tả một đánh giá tự động ở trạng thái Concept, đánh giá lại trước lúc tạo offer, rồi kiểm hồ sơ giấy tờ ở Validating. `W_Validate application` là công việc trong quy trình. | `complete` chứng minh work item đã kết thúc. Để nhận đó là một đánh giá tín dụng theo Điều 8(1) cần định nghĩa nghiệp vụ hoặc hồ sơ quyết định nêu kết quả, thời điểm và phạm vi áp dụng. [Giải thích trạng thái và công việc](https://promforum.win.tue.nl/discussion/764/activity-explanation) |
| Đã giao kết hợp đồng | Khách gửi lại offer có chữ ký ở `O_Returned`. Trường `Selected` chỉ offer có chữ ký được nhận lại. Trường `Accepted` diễn tả offer còn được ngân hàng chấp nhận theo điều kiện; đây là thuộc tính riêng với sự kiện `O_Accepted`. | Các giải thích giúp xác định tài liệu cần tra. Chưa đủ căn cứ để chọn timestamp của `O_Accepted`, `O_Returned` hay ngày ký làm thời điểm giao kết cho mọi sản phẩm. Cần hợp đồng hoặc quy trình xác định lúc giao kết có hiệu lực cho offer cụ thể. [Hoạt động gửi/trả offer](https://promforum.win.tue.nl/discussion/753/offer-activities) · [Hai thuộc tính của offer](https://promforum.win.tue.nl/discussion/749/meaning-of-columns-selected-and-accepted) |

## Quan sát từ mẫu

Lấy mẫu theo application, giữ trọn log và tất cả offer trong mỗi hồ sơ. Seed `art8-pilot-v1`, 30 trong 31.509 application, 42 offer và 1.134 sự kiện. Có 21 hồ sơ một offer, 6 hồ sơ hai offer, 3 hồ sơ ba offer. Gói này dùng log gốc, chưa bổ sung chứng từ hoặc liên kết thủ công. [Hồ sơ dữ liệu 4TU](https://data.4tu.nl/articles/_/12696884/1) · [Danh sách mẫu và dấu SHA-256](../results/loan/art8_pilot_v1/packet/protocol.json)

| Quan sát | Kết quả trong mẫu |
|---|---|
| `W_Validate application` | 180 bản ghi vòng đời, trong đó 10 bản ghi `complete`; 0/10 có `OfferID` gốc. |
| `O_Accepted` | 13 bản ghi `complete`; 13/13 có `OfferID` gốc. |
| Đồng xuất hiện ở cấp application | 6 hồ sơ có cả hai hoạt động ở trạng thái `complete`, 4 chỉ có validation, 7 chỉ có acceptance, 13 thiếu cả hai. |
| Nối hai mốc qua cùng `OfferID` gốc | 0/42 offer có cặp như vậy. Ở 6 hồ sơ có cả hai mốc, mã application chỉ cho biết chúng cùng hồ sơ. |

Một lần kiểm cấp hồ sơ có thể thực sự phục vụ nhiều offer. Để biểu diễn nó trên KG cần căn cứ về những offer mà kết quả đó bao phủ. Nối theo timestamp gần nhất hoặc thấy application chỉ có một offer vẫn để ngỏ câu hỏi về ý nghĩa nghiệp vụ. Không quan sát thấy một hoạt động cũng chưa xác định được khách có giao kết hay ngân hàng có vi phạm. [Từng offer và các sự kiện đối chiếu](../results/loan/art8_pilot_v1/audit/offer_review.csv) · [Số đếm có thể tái lập](../results/loan/art8_pilot_v1/audit/summary.json)

## Thiết kế đánh giá v1

**Bổ sung trước thực nghiệm holdout.** Theo quyết định giới hạn phép đo vào phần có thể kiểm chứng, báo cáo tách thống kê bằng chứng quan sát được khỏi điểm kết luận pháp lý. Ở cấu hình BPIC2017 gốc, hai ánh xạ Điều 8(1) chưa được duyệt nên khoản này chỉ có thống kê về bằng chứng và thông báo kiểm duyệt. Nếu bổ sung chứng từ, khai báo điều kiện đo riêng trước khi xem kết quả. Mẫu holdout, định danh hồ sơ và hai cột nhãn độc lập của pilot giữ nguyên. [Tiêu chí chuyển duyệt và mẫu số](BPIC2017_LOAN_COMPLIANCE.md)

[Phân tích bổ sung về điểm tín dụng](BPIC2017_OFFER_SCREENING.md) dùng lại pilot để khảo sát chứng cứ cấp offer và thiết kế phép đo thời gian rà soát. Kết quả gán nhãn pháp lý vẫn dùng thiết kế v1 bên dưới.

1. **Duyệt pilot.** Giao riêng gói `packet` và [hướng dẫn trung lập](BPIC2017_ART8_REVIEW.md) cho hai người duyệt. Giữ riêng bảng audit và đầu ra hệ thống. Mỗi người ghi một nhãn, lý do và ID chứng cứ cho mỗi offer. Giữ bản gốc của mỗi người, thống kê số đồng thuận trên tổng số cặp đã duyệt và phân xử các bất đồng bằng nguồn có thể kiểm tra. Hiện chỉ có kiểm kê kỹ thuật cho 42 offer. Cả 42 ô nhãn người duyệt đều để trống tại thời điểm tạo gói.
2. **Tách tập đánh giá trước khi xem kết quả.** Đã lấy 100 application từ 31.479 application ngoài pilot, seed `art8-holdout-v1`, giữ mọi offer kể cả hồ sơ có dữ liệu thưa. Gói có 138 offer, 138 phiếu trống và 0 application trùng pilot. Cỡ 100 là lựa chọn thực dụng cho đánh giá mô tả. Lực thống kê cho vi phạm hiếm chưa được ước lượng. Giữ nguyên mẫu qua mọi phương pháp và ghi nhận số offer đủ chứng cứ sau gán nhãn. [Danh sách và dấu nguồn của holdout](../results/loan/art8_holdout_v1/packet/protocol.json)
3. **Khóa điều kiện chạy.** Một bộ `case_id,offer_id,Art8(1)` là đơn vị chấm. Bản cơ sở dùng KG dựng sẵn, mapping mặc định với cả hai vai trò chưa duyệt, không bổ sung liên kết, phạm vi hay sự kiện. Dùng chế độ `expert`, 0 lần gọi LLM. Nếu thu thập được chứng từ, quản lý thành một điều kiện đánh giá riêng, ghi SHA-256 của log, KG, mapping, phạm vi, liên kết, chứng từ và nhãn. Gói gán nhãn phải khớp nguồn thực sự được chấm. Nếu so sánh cách sinh quy tắc, giữ nguyên mẫu, đầu vào, bộ suy luận và tiêu chí của từng điều kiện.
4. **Chỉ số định trước.** Báo số hồ sơ, offer, số có cặp sự kiện nối được và số `REVIEW` trên tổng offer. Báo riêng số nhãn độc lập phân định được thứ tự, nhãn cần rà và ngoài phạm vi. Với tham chiếu phân định được, báo ma trận số đếm, độ phủ quyết định, precision của cảnh báo và recall trên toàn bộ cảnh báo tham chiếu, kể cả khi hệ thống trả `REVIEW`. Mẫu số 0 ghi “không xác định”. Nếu thiếu một trong hai lớp thứ tự, nêu giới hạn khi diễn giải khả năng phân biệt. Phân tích hiện tại chỉ xác định độ quan sát của mẫu pilot.

### Tái lập

Dùng môi trường Python của dự án tại thư mục gốc. Các lệnh ghi ra thư mục mới. Gói pilot đã có tại `results/loan/art8_pilot_v1`. Khi tái lập, thay thư mục đích hoặc thực hiện trên checkout sạch.

```powershell
$kg = 'data/processed/loan_policy_2008_48.json'
$pilot = 'results/loan/art8_pilot_v1/packet'
python scripts/run_pipeline.py annotation --kg $kg --size 30 --seed art8-pilot-v1 --clauses 'Art8(1)' --out $pilot
python scripts/audit_loan_art8_pilot.py --packet $pilot --out results/loan/art8_pilot_v1/audit
```

Lệnh đã dùng để tạo holdout trước thực nghiệm

```powershell
python scripts/run_pipeline.py annotation --kg $kg --size 100 --seed art8-holdout-v1 --clauses 'Art8(1)' --exclude-protocol "$pilot/protocol.json" --out results/loan/art8_holdout_v1/packet
```

Dấu SHA-256 của `protocol.json` lần lượt là `47bd06e61c0c883c3437e21292d2085dd7740ffdf7bc68a73d68bf09e60f542e` (pilot) và `2fbf85b613cd5d3512789cec4aea357441988386508e6d192aa669a82efb9760` (holdout). Dấu của mapping cơ sở (`configs/loan_evidence.json`) là `eac024b469f76ff755689609a71a413a3e1e2229f8b25fd922bbfc576ab445cc`. Log và KG có dấu riêng trong protocol.
