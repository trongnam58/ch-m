# Thử nghiệm xếp thứ tự rà soát trên dev

Câu hỏi thử nghiệm là với cùng số cặp hồ sơ–quy tắc được đọc, MLP có giúp
người rà soát gặp nhiều cặp mang nhãn tham chiếu `VIOLATION` hơn
`context_then_trace` hay không. Đây là đánh giá ngoại tuyến. Hàm
`v54.ranking.evaluate` chỉ trả về thống kê, không ghi điểm vào hàng đợi,
không lưu trọng số và không thay đổi quyết định hay chứng cứ của bộ luật.

## Dữ liệu và cách chia nhóm

- Đầu gọi phải xác minh nguồn dev trước khi truyền bản ghi. Hàm từ chối
  `split` khác `dev` nhưng không thể tự xác thực nguồn của một danh sách
  trong bộ nhớ. Truyền `scenarios` gồm cả các tên có hàng đợi rỗng.
- Xét tất cả cặp có trạng thái quan sát `UNKNOWN` hoặc `CONFLICT` trên
  clean và trên các hồ sơ bị tác động trong 135 kịch bản. Chỉ dùng hai nhãn
  tham chiếu xác định để học, với `VIOLATION` là 1 và `SATISFIED` là 0.
  Cặp có tham chiếu `INACTIVE` hay `UNKNOWN` vẫn chiếm suất rà soát.
- Nối các bản ghi chung `case_key` hoặc `alias_key` thành nhóm liên thông.
  Khóa thứ hai mô tả hoạt động, vòng đời và thời gian tương đối của vết gốc.
  Tất cả biến thể cùng nhóm nằm trong một fold. Đại diện là khóa hồ sơ nhỏ
  nhất theo thứ tự từ điển. Sắp nhóm theo SHA-256 của `5401/đại_diện` rồi
  chia luân phiên vào tối đa năm fold. Cần ít nhất hai nhóm.
- Mỗi lượt huấn luyện dùng các fold còn lại. Mỗi hồ sơ có nhãn xác định góp
  tổng trọng số bằng 1, chia đều cho mọi lượt xuất hiện có nhãn xác định
  của hồ sơ đó trên cả clean và stress. Cộng trọng số của các đầu vào giống
  nhau trong tập học để tính cùng một gradient nhanh hơn.

## Mô hình cố định

30 đặc trưng gồm 22 chỉ báo quy tắc, ba chỉ báo mức ưu tiên, cờ xung đột,
cờ vết và ba số đếm biến đổi bằng `log(1+x)` cho lý do, tác vụ và dấu hiệu
ngữ cảnh. Bộ trích xuất không đọc nhãn, mã kịch bản, mức gây lỗi, mã hồ sơ,
khóa vết, mã sự kiện, vị trí dòng hay đích tra cứu. Dữ liệu chia nhóm chỉ
phục vụ chia fold và tính trọng số.

MLP có một lớp ẩn tanh 12 nút, đầu ra một logit. Dùng entropy chéo nhị phân,
Adam toàn tập 120 bước, tốc độ học 0,025, L2 0,001 trên ma trận trọng số.
Khởi tạo bằng NumPy với seed `5401 + fold`. Không tìm siêu tham số theo kết
quả. Nếu tập học trống hoặc chỉ có một lớp, cho mọi cặp cùng điểm và ghi
`constant_fallback`. Logit được làm tròn đến 12 chữ số sau dấu phẩy để xét
đồng hạng. Điểm chỉ có ý nghĩa sắp thứ tự trong một mô hình.

## Cách đọc kết quả

Từng kịch bản có ngân sách `ceil(n × p / 100)` với p bằng 10, 20, 30, 50
hoặc 100 và n là tổng số cặp chờ. Chia số suất cho các fold theo tỷ trọng
số cặp, lấy phần nguyên rồi phân bổ phần dư từ lớn đến nhỏ, ưu tiên số fold
nhỏ khi hòa. Hai phương pháp dùng cùng suất trong cùng fold. MLP xếp logit
giảm dần. Đối chứng xếp mức 0, 1 rồi 2. Không gộp điểm giữa các mô hình.
Do ràng buộc theo fold, kết quả đối chứng có thể khác bảng ngân sách chung
của toàn hàng đợi.

Nếu còn hai suất cho ba cặp đồng hạng và chỉ một cặp là vi phạm tham chiếu,
số vi phạm kỳ vọng thu thêm là 2/3. Cả hai phương pháp đều áp dụng quy tắc
này. Các trường `clean`, `stress` và từng mục trong `scenarios` dùng khóa
ngân sách dạng chuỗi như `"20"`.

| Trường | Diễn giải |
| --- | --- |
| `pending`, `positives`, `slots` | Số cặp chờ, số vi phạm tham chiếu trong hàng chờ, số suất đọc |
| `hits` | Số vi phạm tham chiếu kỳ vọng được chọn |
| `recall` | `hits / positives`, chỉ trong hàng chờ |
| `yield_per_slot` | `hits / slots`, tính cả suất dành cho cặp chưa xác định |
| `delta_hits`, `delta_recall` | Giá trị MLP trừ giá trị đối chứng |

Tỷ lệ có mẫu số bằng 0 nhận giá trị `null`. Mục `stress` cộng các số đếm
qua 135 kịch bản rồi mới chia. Với ngân sách 100%, hai phương pháp đều phải
thu đủ mọi vi phạm tham chiếu trong hàng chờ.

## Giới hạn và phản ví dụ

- Một hồ sơ có thể xuất hiện nhiều lần trong tổng stress. Các lượt đó phụ
  thuộc nhau. Kết quả mô tả dev, không ước lượng 135 thử nghiệm độc lập.
- Nếu hai cặp cùng quy tắc và các đặc trưng đếm trùng nhau nhưng chỉ một
  cặp thiếu chứng cứ thực sự, MLP buộc phải cho hai cặp cùng điểm. Mô hình
  cũng có thể chỉ học tần suất vi phạm theo quy tắc trên dev.
- Nhóm theo khóa vết chỉ phát hiện các vết tương đương theo phép chuẩn hóa
  đã chọn. Sai khác nhỏ về thời gian có thể tách hai vết gần giống nhau.
- Tỷ lệ vi phạm trong các nhãn xác định có thể khác ở các cặp chưa xác định.
  Một lượt đọc cũng có thể cần nhiều lần tra cứu. Kết quả không đo số phút
  tiết kiệm, chất lượng phán quyết pháp lý hay hiệu quả triển khai thực tế.

## Kiểm tra bổ sung sau khi xem kết quả thử trên dev

Ba đối chứng thăm dò dùng cùng cách chia nhóm, trọng số theo hồ sơ và ngân sách trong từng fold.
Khóa tương đương lấy từ vết sạch của hồ sơ gốc rồi dùng cho mọi biến thể của hồ sơ đó.

| Tên | Cách tính | Mục đích |
|---|---|---|
| `rule_only` | Logistic chỉ có mã quy tắc | Kiểm tra khả năng dự đoán từ mã quy tắc |
| `logistic` | Logistic dùng cùng đặc trưng với MLP | Kiểm tra lợi ích khi thêm lớp ẩn |
| `mlp_no_rule` | MLP bỏ mã quy tắc | Đo mức phụ thuộc vào mã quy tắc trực tiếp |

Logistic dùng L2 bằng 0,001 trên trọng số, giữ hệ số chặn tự do, tối đa 30 bước Newton.
Khi thiếu một lớp, tất cả mô hình học đều xếp hòa. Đặc trưng khác vẫn có thể
gián tiếp tiết lộ mã quy tắc. Không dùng các so sánh thăm dò để chọn mô hình cho heldout.

Chạy kiểm thử độc lập bằng `python -m pytest -q v54/tests/test_ranking.py`.
