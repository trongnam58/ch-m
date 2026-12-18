# BPIC 2017 v4.0

Phiên bản này mở rộng v3.9 trên nhánh riêng. Hệ thống lập đồ thị sự kiện, offer và hồ sơ, đối chiếu bằng các vị từ kỹ thuật đã đặc tả và liên kết đến điều khoản trong danh mục. Kết luận cuối về pháp lý luôn dành cho con người. Không có LLM trong đường ra quyết định.

## Phạm vi

- Có 25 quy tắc gồm R01–R22, R25, R29 và R30. Các mã gắn điều khoản là đại diện quan sát được từ log. Chúng không bao phủ toàn văn luật. R23, R24, R26, R27, R28 nằm ngoài bản này.
- R03 truy offer được chấp nhận ngay trước A_Pending. R06 tìm mâu thuẫn do từ chối chính offer đó. R08 tìm lần tạo offer sau A_Accepted ở cấp hồ sơ. R11 và R22 xét từng offer còn mở khi hồ sơ bị hủy. R21 xét MonthlyCost từng offer. R25 kiểm tra công việc gọi bổ sung đã hoàn tất trong 30 ngày. R29 xét công việc gọi sau khi gửi, chỉ liên kết đến offer nếu có khóa. R30 cần ít nhất một lần tạo có số kỳ dương. Chi tiết xem study.QUESTIONS và rules.py.
- Mỗi quy tắc có trạng thái theo dấu vết và trạng thái có bằng chứng hỗ trợ. INACTIVE là không có kích hoạt, UNKNOWN là chưa đủ dữ kiện, CONFLICT là mâu thuẫn. Hệ thống thận trọng với các phát biểu phụ thuộc sự vắng mặt, tính liền kề và liên kết cạnh tranh. Một sự kiện bị xóa sạch có thể không để lại bất cứ dấu hiệu nào.
- Tệp records.jsonl chứa kết quả và mã trích dẫn. Trường citations trỏ đến uid trong evidence.jsonl. proof_sha256 gắn quy tắc và căn cứ, bỏ qua ứng viên neural. review.jsonl ghi bộ chứng từ cần tìm và chi phí tối thiểu theo trọng số giả định. Mở review.html để xem hồ sơ, chọn mốc và truy dòng dữ liệu. Tệp này có mã hồ sơ gốc, chỉ dùng cho điều phối.
- GNN truyền thông tin từ sự kiện trước truy vấn đến offer, rồi giữa các offer lân cận theo thời gian. Hàm mất mát gồm log loss, L2 và tùy chọn phạt xác suất gán cho offer đã kết thúc. So sánh thứ tự thời gian, heuristic, tuyến tính, MLP, GNN, GNN có phạt. Hiệu chỉnh nhiệt độ và chọn ngưỡng trên tập tách theo nhóm. Mục tiêu rủi ro 10% là ngưỡng thực nghiệm trên tập hiệu chỉnh. Không có bảo đảm ngoài mẫu. Tối đa hai gợi ý chưa xác minh. Gợi ý không sửa cạnh, đổi nhãn hoặc bổ sung bằng chứng.
- Tập dev dùng 5 phần tách theo mẫu hồ sơ, một phần đánh giá và một phần hiệu chỉnh trong mỗi lượt. Đánh giá truy hồi dùng E03 mất khóa ngẫu nhiên 20% với ba seed. Chi phí mở tài liệu mô phỏng và thao tác thực của người đọc là hai chỉ số khác nhau.

## Cách chạy

Dùng Python 3.11 và môi trường đã ghim của dự án. Cài theo requirements.txt của repo. Để tái lập từ gói nguồn riêng, xem thêm v39/README.md và các tài liệu phiên bản trước. Bộ dữ liệu, mô hình cục bộ, bản sao GitHub, biên bản độc lập và kết quả dev không đi kèm gói mã nguồn. Phải khôi phục đúng đầu vào đã định danh, kể cả kết quả v3.9 dev. Lấy dấu SHA-256 chuẩn LF của lock.json từ bản phát hành tin cậy ở ngoài gói.

```powershell
python -m v40 --lock-sha256 $pin check
python -m v40 --lock-sha256 $pin dev
python -m v40 --lock-sha256 $pin verify-dev
python -m v40 --lock-sha256 $pin preflight
```

Chỉ tạo dev khi chưa có thư mục kết quả. Preflight tái lập v3.9 cùng chuỗi phụ thuộc rồi tái lập v4.0. Có thể chỉ định --root, --encoder và --upstream trước tên lệnh. Nếu chạy riêng trên một tệp Parquet khác, dùng screen và verify-screen với --log, --input-sha256, --output và tùy chọn --neural. Đối với tệp chính thức chỉ dùng hai lệnh dưới đây sau khi người tổ chức quyết định mở tập đánh giá.

```powershell
python -m v40 --lock-sha256 $pin heldout-test --review-protocols $pilot $holdout
python -m v40 --lock-sha256 $pin verify-heldout --review-protocols $pilot $holdout
```

Hai giao thức loại trừ là results/loan/art8_pilot_v1/packet/protocol.json và results/loan/art8_holdout_v1/packet/protocol.json. Lệnh giữ cùng cách chọn mẫu như v3.9, loại trùng với dev và các mẫu tương đương, rồi chạy đối chứng v3.9 trong baseline39. Chỉ so trực tiếp 16 vị từ không đổi trong comparison.json. Bộ bảy đối chứng cũ chỉ có ý nghĩa trong phạm vi của nó. Không so độ phủ của 25 quy tắc với số liệu trên một tập vị từ khác.

## Thiết kế kiểm thử

Kịch bản sạch cùng 9 loại lỗi × 5 mức × 3 seed tạo ra 136 kịch bản. Chọn trên đơn vị đủ điều kiện với mặt nạ lồng nhau. Một số mức có thể chọn cùng tập khi ít ứng viên. F1 xóa sự kiện, F2 chuyển khóa, F3 thay hoàn tất bằng lên lịch, F4 ẩn thời gian, F5 ẩn thuộc tính, F6 tạo ID xung đột, F7 kết hợp xóa sự kiện và ẩn khóa cùng thời gian, F8 chuyển đồng thời đường chấp nhận và trả lại, F9 chuyển khóa, xóa lượt trả và ẩn thuộc tính đích.

Bộ tham chiếu dùng dữ liệu sạch, tách khỏi đầu vào dự đoán. Các vị từ kế thừa dùng bộ chấm v3.7–v3.9, chín vị từ mở rộng dùng reference.py. Đây là đối chiếu thuật toán theo cùng đặc tả. Chưa có gold pháp lý độc lập. stress.json báo cáo trên cả tập và phần chịu tác động ở kênh chính. Nếu không có mẫu đủ điều kiện, tỷ lệ là null. Sai số điều kiện tính trên số kết luận, độ phủ tính trên số cặp có đáp án xác định. Mất kích hoạt cũng được đếm. Đối chiếu bằng chứng theo mốc cho chín quy tắc mở rộng. same_status_bad_evidence chỉ đếm mốc có chứng cứ yêu cầu và khớp trạng thái nhưng sai nhân chứng hoặc chủ thể. exact_path nghiêm hơn nếu nhiều đường cùng đúng.

Đối soát tùy chọn dùng receipt --log ... --input-sha256 ... --export-id ... --output ... ở phía cung cấp dữ liệu. Chỉ đặt --coverage-ref nếu có tài liệu độc lập xác nhận độ đầy đủ trong phạm vi xuất. Truyền --receipt và --receipt-sha256 cho screen qua nguồn tin cậy. Phần mềm kiểm dấu băm và tính nhất quán, không xác thực người cấp hay nội dung văn bản xác nhận. Tự lập biên bản từ chính bản log cần đánh giá không tạo thêm bằng chứng. Biên bản không xác nhận liên kết sai từ nguồn hay sự kiện ngoài phạm vi xuất. Nhánh external_coverage_simulation mô phỏng điều kiện lý tưởng. Chỉ số share_recoverable_with_receipt là tỷ lệ từ chối được khôi phục đúng trong điều kiện này.

## Thử nghiệm người duyệt

Đọc pilot.md trước khi phát phiếu. Lệnh human-prepare chỉ dùng dev và tạo bộ BPIC40 một lần. Các lệnh verify-study, human-adjudicate, human-seal, human-score cần --design-sha256. Lệnh cuối cần thêm --gold-sha256. Người tổ chức giữ hai dấu riêng. Chỉ báo cáo pilot, không suy diễn hiệu quả chung từ ba người thử.
