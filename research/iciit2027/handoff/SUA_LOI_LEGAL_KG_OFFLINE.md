# Sửa lỗi nền Legal KG và phát lại Qwen · 24/12/2026

**Khuyến nghị** Giữ mô hình hiện tại. Ưu tiên bảng nối có người xác nhận cho các sự kiện đã biết. Với liên kết mới, lưu ứng viên và yêu cầu kiểm chứng. Chưa có căn cứ để thay bảng nối bằng toàn bộ gợi ý của Qwen.

## Phạm vi

Hai mốc được đối chiếu bằng cùng bộ chấm đã sửa. Bản cũ lấy từ bản sao đã lưu trước khi sửa. Kết quả cũ, danh sách duyệt và báo cáo HD5 vẫn thuộc mốc cũ.

| Mốc | Dấu v10 | Dấu lawkg |
|---|---|---|
| Trước sửa | `1fbeba19226701bbedb4398ae8adc803e074e880b0ddfe6ac2b399884042b8c4` | `7d1a581a195d9d08b993745d15e070ed31b69587351550aab36f0425a16dfbbb` |
| Sau sửa, gồm phần giải thích được sửa đồng thời ở phiên khác | `f399c612672a94afa4732bf2dfcbde151fd2322d3d4ea51d3ce9ba465ee9f408` | `26dc378f9b2a673cf0a96e78b430b48288b74f34d1806b1250960a4068c10107` |

Cần kiểm độc lập lại phần dẫn chiếu, nhận diện quy phạm, kiểm trước biên dịch, liên kết, bằng chứng và lập phiếu ở mốc mới. Chưa chuyển mục nào sang VERIFIED. Không chạy lại thí nghiệm chính, D4 hoặc BPIC diện rộng.

## Đọc văn bản ngoại tuyến

Ba văn bản tiếng Anh, 230 câu dẫn chiếu khác nhau. Hai mẫu ngữ nghĩa gồm 50 quy phạm mỗi mẫu. Nhãn do một mô hình lập. Các ví dụ đã được xem trong lúc sửa. Đây là phép thử hồi quy trên dữ liệu phát triển, chưa có giá trị xác nhận trên luật mới hoặc thay thế thẩm định pháp lý.

| Phép đo | Trước | Sau |
|---|---:|---:|
| F1 nhận diện đích đến cấp điều hoặc khoản | 98,82% | 98,82% |
| F1 nhận diện đến cấp điểm | 97,29% | 97,29% |
| Nhận ra đích có tác dụng giới hạn hoặc loại trừ | 156/174 | 165/174 |
| Dự đoán nhầm thuộc nhóm trên | 1 | 1 |
| F1 nhóm giới hạn hoặc loại trừ | 94,26% | 97,06% |
| Câu khớp chính xác mọi đích và tập tác dụng | 163/230 | 167/230 |
| Phân loại đúng trên mẫu 2011/83 | 46/50 | 46/50 |
| Phân loại đúng trên mẫu 2023/2225 | 45/50 | 49/50 |
| Nhận ra thứ tự trên mẫu 2023/2225 | 1/4 | 3/4 |
| Nhận ra cửa sổ thời gian trên mẫu 2023/2225 | 0/2 | 2/2 |

Bộ chấm tính cả đích bị bỏ sót hoặc sinh thừa. Thống kê cũ có điều kiện chỉ xét đích khớp được giữ riêng trong `switch on matched targets`. Nhóm giới hạn gom năm loại tác dụng theo `lawkg.bench.SWITCHES`. Đúng nhóm chưa chắc đúng loại tác dụng. Bảy trong chín đích tăng thêm cùng thuộc một câu liệt kê. Vẫn có 63 câu chưa khớp trọn vẹn. Trên hai mẫu ngữ nghĩa, chỉ 28/55 trường hợp có điều kiện được ghi thành trường điều kiện. Có ba trường hợp thiếu cả cảnh báo về điều kiện.

- Đã tách phạm vi ngoại lệ khi một câu có nhiều dẫn chiếu. Cụm phủ định trực tiếp một quyền được phân biệt với phủ định việc cung cấp thông tin về quyền.
- Đã bổ sung `prior to`, `is/are required to` và ranh giới từ cho `not` để tránh cắt nhầm `notify`. Hai quy phạm thứ tự mới có toán tử trước bước nối log.
- Hai cửa sổ thời gian mới **đều chưa phải quy tắc chạy được**. Một câu mô tả hết hạn, câu kia có cận dưới và mốc thay thế. Giữ nguyên văn và chặn việc rút gọn thành một hạn cuối.
- Bảng nối kiểm tra tên hoạt động, trường dữ liệu, trùng lặp và ranh giới từ. Nếu các dòng khớp dài nhất đưa ra kết quả khác nhau thì yêu cầu đối chiếu. Không chọn dòng theo thứ tự tệp.

## Phát lại bảy khoản của 2008/48

Dùng trọn bộ nhớ đệm của đợt `cerebras_20261224_1154`, mô hình `qwen-3.8-27b`, bảy khoản được chỉ định sẵn. Không đo truy xuất tự động. So sánh số yêu cầu riêng biệt và token ghi trong phản hồi đã lưu, không suy ra hóa đơn hoặc thời gian chạy API. Phép phát lại gửi **0 yêu cầu mới**.

| Bước | Lượt cũ | Cần khi phát lại với `--symbolic-readings` |
|---|---:|---:|
| Trích quy phạm, gồm hỏi lại để sửa | 14 | 11 |
| Ánh xạ sự kiện | 5 | 5 |
| Kiểm tra mức hỗ trợ của log | 4 | 3 |
| Hỏi thêm về cách hiểu | 9 | 0 |
| Tổng lượt | 32 | 19 |
| Token đầu vào và đầu ra | 42.959 + 11.778 | 28.955 + 8.607 |
| Mục trên phiếu duyệt | 51 | 59 |

Bốn lượt giảm ở phần chính tương ứng 10.396 token. Sửa cục bộ hai trường thứ tự đảo ngược và một thời hạn bị bỏ trống khi câu trích đủ rõ, rồi chạy lại bộ kiểm. Giữ nguyên phản hồi gốc trong nhật ký sửa. Không hỏi thêm về bằng chứng của Điều 8(2) khi chưa thể tạo phép kiểm. Nếu đã yêu cầu bằng chứng và bước đó lỗi, vẫn phải yêu cầu chứng từ.

Chín lượt còn lại tương ứng 6.779 token. Chế độ tùy chọn dùng toàn bộ cách hiểu symbolic làm phiếu dài hơn, từ 8 lên 16 cách hiểu. Lượt cũ chạm trần 32 yêu cầu, chỉ bốn trong sáu phương án có phản hồi chọn cách hiểu. Chưa đo thời gian duyệt của người thật. Không gán mức giảm 40,6% số lượt hoặc 31,4% token cho mọi cấu hình.

Cả hai bên cùng 18 quy phạm với các trường giống nhau, 16 qua kiểm tra. Phản hồi thô đúng ngay lần đầu ở 2/7 khoản. Cộng sửa cục bộ thì 4/7 khoản hoàn thành trích quy phạm sau một phản hồi. Hai bản nháp Điều 14(3) vẫn bị từ chối vì mốc hành động và đoạn trích. Tất cả ánh xạ và toàn bộ nội dung sáu quy tắc trùng nhau. Năm phương án loại trừ nhau cho Điều 8(1), một cho Điều 5(1). Cả sáu vẫn cần chứng từ, chưa phương án nào được duyệt.

Đối chiếu E01, E02, E08 và E09 với `research/linking/final.json`, hợp các cặp sự kiện và hoạt động của mọi phương án trước khi thêm liên kết thủ công. Qwen khớp 4/7 cặp dự đoán với 9 cặp tham chiếu, F1 0,50. Mẫu câu kèm bảng nối minh họa khớp 6/7, F1 0,75. Bốn sự kiện được đối chiếu sau khi xem dữ liệu và có sử dụng tri thức viết tay. Chưa thể kết luận mô hình nào tốt hơn hoặc độ phủ tuân thủ tăng.

## Tái hiện

Lượt kiểm tra rộng gồm `lawkg/tests`, `v10/tests`, đối chứng và hai bộ nghiệm thu phần luật, đạt 920/920.
Phiên khác sửa phần giải thích trong lúc chạy. Sau đó đã chạy lại nhóm liên quan cùng các ca R07 giả lập,
đạt 59/59. Hai lượt có kiểm thử trùng nhau, không cộng hai số. Ruff kiểm tra 14 tệp Python đạt ở độ dài dòng 110.

Chạy từ thư mục gốc trong môi trường Python của dự án. Đặt `LAW_FILES` trỏ tới thư mục chứa ba nguồn gốc trong `research/check_legal_samples.py`. Lệnh kiểm dấu từng nguồn và lưu báo cáo vào tên tệp mới. Phát lại cần thư mục pilot cục bộ có `plan.json`, `calls.jsonl`, `cache` và `llm`. Thiếu phản hồi thì dừng. Hai lệnh từ chối ghi đè đích có sẵn.

```powershell
$p = 'results/loan/kiem_tra_doc_lap_legal_kg'
$env:LAW_FILES = "$p/offline_repair_20261224/f399c612672a/sources"
python -B -X utf8 -m research.check_legal_samples "$env:LAW_FILES" "$p/kiem_lai_mau.json"
python -B -X utf8 -m research.replay_legal_extraction "$p/cerebras_20261224_1154" "$p/phat_lai_moi"
python -B -X utf8 -m pytest -q lawkg/tests v10/tests
```

Bằng chứng cục bộ ở `results/loan/kiem_tra_doc_lap_legal_kg/offline_repair_20261224/`. Dùng `before_rescored.json` và `final/samples.json` để đối chiếu. Thư mục `f399c612672a/` chứa mã được lưu, `llm/replay.json`, `mapping.json` và biên bản kiểm thử tích hợp. Các tệp kết quả nằm ngoài Git.
