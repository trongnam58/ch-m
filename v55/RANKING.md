# Xếp hạng liên kết bị che trên dev

Khi thiếu `OfferID`, nên đối chiếu offer nào trước và nên dành số lượt
tra cứu có hạn cho những sự kiện nào? Thử nghiệm trả lời hai câu hỏi này
bằng cách che liên kết đã ghi, giữ nguyên hồ sơ và đối chiếu dự đoán với
liên kết gốc. Không ghi liên kết suy đoán vào đồ thị vận hành, không thay đổi
phán quyết của quy tắc và không tạo tài liệu chứng minh.

## Kết quả thăm dò

Trong 125 hồ sơ dev có 27 hồ sơ nhiều offer, tạo 192 sự kiện đủ điều kiện
truy vấn. Các cách che khác nhau tạo 902 lượt truy vấn. Khi chỉ quan sát
quá khứ, 442 lượt còn nhiều ứng viên sau khi lọc. Bảng dưới tính trên
442 lượt này. Cột cuối dùng 93 suất, do làm tròn lên riêng từng kịch bản.

| Phương pháp | Đúng ở vị trí 1 | Đúng trong hai vị trí đầu | Tổng lượt tra cứu, tối đa hai mỗi truy vấn | Đúng khi ưu tiên 20%, một lượt mỗi truy vấn |
| --- | ---: | ---: | ---: | ---: |
| Chọn ngẫu nhiên | 187,75 | 375,50 | 696,25 | 46,20 |
| Offer gần nhất | 324 | 414 | 560 | 75,43 |
| Offer gần nhất, ưu tiên theo khoảng cách thời gian | 324 | 414 | 560 | 86 |
| Heuristic theo giai đoạn | 290 | 398 | 594 | 66,82 |
| Logistic rút gọn | 324 | 414 | 560 | 84,5 |
| MLP rút gọn | 330 | 416 | 554 | 89 |
| Logistic đầy đủ | 319 | 411 | 565 | 85,5 |
| MLP đầy đủ | 322 | 414 | 562 | 92 |

MLP đầy đủ ưu tiên đúng 92/93 lượt ở mức 20%. Khi xét mọi truy vấn có
nhiều ứng viên, chênh lệch tỷ lệ đúng ở vị trí 1 của MLP đầy đủ so với
offer gần nhất là −0,45 điểm phần trăm, khoảng bootstrap 95% từ −2,79
đến +1,93. So với logistic đầy đủ, chênh lệch là +0,68 điểm phần trăm,
khoảng từ −1,96 đến +3,34. Hai khoảng đều chứa 0. Không có cơ sở từ đây
để khẳng định MLP luôn xếp ứng viên tốt hơn. Ở chế độ hồi cứu còn 332
lượt nhiều ứng viên, MLP đầy đủ đúng 230 lượt ở vị trí 1 và cách chọn
offer gần nhất đúng 228 lượt. Hai chế độ quan sát có tập truy vấn khó khác nhau.

## Tạo truy vấn và tách hồ sơ

1. `evaluate(logs, split="dev")` đối chiếu toàn bộ hồ sơ với
   `v52.release.load("dev", False)` và từ chối split khác. Chỉ lấy hồ sơ có
   ít nhất hai sự kiện tạo offer. Dùng điều kiện đủ của `v5.experiments.ranking.pool`
   cho các liên kết đã ghi. Truy vấn giới hạn ở `STAGES` của v5.
2. Che riêng từng liên kết truy vấn, che đồng thời 10%, 30%, 50% liên kết
   đủ điều kiện với mỗi seed 5101, 5102, 5103, rồi che toàn bộ. Mẫu theo tỷ lệ
   lồng nhau trong từng seed. Một liên kết có thể xuất hiện ở nhiều lượt.
3. `prefix` chỉ giữ sự kiện truy vấn và các sự kiện có thời điểm sớm hơn.
   `retrospective` cho phép bộ kiểm tra cấu trúc xem cả sự kiện về sau.
   Cả hai dùng `v5.neural.features` dựa trên quá khứ và cùng bộ lọc
   `check_link`. Chỉ sau khi tạo tập ứng viên và đặc trưng mới xác định
   vị trí offer gốc. Khi không còn offer gốc, mọi phương pháp đều tính trượt.
4. Nhóm các hồ sơ trùng hoạt động, vòng đời và thời gian tương đối. Sắp
   nhóm theo băm với seed 5501 rồi chia luân phiên vào năm fold. Mọi lần
   che liên kết của cùng hồ sơ và mọi bản sao thuộc cùng fold. Mỗi lần
   dự đoán dùng mô hình chỉ học từ các fold khác, tách riêng theo chế độ
   quan sát. Không dùng trọng số cũ hoặc nhãn đúng sai của quy tắc.

## Đối chứng và huấn luyện

- `uniform` coi mọi ứng viên đồng hạng. `recent` chọn offer tạo gần nhất.
  `symbolic` ưu tiên giai đoạn trước phù hợp, rồi sự kiện lân cận gần nhất,
  rồi thời điểm tạo. Tín hiệu giai đoạn là đã tạo trước khi gửi, đã trả lại
  trước khi chấp nhận hoặc đã gửi trước khi hủy. Đây là tín hiệu ưu tiên mềm.
- `logistic_time` và `mlp_time` chỉ biết tuổi của offer, cờ mới nhất,
  vị trí theo thời gian tạo và bốn chỉ báo giai đoạn truy vấn. Hai bản đầy đủ
  thêm thời gian từ sự kiện lân cận, số sự kiện trước, năm chỉ báo lịch sử
  và tín hiệu giai đoạn. Các chỉ báo chỉ phụ thuộc truy vấn sẽ triệt tiêu
  trong softmax tuyến tính, còn MLP có thể học tương tác. Không dùng ID hồ sơ,
  ID sự kiện hay offer, nhãn ẩn, đánh dấu `Selected`, `Accepted`, mức che
  hoặc vị trí dòng làm tọa độ đầu vào.
- Logistic có điều kiện và MLP một lớp ẩn tanh 12 nút dùng cùng hàm mất
  mát entropy chéo softmax trong từng tập ứng viên. Chỉ học từ truy vấn
  có nhiều ứng viên và còn offer gốc. Chia đều trọng số theo hồ sơ rồi
  theo lượt trong hồ sơ. Adam toàn tập 100 bước, tốc độ học 0,025 và L2
  0,001 trên trọng số. MLP khởi tạo với seed 5501 cộng chỉ số fold.
  Nếu tập học rỗng, mọi ứng viên đồng hạng. Không tìm siêu tham số trên dev.

## Chi phí và giới hạn

- Tính kỳ vọng chọn đều khi đồng hạng. `probes` đếm số ứng viên được kiểm
  đến khi khớp hoặc hết hai lượt. Truy vấn rỗng tốn 0 lượt và vẫn là một
  lần trượt. `probes_per_top2_hit` chia tổng lượt kiểm cho số lần khớp.
- Trong phép thử ngân sách, mỗi truy vấn nhiều ứng viên được chọn chỉ
  có một lượt kiểm. Ngân sách 10%, 20%, 30%, 50% và 100% được làm tròn
  lên theo kịch bản, chia tỷ lệ theo cỡ fold bằng phần dư lớn nhất.
  Chỉ so điểm trong cùng kịch bản và fold. Mô hình học ưu tiên giá trị
  softmax lớn nhất. Các đối chứng ưu tiên ít ứng viên. Riêng `recent_gap`
  dùng chênh lệch `log(1 + tuổi theo giây)` giữa hai offer gần nhất,
  chênh lệch lớn được kiểm trước. Đối chứng này được bổ sung sau lần chạy
  dev đầu để kiểm tra ảnh hưởng của độ cách biệt thời gian.
  `random_order_hits` giữ nguyên lựa chọn ứng viên và xáo thứ tự truy vấn.
- `paired_vs_mlp` báo MLP đầy đủ trừ từng đối chứng trên mỗi lượt.
  Lấy mẫu lại 2.000 lần theo nhóm vết, giữ chung các lần che và dự đoán
  ngoài fold đã có. Khoảng này không bao gồm biến động khi học lại và không
  áp dụng cho chênh lệch trong cột ngân sách. Số hồ sơ độc lập nhỏ và
  hồ sơ có nhiều truy vấn đóng góp nhiều hơn vào tổng lượt.
- Phép đo giả định mỗi lượt kiểm tốn một đơn vị và biết ngay có khớp
  liên kết gốc hay không. Một liên kết gốc có thể sai, tài liệu thật có
  thể không tồn tại, và thiếu ID ngoài thực tế có thể có nguyên nhân khác
  với phép che. Không suy ra thời gian tiết kiệm, số quyết định được giải
  quyết hay tính hợp lệ pháp lý từ các phép đo này.

## Tái lập

Chạy `python -m pytest -q v55/tests/test_ranking.py` để kiểm thử giả lập.
Để đọc kết quả dev từ thư mục gốc của dự án, dùng môi trường Python của dự án.

```python
from v52.release import load
from v55.ranking import evaluate

logs, _ = load("dev", False)
report = evaluate(logs)
focus = report["horizons"]["prefix"]["ambiguous"]
print(focus["methods"], focus["budget"]["20"])
```
