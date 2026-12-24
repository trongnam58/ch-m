# Rà soát v10.0 tại commit 7eeaa3a

**Theo dõi bản sửa ở [bảng nghiệm thu v10](handoff/NGHIEM_THU_V10.md).** Báo cáo dưới đây mô tả mốc 7eeaa3a. Kiểm tra lại hành vi trên mã đang làm trước khi kết luận lỗi còn tồn tại.

Ngày 24/12/2026. Đối chiếu [phạm vi bàn giao B và C](handoff/README.md#L63) với [README v10](../../v10/README.md), mã và kết quả dev trên máy. Bản này đủ để nghiên cứu một chiến lược chọn yêu cầu khi log bị hỏng. **Chưa nghiệm thu luồng từ câu hỏi nghiệp vụ qua diễn giải đã duyệt tới yêu cầu chứng từ trên hồ sơ.**

## Bằng chứng kiểm tra

- Chạy `python -B -X utf8 -m pytest -q --tb=short -p no:cacheprovider -rs` trên cùng commit trước và sau. Toàn repo đạt 708/708 trong 194,58 giây. Riêng `v10/tests` đạt 117/117. Các ca phản ví dụ dưới đây được kiểm tra riêng.
- Mã v10 có dấu kiểm bắt đầu bằng `6921a309d7f2`. Bộ dấu kiểm v10, v9.0 và OpenLaw khớp `results/loan/v10/dev/metrics.json`. Đã đọc lại số đếm và tính lại chỉ số truy xuất. Giữ nguyên kết quả dev đã lưu.
- Không gọi LLM, không chạy `v10 new`, không chấm D4, không phê duyệt quyền hoặc ứng viên thật. Mọi quyết định giả lập chỉ ở trong bộ nhớ hoặc thư mục tạm.
- Máy hiện thiếu chính sách v9.0 cho [lệnh next](../../v10/__main__.py#L192). Thử với tên giả trả về “Chưa có chính sách”. README v10 cần nêu điều kiện khởi tạo, người có quyền duyệt, mô hình dev và bản nháp cần có. Đây là vấn đề sẵn sàng chạy trên máy, tách biệt với lỗi logic bên dưới.

## Đối chiếu sáu phần

| Mục | Đã làm được | Còn thiếu để nghiệm thu |
|---|---|---|
| Truy xuất | Xếp hạng BM25, mở rộng qua KG, đường gọi mô hình có kiểm soát, 47 câu đối chiếu | Sửa tên chỉ số. Đánh giá truy vấn người dùng và phần LLM, tách truy xuất mù khỏi đầu vào đã biết điều |
| Diễn giải | [Biến đổi giả định và tạo ca phân biệt](../../v10/assume.py#L49) | Đưa cách đọc đã duyệt vào phép kiểm thực tế, giữ trạng thái chưa rõ khi chưa chốt |
| Quy tắc | Biên dịch biểu diễn giới hạn, kiểm bằng ví dụ và so SQL | [Bảy quy tắc](../../v10/rules.py#L146) lấy từ danh mục v9.0. Trong sáu ứng viên từ bản nháp chỉ một quy tắc khớp kiểm soát có sẵn là R07. Cần ca độc lập kiểm nghĩa và thêm quy tắc thứ hai |
| Luật với log | Có bộ chấm mức hỗ trợ của bằng chứng | [study](../../v10/study.py#L19) dùng bản soạn LawKG. [proofs](../../v10/proofs.py) được chấm riêng trên câu trả lời cũ và nhãn AI. Cần kiểm chứng mẫu mới và nối kết quả vào luồng chính |
| Tham chiếu, ngoại lệ | Tách cạnh đáng ngờ, tạo ứng viên, hiển thị trích dẫn đã duyệt khi hỏi từng quy tắc | [desk.ask](../../v10/desk.py#L110) chỉ thêm lời nhắc khi chỉ định quy tắc. Chưa kiểm tra ngoại lệ làm đổi phạm vi hoặc giữ mở kết luận nào trên hồ sơ |
| Việc tiếp theo | Hỏi chính sách, tìm bản ghi, chuyển vai trò, yêu cầu chứng từ và gộp yêu cầu | Sửa lỗi R07. Nghiệm thu nhiều lượt sau khi có câu trả lời và đo số lần bỏ sót chứng từ. Chưa có đánh giá người thật hoặc lợi ích riêng của LLM |

## Những lỗi và hạn chế cần xử lý

### 1. R07 có thể bỏ qua yêu cầu chứng từ

[Hàm xử lý kết luận](../../v10/actions.py#L166) tính lại kết quả sau khi Q1 đã được trả lời. [Điều kiện xin chứng từ](../../v10/actions.py#L217) lại đọc kết quả cũ. Khi Q1 chuyển từ `VIOLATION` sang `SATISFIED` thì danh sách việc tiếp theo rỗng. [Giao diện](../../v10/desk.py#L109) có thể thông báo đã hết việc nếu chỉ hỏi R07.

Thử trên 125 hồ sơ dev bằng mô hình và ngưỡng v9.0, giả lập người được xem đủ, duyệt riêng ứng viên R07 và chưa có tài liệu. Có 61 hồ sơ không kích hoạt R07, 54 hồ sơ đã đúng thứ tự và được yêu cầu chứng từ. Còn 10 hồ sơ phụ thuộc Q1. **Cả 10 đều bỏ qua yêu cầu chứng từ sau câu trả lời “có”.** Đây là số ca tái hiện theo một lựa chọn chính sách mô phỏng. Không suy ra có 10 vi phạm pháp lý.

Đoạn kiểm tra độc lập chạy từ gốc repo trong môi trường dự án, dùng bản nháp hiện có. Chỉ in số đếm.

```python
from collections import Counter
from openlaw import questions
from v10 import __main__ as cli, cases, desk, store, study
from v90 import facts
from v90.base import rights

world = facts.dev()
clauses = cli._draft()["clauses"]
found = study.candidates(clauses)
form = store.form(found)
form["reviewer"] = "simulation"
form["items"]["Art5(1).N1.Q1"]["decision"] = "có"
docs = study.documents(clauses, store.verified(found, form))
assert "R07" in docs
d = desk.desk(world, world.base.policy, cases.release(), questions.load(), docs, {})
viewer = rights.Access("", rights.AUDITOR, rights.HANDLE, None)

def actions(rows, answers, held=()):
    return tuple(s.kind for s in desk.work(d, rows, viewer, ["R07"], answers, held))

print(Counter((actions(rows, {}), actions(rows, {"Q1": "có"}),
               actions(rows, {"Q1": "có"}, ["R07"]), actions(rows, {"Q1": "không"}))
              for rows in world.base.clean.values() if actions(rows, {}) == ("ASK_POLICY",)))
```

Kết quả hiện tại là 10 lần `(ASK_POLICY, rỗng, rỗng, CONFIRM)`. Sau sửa cần thấy `(ASK_POLICY, PROOF, rỗng, CONFIRM)` với cùng dữ liệu. Kiểm thêm tình huống chưa có mã liên kết, đổi offer B, chưa được xem toàn bộ và chưa duyệt quy tắc.

### 2. Quyết định duyệt cách hiểu chưa tác động tới người dùng

Máy không có `results/loan/v10/draft.json`. [Bộ nạp](../../v10/__main__.py#L56) dùng bản nháp LawKG 0.1, sáu khoản. Có 6 ứng viên quy tắc, 18 cách hiểu và 39 ngoại lệ. Phiếu thật có 0/63 mục được chấp nhận.

Thử ba phiếu tạm ở đầu vào [next](../../v10/__main__.py#L184), giữ nguyên ngoại lệ và quan sát tham số truyền tới `desk.desk`.

| Quyết định mô phỏng | Quy tắc có yêu cầu tài liệu | Câu hỏi chính sách |
|---|---|---|
| Từ chối tất cả | Không có | Q1–Q6 |
| Duyệt 6 quy tắc, từ chối 18 cách hiểu | R07 | Q1–Q6 |
| Duyệt 6 quy tắc và 18 cách hiểu | R07 | Q1–Q6 |

Toàn bộ đầu vào về câu hỏi, tài liệu và ngoại lệ ở hai lượt cuối giống nhau. Cần kiểm bằng một biến thể đã duyệt làm đổi hành động đúng trên ca phân biệt, giữ nguyên trên ca đối chứng. Khi bãi bỏ biến thể hoặc đổi văn bản nguồn, câu trả lời cũ phải hết hiệu lực.

### 3. Nội dung phiếu và quan hệ cha con

[store.verified](../../v10/store.py#L32) vẫn nhận một cách hiểu khi quy tắc cha bị từ chối. Sửa riêng câu hỏi hiển thị trên phiếu, giữ nguyên trường `digest` và xác nhận, bộ kiểm cũng vẫn nhận ứng viên gốc. Cần kiểm nội dung thực sự được trình duyệt và quan hệ phụ thuộc trước khi kích hoạt. Nếu cho phép đánh giá riêng một cách hiểu, chỉ lưu ở trạng thái chờ cho đến khi quy tắc cha đủ điều kiện.

### 4. Bằng chứng cùng đối tượng và thời gian

Thử ba sự kiện hoàn tất bằng [bộ kiểm quy tắc](../../v10/rules.py#L100), R07 và ứng viên Art5(1).N1.Q1. Tạo A, gửi không có mã offer, nhận A cho `VIOLATION`. Gửi A trước khi A được tạo, rồi nhận A cho `SATISFIED`. SQL v9.0 cũng trả cùng kết quả. Khớp SQL không phát hiện hai vấn đề này. Nên yêu cầu xác minh liên kết hoặc thời gian trước khi dùng làm căn cứ. Kết quả này ở cấp phép kiểm kỹ thuật, chưa xác định số ca bị ảnh hưởng sau toàn bộ bộ lọc.

### 5. Chỉ số truy xuất

Trên 32 câu tiêu đề có đáp án và 15 câu không có, tính lại [hàm đo](../../v10/correlation.py#L80) với `find.order` có và không mở rộng KG. Bảng dưới chỉ tính 32 câu có đáp án.

| Thước đo trong 5 kết quả đầu | BM25 | BM25 và KG |
|---|---:|---:|
| Có ít nhất một đáp án | 31/32 | 30/32 |
| Có đủ toàn bộ đáp án | 24/32 | 24/32 |
| Trung bình số đúng chia tổng đáp án mỗi câu | 87,96% | 86,40% |
| Trung bình số đúng chia min(5, tổng đáp án) | 89,27% | 87,71% |

README dùng tên dòng thứ hai cho số ở dòng cuối. Có hai câu có hơn năm đáp án. Với đầu vào gồm tiêu đề và đoạn đầu, tỷ lệ tìm đủ là 18/32 và 21/32. Nên báo cả hai cấu hình đã thử. [Hàm chấm LLM](../../v10/correlation.py#L102) tính precision và F1 có điều kiện trên câu có đáp án. Một câu đúng và một câu bịa căn cứ ở nhóm không có đáp án vẫn cho F1 bằng 1. Cần ghi rõ mẫu số và báo riêng lỗi gán căn cứ cho câu trống.

## Giới hạn của đợt 3.000 hồ sơ

[trial.count](../../v10/trial.py#L254) dùng bộ câu hỏi OpenLaw và bảng thói quen. [trial.tally](../../v10/trial.py#L116) chọn việc từ phần được xem, phục hồi cả loại bản ghi được hỏi từ log sạch rồi chấm SQL trên log sau phục hồi. Kết quả đo khả năng khôi phục đáp án kỹ thuật trong mô phỏng. Không đo việc người nhận thực sự được xem đủ, hiểu được, hay đã xác minh tài liệu. Các ca đã có kết luận chỉ đếm riêng một số hành động. Không có nhánh so sánh bộ chọn có và không dùng đề xuất LLM.

Theo `results/loan/v10/dev/metrics.json`, N3 và N4 đạt. N1 chưa chứng minh vượt mẫu cố định ở mọi tình huống vì cận dưới khi lỗi lẻ và bị giới hạn quyền là −0,057 điểm phần trăm. N2 chưa chứng minh không kém thói quen quá một điểm vì cận dưới khi lỗi lẻ và xem đủ là −1,381 điểm. Đây là kết quả mô tả trên dev. Không nên chỉnh ngưỡng để đạt.

Ở tình huống lỗi lẻ và giới hạn quyền, trước yêu cầu SQL đã đúng 1.427/1.763, sau yêu cầu đúng 1.543/1.763. Chênh lệch ròng là 116 phép kiểm, tương ứng 6,58 điểm phần trăm. Không thể quy 87,5% cho tác dụng riêng của hệ thống hay suy ra thời gian tiết kiệm.

**Quyết định khuyến nghị.** Bảo toàn 7eeaa3a làm mốc. Nếu mục tiêu chỉ là thử chiến lược yêu cầu bản ghi, giao thức hiện tại có thể trả lời câu hỏi hẹp đó, kể cả cho kết quả âm. Nếu mục tiêu là xác nhận đủ sáu phần, cần sửa và kiểm tra riêng trên dev, chốt phiên bản và phép đo mới trước khi chạy. [Tập 3.000](../../v10/cases.py#L1) khác nhóm cài lỗi trước đây, song đã xuất hiện ở các phép đo gộp khác. Không gọi đây là bằng chứng độc lập hoàn toàn.
