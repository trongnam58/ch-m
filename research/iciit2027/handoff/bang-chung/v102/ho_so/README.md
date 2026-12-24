# Mục 03, 04, 05, 06 (phần cơ chế) và 09 · Hồ sơ, quyền, chọn việc, nhập ngoài dev

Người đọc: phiên kiểm độc lập và chủ dự án. Lệnh chạy từ gốc repo. Dấu mã khi đo: [dau_ma.txt](dau_ma.txt). Mọi hồ sơ trong các bài thử này là tổng hợp; mọi phê duyệt và phản hồi là giả lập trong thư mục tạm.

    python -B -X utf8 -m pytest -q -p no:cacheprovider v10/tests/test_dataset.py v10/tests/test_explain.py v10/tests/test_choices.py v10/tests/test_fields.py
    python -B -X utf8 -m pytest -q -p no:cacheprovider v10/tests/test_choose.py v10/tests/test_session.py v10/tests/test_plan.py
    python -B -X utf8 -m v10 model
    python -B -X utf8 research/iciit2027/handoff/bang-chung/v102/giao_dien/chay_cli.py

Lệnh cuối gọi `python -m v10 ...` trong tiến trình riêng, trên thư mục trống, và từ chối ghi đè `ket_qua.json`.

## 03 · D1, D2

| Mã | Chỗ sửa | Ca giữ lỗi không quay lại | Giới hạn |
|---|---|---|---|
| D1 | `v10/intake.py` (`refusal`, `faults`, `shared`, `alone`) dùng chung cho `desk`, `session`, `plan`, CLI | `test_evidence_quality.py`; `test_an_offer_number_two_loans_share_serves_neither`; `test_what_is_wrong_is_reported_and_nothing_is_made_up` | Mã offer nằm ở hai hồ sơ thì không dùng cho hồ sơ nào. Vì vậy người xử lý có thể suy ra *một* hồ sơ khác dùng chung mã, không biết gì thêm. Chấp nhận, ghi trong mã |
| D2 | `v10/explain.py` tách bốn trạng thái: có áp dụng, thứ tự, còn vướng gì, điểm. `--explain` in ra | `test_explain.py`: điểm cao không bù phần thiếu; đúng đáp án nhưng nhầm offer không phải cùng căn cứ; thiếu bản ghi chỉ là vi phạm khi có lý do tin nhật ký; chưa hết hạn chưa phải vi phạm | Cả 22 kiểm soát, và nghĩa vụ chưa nối, đều nêu mã quy tắc, phiên bản, lý do ([đỏ](bo_sung/d2_red.txt), [xanh](bo_sung/d2_green.txt)). Căn cứ theo từng sự kiện chỉ có khi bộ máy quy tắc của v10 đọc được quy tắc và đồng ý với đáp án. Chỗ khác liệt kê các bản ghi phép kiểm đã đọc và **nói rõ là chưa đầy đủ**. R06 ghi là không kết luận |

## 04 · D3

`study.Choice`, `study.choices`, `study.checks(exclusive=True)`: phiếu nêu nhóm cách nối thay thế nhau; chỉ khi đúng một cách được chọn thì quy tắc mới chạy, không thì hỏi một câu. `exclusive=False` giữ cách cũ của v10.1 để đối chứng. Ca: không chọn, chọn một, chọn hai, bỏ hết, thu hồi, đổi văn bản (`test_choices.py`). Khi một kiểm soát có nhiều quy tắc *đồng thời*, kết quả xấu nhất quyết định, không phụ thuộc thứ tự (`test_a_control_with_two_rules_is_as_good_as_the_worse_one`).

## 05 · PQ1, PQ2, I2

Bảng quyền ở `v10/fields.py`: (vai trò, mục đích, trường, quyền). Ba quyền: `use` dùng để kiểm, `conclusion` nghe kết luận, `value` xem giá trị. Trường không có cấp quyền bị che trước khi kiểm.

| Trường | Che thì mất gì | Phép kiểm |
|---|---|---|
| `CreditScore` | R17 và quy tắc Art8(1) theo điểm; việc chuyển thành "chuyển cho người có quyền" | `test_a_rule_on_a_field_reads_that_field`, `test_two_loans_apart_in_a_masked_value_look_the_same` |
| `OfferedAmount` | R14 và ngoại lệ số tiền Art2(2)(c) giữ mở | `test_the_size_of_the_loan_stays_open_for_who_may_not_know_it` |
| `EventID`, `OfferID`, thời gian | mọi phép kiểm, vì thứ tự và đúng offer dựa vào chúng | `test_time_and_identifiers_are_needed_by_every_check` |

Kết quả qua giao diện thật: [ket_qua.json](../giao_dien/ket_qua.json).

- Ba hồ sơ chỉ khác `CreditScore` (700, 0, trống), trường bị che: màn hình `next`, `next --explain`, `plan`, `plan --batch`, tệp xuất và nhật ký truy cập **giống hệt nhau**, với cả người xử lý và người thấy mọi sự kiện.
- Đối chứng có quyền: hai giá trị cho hai kết quả.
- Người không làm hồ sơ, sai mục đích, mã hồ sơ không có: cùng một câu từ chối. Thu hồi bảng quyền hoặc chính sách giữa hai lệnh: kết quả cũ không còn hiện. Chưa có lệnh nào chạy phiên hỏi đáp, nên thu hồi *giữa phiên* chỉ thử qua hàm (`test_session.py`). Cấp lại: như lúc đầu.
- v10 không gửi dữ liệu hồ sơ cho mô hình nào, nên phần "nội dung dành cho mô hình" của PQ2 là không có gì để so.

**Lỗi thật tìm thấy khi thử.** [Lần 1](../giao_dien/ket_qua_lan_1_lo_qua_thu_tu.json): thứ tự việc của `plan` đổi theo giá trị bị che, vì phá hòa bằng mã băm chứa dấu của cả tệp nguồn. Các bài thử trên dev không thấy, do bản ghi dev không mang dấu phiên bản. Đã sửa ở `choose._tie`, giữ bằng `test_the_version_of_the_source_does_not_show_in_the_order` (đỏ trước khi sửa: 8 thứ tự). [Lần 2](../giao_dien/ket_qua_lan_2_doi_chung_yeu.json): đối chứng có quyền dùng người không thấy sự kiện của R17 nên không nói lên gì; đã thay bằng kiểm toán viên giả lập.

Giới hạn: chưa xác thực danh tính, tên người tin theo `--person`. Dấu mã trong nhật ký phiên và số liệu nội bộ không phải màn hình của người dùng. Chưa đo kênh thời gian chạy.

## 06 · HD1–HD4

| Mã | Ở đâu | Ca bắt buộc và bài thử |
|---|---|---|
| HD1 | `choose.duties`, `choose.requests` lấy mọi việc hợp lệ; `actions.named` và bước đầu cũ giữ làm đối chứng | `test_every_step_is_a_candidate_and_the_old_choice_still_shows_the_first`; việc sai quyền không bao giờ được xếp hạng |
| HD2 | `choose.Costs`, `ranked` | 5/10, 3/2, 100/5: `test_gain_for_cost_decides_and_an_action_without_rights_is_never_ranked`; hòa: `test_a_tie_is_settled_the_same_way_in_any_order` |
| HD3 | `Content` khóa theo hồ sơ, phiên bản, loại, nội dung, offer | chứng từ cho 5 nghĩa vụ so với 1; 119 hồ sơ hỏi một câu; đổi phiên bản hay phạm vi thành câu khác; chứng từ của hai hồ sơ không gộp |
| HD4 | `session.run` kiểm lại quyền và bằng chứng sau từng phản hồi | thấy 3/5 thì đóng 3; từ chối, im lặng, sai offer, sai nguồn, thu hồi quyền, hết ngân sách: `test_session.py`. `session.save` lưu chi phí, việc đã xét, điểm, kết quả, lý do dừng, phần còn mở; không có dấu băm hay mã offer, nên hai giá trị bị che cho hai tệp giống nhau |

Lợi ích là số nghĩa vụ *có thể* khép nếu yêu cầu được đáp ứng đủ, không phải xác suất. Chi phí là đơn vị giả định, không phải phút. Đây là cách ưu tiên từng bước, không có bảo đảm tối ưu cả chuỗi.

Lỗi do hai phiên phản biện chéo tìm ra, đều đã tái hiện rồi sửa: thu hồi quyền trường giữa phiên không hủy phản hồi; bản ghi khác nguồn được nhận rồi làm cách ly cả hồ sơ; "đã tìm, không có" của một offer được tính cho mọi offer; chứng từ của offer A che chứng từ còn thiếu của offer B; kết luận phụ thuộc thứ tự quy tắc; nhật ký theo lô mang dấu của hồ sơ khác; phiếu của hai bộ luật trùng tên thư mục đè nhau.

## 09 · CLI1

- **Lược đồ.** CSV hoặc JSONL, mỗi dòng một sự kiện. Bắt buộc: `case:concept:name`, `concept:name`, `time:timestamp`, `EventID`, `OfferID`, `lifecycle:transition`, `org:resource`. Tùy chọn: danh sách `OPTIONAL` trong `v10/dataset.py`. Cột khác bị bỏ. Ô trống được báo, không được điền thay.
- **Ánh xạ.** `--map tep.json`, dạng `{"cột của họ": "cột của ta"}`. Không cho hai cột vào một trường.
- **Mô hình.** `python -m v10 model` ghi thứ v9.0 học từ dev ra tệp có dấu; hồ sơ nguồn khác không được học.
- **Cách ly.** `--data DIR` giữ riêng hồ sơ, chính sách, quyền trường, phiếu, câu trả lời, nhật ký của một nguồn.

Các lệnh theo thứ tự:

    python -B -X utf8 -m v10 model
    python -B -X utf8 -m v10 cases tep.csv --data DIR --source "tên nguồn" [--map map.json]
    python -B -X utf8 -m v10 policy --data DIR      # đọc, sửa nếu cần, rồi: policy approve --data DIR
    python -B -X utf8 -m v10 fields --data DIR      # đọc, sửa nếu cần, rồi: fields approve --data DIR
    python -B -X utf8 -m v10 next --data DIR --person P --purpose handle --case L1 [--explain]
    python -B -X utf8 -m v10 plan --data DIR --person P --batch [--budget 8] [--costs c.json] [--out tep-moi.txt]

Tệp thiếu cột, sai loại, ô lệch cột, cột ghi hai lần, thư mục đã có, chưa có chính sách: mỗi ca có câu báo riêng, xem `ket_qua.json`. Bài thử chặn cứng `facts.dev` khi dùng `--data`. Tệp JSON hỏng, sai loại, thiếu khóa, trống hoặc sai mã chữ (chính sách, quyền trường, hồ sơ, mô hình, phiếu, câu trả lời, bản nháp, luật, bảng cột, chi phí, nhật ký) làm lệnh dừng với tên tệp, không có vết lỗi Python: `test_broken_files.py` ([đỏ](bo_sung/cli_red.txt), [xanh](bo_sung/cli_green.txt)). Giới hạn: chỉ kiểm cấu trúc tầng ngoài của bản nháp, phiếu và luật.
