# Kiểm lại v10.2 ngày 24/12/2026

**Chưa nên mở thực nghiệm chính.** Phiếu có đủ 44 dòng READY trên mốc cũ. Bản này đã được chạy hồi quy và kiểm tra chéo trên dev. Chưa ký VERIFIED hàng loạt. Phiên kiểm này đã tham gia sửa Legal KG sau bàn giao nên phần đó cần một người khác nghiệm thu. Không can thiệp mã sản phẩm, câu trả lời, phê duyệt hay ngưỡng khi kiểm.

## Phát hiện cần xử lý trước khi đo

1. **Cách chọn dữ liệu học thay đổi kết quả SS1 và SS3.** [Bộ so sánh](../../../../../compare_github/v102.py) dùng chỉ số thứ hai bằng 0 trong `_job`. [Bộ diễn tập](../../../../../../v10/trial.py) dùng chỉ số nhóm hồ sơ khi có nhiều bộ kiểm. Trong `v90/facts.py` và `v90/base/facts.py`, cả hai chỉ số đều loại nhóm khỏi dữ liệu học. Vì thế cách đầu loại thêm nhóm 0 cho hồ sơ bên ngoài nhóm 0. Đây là khác biệt về tập học, chưa có bằng chứng rò nhãn. Giữ nguyên chính sách cũ, log sạch và bộ kiểm, chỉ thay chỉ số thứ hai làm 16 kết quả của nhóm 2 từ chưa biết thành vi phạm đúng. R05 có 5, R07 có 3, R09 có 5, R15 có 2, R16 có 1. F1 đi từ 0,930 tới 0,965. Phải chốt cách chia và bộ kiểm tương ứng trước khi so chính thức. Giữ cả kết quả bất lợi. Chưa dùng điểm cao hơn làm mốc chính.
2. **Cấu hình SS và chính sách hiện hành khác nhau.** `_said` lấy `q.now` nên nhánh trả lời mặc định vẫn là Q2 không. Tệp câu trả lời đã chốt đủ sáu câu, chỉ Q2 khác mặc định. Thay Q2 phải thay đồng bộ cả cách tạo nhãn và cách kiểm. Có 85 nhãn R12 đổi từ vi phạm thành đạt, tổng vi phạm 251 còn 166. Quyết định này được đưa ra sau khi xem dev. Đây là giả định nghiên cứu. Không dùng nó như phán quyết pháp lý hay đem so trực tiếp hai F1 có mẫu dương khác nhau.
3. **Phiếu người dùng ND1.** `v10/usertest.py` chỉ tạo việc cho R05, R07, R09 và R17. Q2 chỉ áp dụng R12. Không có câu R12 nào phải đổi trong 12 phiếu mẫu. Nhưng `_task` gọi `choose.duties` với trạng thái chưa có câu trả lời. Tái tạo đúng 12 phiếu có seed `dien tap`, chỉ truyền thêm đáp án đã chốt thì gợi ý T10/R09 chuyển từ hỏi lại Q1 sang đối chiếu chứng từ. Các trường khác giữ nguyên. Với seed mặc định `v10 usertest` không gợi ý nào đổi. Cần chốt nghiên cứu đang mô phỏng trước hay sau trả lời và lưu cấu hình đó cùng phiếu. Nếu chọn sau trả lời, cập nhật cả nhãn, gợi ý và cách chấm có liên quan trước khi mời người thật.
4. **B1 và K4.** Bản thử cũ trượt 7/13. Có một ca truy cập chính sách cũ qua `source.provisions()` khi cấm đọc nó, bốn ca dải điểm và hai ca phạm vi hoặc phụ lục. Bộ thay thế 15 ca kiểm cùng sáu dải và có thêm kiểm cấu trúc, cho phép năm sai khác văn bản theo quy tắc chuẩn hóa. Độ chặt không hoàn toàn tương đương. Hai kiểm thử đọc lại tham chiếu chấp nhận cạnh Art2(5) → Art10(2) bị sửa cho khoảng trích rỗng trong bộ nhớ. [Bài kiểm bổ sung](kiem_g01_pdf.py) đọc chính JSON, kiểm khoảng hợp lệ trên 226 lần dẫn và so nguyên cụm chữ của sáu dải, phụ lục và sáu đích ngoài. Phản ví dụ bị bắt. Chưa có nhãn độc lập cho mọi ký tự của cả 226 lần dẫn.
5. **G01.** `sau_sua.py` bắt `SystemExit` rồi in lý do. Mã thoát 0 vẫn có thể bỏ qua kiểm tra. Đã bổ sung đường chạy dưới quyền theo trường trong thư mục tạm. Kiểm chính sách chưa ký, thiếu bảng quyền, hỏi Q1, duyệt mô phỏng, hỏi chứng từ, đóng việc, mã R7 sai, toàn hồ sơ, người lạ và rút bảng quyền. Luồng này qua kiểm tra. Không sửa tệp gốc và không cấp quyền thật.

## Đối chiếu trên 125 hồ sơ dev

[Phép kiểm](kiem_dap_an.py) dùng cùng 4.800 sự kiện, 1.708 cặp có nhãn nhị phân và 21 quy tắc, kho Kiên Quang ở mốc 1310a41 qua bộ đọc kiểm dấu bốn tệp. Đây là phép so có sẵn quy tắc và xem đầy đủ. Không đồng nhất với đường qua văn bản luật, chứng từ hoặc xác nhận vi phạm trong phiên của người duyệt.

| Điều kiện, log sạch | Kết luận / 1.708 | Sai | Vi phạm đúng / số vi phạm | F1 |
|---|---:|---:|---:|---:|
| v10.2 chưa trả lời, nhãn cũ | 1.459 | 0 | 2/251 | 0,016 |
| v10.2 trả lời theo v9.0 | 1.675 | 0 | 218/251 | 0,930 |
| Kiên Quang cùng quy ước R12 cũ | 1.708 | 13 | 238/251 | 0,973 |
| v10.2 trả lời theo sáu câu đã chốt | 1.675 | 0 | 133/166 | 0,890 |
| Kiên Quang nguyên trạng, cùng nhãn mới | 1.708 | 13 | 153/166 | 0,959 |

Không mắc lỗi ở 1.675 lượt kết luận đi kèm bỏ ngỏ 33 vi phạm. Mốc 0,890 là kết quả của bộ so sánh trên log, chưa đo hiệu quả người thật. Các nhánh log hỏng và HD5 trong báo cáo gốc chưa được đo lại ở lượt này.

## Rà đủ 44 hạng mục theo phạm vi bằng chứng

| Mã | Đã kiểm hoặc đối chiếu | Phần còn mở |
|---|---|---|
| K1–K7 | Kiểm hồi quy quy phạm, toán tử, phủ định, dẫn chiếu, phiên bản, gói trích, ca nghiệm thu khó, đọc JSON trực tiếp | Kiểm độc lập phần sửa Legal KG, nhất là thời hạn phức hợp |
| B1–B4 | Đối chiếu PDF và nguồn khác, kiểm lỗi vị trí cạnh như trên | Bản thử cũ vẫn trượt, giữ hai báo cáo riêng |
| B5–B7, C1–C3 | Xem giao thức gán nhãn, chạy chẩn đoán và kiểm nhập tệp thật, có [báo cáo hồi quy mẫu đã thấy](../../../SUA_LOI_LEGAL_KG_OFFLINE.md) | Chưa có nhãn chuyên gia. Chưa tái đo tất cả đối chứng truy xuất |
| I1 | Luồng từ tệp thật với hồ sơ và duyệt mô phỏng. Chạy `chain` riêng trên nháp hiện có | 31/32 câu có ít nhất một đích đúng trong top 5, chỉ hai có nháp, một biên dịch được, không câu nào trong nhánh này khớp kiểm tra sẵn có. Đây không phải tỷ lệ trên 125 hồ sơ |
| H1–H5, D1–D3 | Ca phản ví dụ, hồi quy về cách ly, bằng chứng, số, thu hồi, quy tắc loại trừ và giải thích | Cần đảm bảo đường ra quyết định của thí nghiệm dùng cùng chính sách |
| PQ1–PQ2, I2 | Kiểm quyền, che trường, thử đường CLI G01 có quyền và thiếu quyền | Chưa có ký duyệt bảng quyền thật. Mã người dùng do CLI nhận trực tiếp |
| HD1–HD4, I3 | Kiểm xếp hạng, phiên, gộp việc, lệnh dev. Với quyền kiểm toán mô phỏng và không nạp đáp án có 80 việc riêng, 6 câu chung, 121/125 hồ sơ còn việc | Không dùng các số này để mô tả phiên đã có 6 câu trả lời |
| HD5, KG1–KG2 | Đối chiếu bằng chứng cũ. HD5 còn kém ở quyền hạn chế. KG bằng bảng nếu giữ nguyên quan hệ | Chưa tái đo các so sánh đó, chưa chứng minh lợi ích riêng của đồ thị |
| SS1–SS3 | Tái hiện hai chính sách và kiểm độ nhạy trên log sạch | Chốt chỉ số nhóm. Hai chế độ từ văn bản chưa có kết quả. Bộ chuyển đổi còn thiếu điều kiện trên trường cho 7/22 mục |
| CLI1, ND1 | Kiểm nhập hồ sơ, kiểm phiếu, tái hiện hai seed và khác biệt T10 | Không có người thật. Cần làm rõ trạng thái chính sách của phiếu |
| R1–R2 | Chạy hồi quy, kiểm tệp cũ, lệnh CLI, ký hiệu mã và bản sao cục bộ | Tách báo cáo cũ và mới. EBPIC vẫn thiếu bộ đo và danh sách được chốt |


## Kết quả thực thi

Python 3.11.9, pytest 9.2.0. Bộ hồi quy chính đạt 1.305/1.305 trong 882,91 giây. Báo cáo JUnit ghi 571 ca v10, 315 ca lawkg, 294 ca v90, 57 ca openlaw và 68 ca research. Bộ nghiên cứu riêng đạt 85/85 trong 49,22 giây. Hai bộ không có ca bỏ qua. 15 ca PDF thay thế đã tính trong bộ chính. Bộ PDF cũ chạy riêng chỉ đạt 6/13. Ba ca [G01 và vị trí trích dẫn](g01_full.txt) mới đạt 3/3 trong 52,63 giây. Dấu mã của bốn mô-đun và 193 tệp kết quả đã đối chiếu trong `results/loan/v10.2` giống nhau trước và sau. Ruff đạt với hai tệp kiểm mới. `git diff --check` trả 0, Git có cảnh báo về LF và CRLF.

- [Kết quả theo chính sách và nhóm học](policy_and_fold.txt) chứa số đếm để tính lại F1. Vi phạm bị bỏ ngỏ tính là bỏ sót khi đo recall, còn số sai chỉ tính trên kết luận đã đưa ra.
- [Đối chiếu dev](dev_doc_lap.txt) ghi số việc phát sinh khi thay đổi độ đầy đủ của bằng chứng.
- [Thử gỡ từng bản sửa](go_sua.txt) phát hiện đủ 14/14 lỗi được đưa trở lại. Đây là kiểm tra độ nhạy của các ca thử với 14 lỗi đã biết.

## Các mục cũ và đường chạy

- Phiếu v10.1 vẫn có chín mục READY, hai VERIFIED. `check_v10.py` trả 1 đúng với trạng thái tệp, độc lập với bản v10.2. Không chuyển kiểm thử hôm nay thành chữ ký cho bản v10.1 đã khác mã.
- V01 và V02 có 10/125 hồ sơ phụ thuộc Q1. Sau trả lời có, cả 10 được yêu cầu tài liệu khi kênh chỉ hỗ trợ một phần hoặc còn tranh chấp. V03, V04, V05 và V07 được kiểm qua bộ hồi quy, 10 ca độc lập và các lần gỡ bản sửa. V09 tái hiện CreditScore với 61 không phát sinh, 50 xin bằng chứng, 14 đối chiếu. V10 diễn tập 12 việc, không tính nhầm bản ghi đã hiện và không đổi là có ích. G01 có ca bổ sung dùng quyền theo trường, không thay tệp gốc.
- E08 thử ngoại tuyến với 188 phản hồi giả, gửi 0 yêu cầu API. E2E chỉ sẵn sàng một phần. Không chạy mô hình thật, không mời người, không dùng D4, External, lượt 3.000 hoặc BPIC đầy đủ. Không ký bảng quyền hoặc duyệt quy tắc thật.

## Mốc kiểm và tái hiện

- HEAD `7eeaa3a`, nhánh `development/law-module`, có mã chưa commit. Thư mục làm việc đã chứa cả phần sửa giải thích và Legal KG sau bàn giao. Chỉ lấy HEAD sẽ thiếu phần chưa commit.
- v10 `f399c612672a94afa4732bf2dfcbde151fd2322d3d4ea51d3ce9ba465ee9f408`, lawkg `26dc378f9b2a673cf0a96e78b430b48288b74f34d1806b1250960a4068c10107`.
- v90 `d7ac7623a9dc7bf54ca6bfe5cf094f67224f4a3c0fd1ec9e404a72d70a044194`, openlaw `7b1d433c246e2602e9a931161620101c35b6726b854e4f42e99884ac2ea561bb`.
- PDF gốc `32008L0048.pdf` có SHA-256 `ffbfc40c658f436c80fa6d4229bbb17f42817a33ae56e698db32082f0ec4ea9b`. Cần thư mục LAW_FILES chứa các nguồn luật gốc và bộ mã Kiên Quang cục bộ đã ghim. Chạy từ thư mục gốc trong môi trường của dự án. G01 dùng quyết định mô phỏng và dữ liệu dev. Kiểm chính sách đọc sáu câu đã chốt, không sửa phiếu.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONHASHSEED = '0'
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
$env:PYTHONPATH = (Get-Location).Path
$b = 'research/iciit2027/handoff/bang-chung'
$v = "$b/v102"
$p = "$v/kiem_lai_2412"
python -B -X utf8 -m pytest -p no:cacheprovider -q -rs --tb=short lawkg/tests v10/tests openlaw v90 research/compare_github/tests "$b/kiem_kg_luat/ca_nghiem_thu.py" "$v/legal_kg/kiem_ban_thu_tren_san_pham.py" "$b/kiem_ho_so/phan_vi_du.py" "$b/kiem_doc_lap.py" "$v/luong_that/luong_that.py"
python -B -X utf8 -m pytest -p no:cacheprovider -q --ignore=research/compare_github --ignore=research/iciit2027 research
python -B -X utf8 -m pytest -q -s -p no:cacheprovider "$p/kiem_g01_pdf.py"
python -B -X utf8 "$p/kiem_dap_an.py"
python -B -X utf8 "$b/dev_doc_lap.py"
python -B -X utf8 "$b/go_sua.py"
python -B -X utf8 "$b/kiem_ho_so/do_dev.py"
python -B -X utf8 "$b/kiem_kg_luat/audit_kg.py" --pdf "$env:LAW_FILES/32008L0048.pdf"
```

Lưu cục bộ tại `results/loan/kiem_tra_doc_lap_legal_kg/independent_v102_f399c612/`. Có bản sao ZIP trước kiểm gồm 312 tệp mã và tài liệu chọn lọc, không phải bản sao toàn dự án. Đã kiểm lại nội dung của từng tệp trong bản sao. Trong khi kiểm, một số tệp trong thư mục bằng chứng chung có thay đổi tạm thời. Đối chiếu trên mã, đầu ra riêng và bản sao trước kiểm. Không dựa vào việc tên tệp chung chưa đổi để xác định phiên bản.
