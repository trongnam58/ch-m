# Đánh giá đóng góp khoa học của v9.0 trên BPIC2017

Ngày 23/12/2026 · Mốc mã `23e2c73` · [Báo cáo gốc](../../BPIC90.md) · [Giao thức](../../v90/protocol.py#L82)

**Đủ để viết bài hội nghị ứng dụng. Nên bổ sung đối chứng trước khi nộp.** Câu hỏi đáng theo đuổi nhất là khi nhật ký thiếu sự kiện và người duyệt chỉ được xem một phần hồ sơ, hệ thống có thể đưa ra thêm bao nhiêu kết luận mà vẫn hạn chế việc bỏ qua vi phạm và tiết lộ thông tin ẩn?

## 1. Điều có thể bảo vệ trước phản biện

1. **Phương pháp.** Học quan hệ giữa các sự kiện để nhận ra khoảng trống, áp dụng quy tắc trên phần bằng chứng người dùng được xem, rồi chọn giữa kết luận, gợi ý và để ngỏ. Cần mô tả cách tránh học lại chính quan hệ thứ tự mà quy tắc đang kiểm tra, cùng các ngoại lệ. Xem [phục hồi](../../v90/repair.py#L140) và [chọn mức trả lời](../../v90/gate.py#L127).
2. **Kết quả thực nghiệm.** Đo riêng lỗi kết luận và lỗi gợi ý cho thấy tỉ lệ sai trung bình có thể che khuất sự gia tăng của một lỗi quan trọng. Đây là phát hiện thăm dò từ kết quả đã có. Cần xác nhận trên mẫu chưa mở.
3. **Quyền xem kết quả.** Đo xem người nhận suy đoán được thêm điều gì về sự kiện bị ẩn khi hệ thống cho phép nghe một kết quả tổng hợp. Đây là câu hỏi riêng với việc kiểm tra danh sách sự kiện được phép đọc. Xem [cấp quyền trả lời](../../v90/breach.py) và [đo khả năng suy đoán](../../v90/leak.py#L139).

Đã có nghiên cứu kiểm tra quy trình với nhật ký hỏng hoặc thiếu do bảo mật bằng xấp xỉ trên và dưới. [Online and offline conformance checking](https://art.torvergata.it/handle/2108/189630). Lọc nhật ký theo quyền và diễn tiến của từng hồ sơ cũng đã có tiền lệ. [Dynamic Access Control to Semantics-Aware Streamed Process Logs](https://link.springer.com/article/10.1007/s13740-019-00106-2). Việc lựa chọn khi nào từ chối dự đoán đã được nghiên cứu trong học máy. [SelectiveNet](https://proceedings.mlr.press/v97/geifman19a). Một bản thảo đã dùng GraphRAG với nhật ký nghiệp vụ và chính Directive 2008/48/EC. [Graph Retrieval-Augmented Generation for Explainable Business Process Compliance Checking](https://www.researchgate.net/publication/407470420_GRAPH_RETRIEVAL-AUGMENTED_GENERATION_FOR_EXPLAINABLE_BUSINESS_PROCESS_COMPLIANCE_CHECKING). Đối chiếu có mục tiêu này chưa đủ để tuyên bố ưu tiên “đầu tiên”.

## 2. Kết quả External và điểm dễ diễn giải sai

External gồm 1.000 hồ sơ cùng nguồn BPIC2017, trong đó 300 hồ sơ được dùng cho các thử nghiệm có lỗi. Một số phiên bản trước đã thấy kết quả gộp của mẫu này. Vai trò được mô phỏng. Nhãn tham chiếu do SQL áp dụng quy tắc của dự án trên log đầy đủ, sạch. Vì vậy, “vi phạm” dưới đây là vi phạm quy tắc kỹ thuật.

Bảng xét `broken / rights_common` với R05, R07, R09, R12, R15, R16, R17, R20 được chọn từ dev vì có vi phạm. Hai phiên bản cùng bị giới hạn quyền và chịu các dạng lỗi F1–F9, không có kênh trả lời bổ sung. Có 104.933 lượt kiểm tra áp dụng được và 31.922 lượt có vi phạm, bao gồm nhiều lần xem và gây lỗi trên cùng hồ sơ. Khoảng tin cậy 95% của chênh lệch dùng bootstrap ghép cặp theo hồ sơ, đơn vị là điểm phần trăm.

| Thước đo | v8.9 | v9.0 | Khoảng 95% của v9.0 trừ v8.9 |
|---|---:|---:|---:|
| Tỉ lệ lượt áp dụng có kết luận đạt hoặc vi phạm | 18,99% | 38,06% | +18,38 đến +19,79 |
| Tỉ lệ sai trong các kết luận đó | 2,28% | 1,30% | −1,38 đến −0,57 |
| Vi phạm được khẳng định đúng trên tổng vi phạm | 14,25% | 19,59% | +3,91 đến +6,93 |
| Vi phạm được nêu nếu tính cả gợi ý | 19,98% | 36,28% | +14,38 đến +18,26 |
| Kết luận đạt hoặc không áp dụng khi có vi phạm | 54 (0,17%) | 440 (1,38%) | +0,99 đến +1,45 |
| Gợi ý nghiêng về đạt khi có vi phạm | 3.274 (10,26%) | 115 (0,36%) | −12,37 đến −7,50 |

**Vì sao tỉ lệ sai giảm mà một loại lỗi lại tăng?** Số kết luận tăng từ 19.929 lên 39.942. Trong nhóm này, số kết luận sai tăng từ 454 lên 521, trong khi số lần báo vi phạm nhầm giảm từ 400 xuống 81. Chỉ số bỏ qua vi phạm tính cả câu “không áp dụng”, nên cần đọc theo [từng mẫu số](../../v90/evaluate.py#L59).

**Phân tích chi phí thăm dò.** Nếu chỉ xét hai dòng cuối, đặt chi phí một gợi ý sai bằng 1 và một kết luận bỏ qua vi phạm bằng w. Chênh lệch chi phí v9.0 trừ v8.9 là 386w − 3.159. Điểm hòa vốn là w ≈ 8,18. Trên mức đó, v8.9 có chi phí thấp hơn theo mô hình hai lỗi này. Giá trị 8,18 được suy ra sau khi xem dữ liệu, chưa đo từ người dùng. Phép tính chưa tính báo động nhầm, thời gian kiểm tra hay hậu quả của việc để ngỏ.

**Giới hạn của kết luận chính**

- Trên cả 21 quy tắc, độ phủ khi thiếu quyền kèm lỗi F1–F9 tăng từ 23,22% lên 27,38%. Khi chỉ thiếu quyền, độ phủ giảm từ 36,41% xuống 32,33%. Trên log sạch đủ quyền, tỉ lệ khẳng định đúng vi phạm ở nhóm tám quy tắc giảm từ 98,35% xuống 93,64%.
- Đạt 10/11 tiêu chí. H3 chưa đạt ở nhóm thiếu quyền kèm lỗi mở rộng. Cận trên 95% của chênh lệch tỉ lệ sai trên mọi phát biểu kết luận của 21 quy tắc là +0,274 điểm phần trăm, vượt biên +0,25. Chưa đủ cơ sở khẳng định không kém v8.9 theo biên đã đặt.
- Ở `rights_common`, 20% đầu hàng đợi chứa 88,97% vi phạm còn chờ của v8.9 và 83,08% của v9.0. Hai hàng đợi có kích thước và thành phần khác nhau. Muốn đánh giá giảm tải cần so cùng số phút hoặc số lượt được xem trên cùng tập đầu vào.
- Trên log sạch, mô hình đoán sự kiện ẩn `O_Cancelled` đúng 83,96% trước khi nghe, 99,15% sau ba loại thông báo và 92,01% khi gộp hai thông báo, trên 1.415 lượt xem. Gộp vẫn giữ lại khả năng suy đoán. Chỉ số [số bit](../../v90/leak.py#L124) đo độ bất ngờ của thông báo theo mô hình dự đoán. Chưa có bảo đảm về mức tiết lộ tối đa hay chuỗi truy vấn thích nghi.
- [Điều khoản gốc](../../v90/base/kg.py#L85) được tra từ danh mục theo mã quy tắc. 37.708/37.708 truy vấn khớp SQL về sự kiện được xem. Đánh giá tự tìm điều khoản cần nhãn điều khoản độc lập, giấu ánh xạ khi truy xuất, chấm precision, recall, F1 và kiểm tra tác động đến kết luận. Chỉ cần mở nhánh này nếu bài tuyên bố đóng góp về truy xuất luật.

## 3. Ưu tiên trước khi nộp

1. Giữ v8.9 và SQL. Thêm đối chứng đơn giản có quyền từ chối, rồi lần lượt bỏ phục hồi, bỏ ngưỡng học và bỏ bộ chặn gợi ý trấn an. So ở cùng độ phủ hoặc cùng mức rủi ro, chọn ngưỡng trên dev. Báo cáo riêng cả tám và 21 quy tắc.
2. Chốt trước chỉ số bỏ qua vi phạm, phát hiện chắc chắn và vi phạm tìm được ở cùng ngân sách duyệt. So không cấp thêm kết quả, ba thông báo và hai thông báo trên cùng quyền, cùng câu hỏi và cùng người nhận. Đo song song giá trị hỗ trợ và mức tăng khả năng đoán sự kiện ẩn.
3. Nếu muốn có kiểm định xác nhận, nối v9.0 vào quy trình D4, khóa cách chọn vai trò và tiêu chí trước khi chủ dự án mở 512 hồ sơ. Nếu tuyên bố đúng nghiệp vụ hoặc giảm thời gian, cần [chấm độc lập](../expert/README.md) hoặc đo người duyệt thật tương ứng. Xem [các việc còn lại](../../VIEC-CAN-LAM.md).

## 4. Kiểm tra lại trên máy có kết quả

366 kiểm thử đạt. Đã xác minh tệp dev và External theo mã hiện tại. Đây là phân tích lại số liệu lưu sẵn. D4 vẫn đóng. Tệp metrics nằm ngoài Git. Đoạn Python sau chỉ đọc từ thư mục gốc dự án.

```python
import json
from pathlib import Path

m = json.loads(Path("results/loan/workflow_v90/external/metrics.json").read_text(encoding="utf-8"))
r = m["methods"]["broken"]["rights_common"]
a, b = r["v89"], r["v90_0.5%"]
for v in (a, b):
    print(v["pairs"], v["violations"], v["concluded"], v["wrong"], v["missed"], v["soothed"])
print((a["soothed"] - b["soothed"]) / (b["missed"] - a["missed"]))
print(m["intervals"]["broken"]["rights_common"]["v90_0.5% - v89"])
print([h["key"] for h in m["preregistered"]["checks"] if not h["passed"]])
```
