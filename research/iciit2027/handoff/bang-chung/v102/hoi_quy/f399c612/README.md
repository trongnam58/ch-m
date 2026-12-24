# Hồi quy trên mã sau bàn giao

Người đọc: chủ dự án và phiên kiểm độc lập. Ngày 24/12/2026, từ 12:44. Do phiên đã viết mã chạy, nên đây không phải kiểm độc lập; xem [biên bản kiểm lại](../../kiem_lai_2412/README.md). Không gọi API, không mở D4 hay External, không chạy 3.000 hồ sơ.

Mã: v10 `f399c612672a94afa4732bf2dfcbde151fd2322d3d4ea51d3ce9ba465ee9f408`, lawkg `26dc378f9b2a673cf0a96e78b430b48288b74f34d1806b1250960a4068c10107`. Từ trước đợt thử đầu tới sau phép đo KG và so sánh, không tệp nào trong `v10`, `lawkg`, `v90`, `openlaw`, `data`, `results` đổi, trừ thư mục riêng của phiên kiểm độc lập chạy cùng lúc.

## Kiểm thử

| Phần | Đạt | Trượt | Ghi chú |
|---|---:|---:|---|
| `v10/tests`, bốn luồng | 571 | 0 | |
| `lawkg`, `openlaw`, `compare_github`, hai bộ nghiệm thu | 407 | 0 | |
| `v90` | 294 | 0 | |
| `research`, phần còn lại | 85 | 0 | |
| Luồng thật từ tệp luật tới hành động | 8 | 0 | |
| `kiem_ban_thu_tren_san_pham.py` | 15 | 0 | Độ chặt không hoàn toàn tương đương bản gốc, theo phiên kiểm độc lập |
| `kiem_doc_lap.py` | 10 | 0 | |
| `kiem_ban_thu.py` | 6 | **7** | Bảy ca cũ, như lượt bàn giao |

Không ca nào bị bỏ qua. `audit_kg`, `do_dev`, `dev_doc_lap`, `go_sua`: mã thoát 0, nội dung như lượt bàn giao, trừ dấu mã và thời gian. `sau_sua` thoát 0 nhưng phần G01 dừng trước khi kiểm. `check_v10` thoát 1: 9 READY, 2 VERIFIED, thuộc bảng v10.1. `git diff --check` và ruff trên `v10`, `lawkg` đạt.

## Đo lại, so với mã bàn giao `1fbeba19…`

| Phép đo | Kết quả |
|---|---|
| So với kienquang, hai bộ đáp án chính sách | Mọi số như cũ, chỉ thời gian khác |
| Giao diện dòng lệnh, việc còn lại (I3), cấu trúc, truy xuất | Như cũ |
| KG so với bảng | Như cũ: đồ thị bằng bảng. Thời gian lần này đo khi máy bận, không dùng |
| Căn cứ trong gói 6.000 ký tự | 101 lên 102 và 81 lên 82; bảng cùng quan hệ tăng đúng như vậy |
| Mẫu quy phạm 5: loại | 45/50 lên 49/50; thứ tự 1/4 lên 3/4; cửa sổ thời gian 0/2 lên 2/2 |
| Mẫu quy phạm 5: sai ít nhất một trường | 17/50 còn 13/50 |
| Mẫu quy phạm 4 | Như cũ |
| Dẫn chiếu giới hạn hoặc loại trừ | 165/174, F1 0,971, như báo cáo của phiên sửa |

**Mẫu 5 không còn là mẫu mù.** Bộ đọc được sửa sau khi xem mẫu này, nên số mới chỉ là hồi quy trên dữ liệu phát triển. Số mù để báo cáo vẫn là 1/4 và 0/2.

**Điểm xấu mới.** Trong bài cài lỗi vào quy phạm, số ca lọt qua không báo gì tăng từ 16 lên 18. Hai ca mới đều thuộc loại sinh được quy tắc kiểm, ở Chỉ thị 2023/2225: Điều 10(1) đảo thứ tự hai sự kiện, Điều 18(10) thay hành động bằng một vật. Trước đây hai quy phạm này không được nhận là thứ tự nên không bị thử. Chưa sửa. Chốt chặn còn lại là người duyệt quy tắc.

## Lỗi phép đo của phép so với kienquang: đã sửa

Chủ dự án đồng ý sửa ngày 24/12/2026. Khi sửa thấy lỗi thứ hai: bộ gác dùng để đo đã học trên chính các hồ sơ đang đo. Con số 0,965 từng nêu chỉ sửa lỗi đầu nên không dùng. Số đúng, sau khi sửa cả hai, trên log sạch là 0,959; bảng đầy đủ ở [ss](../../ss/README.md), kiểm thử ở [nhom_hoc](../../ss/nhom_hoc).

**HD5 có cùng hai lỗi** ở `hd5/do_chon_viec.py`. Chưa sửa, nên số HD5 chưa dùng được cho bài báo.

## Tệp

Đầu ra từng lệnh ở thư mục này, số đọc luật ở `do_luat/`. Các bản khác: `kg/*_f399c612.json`, `ss/quy_tac_cho_san_f399c612.json`, `ss/cach_hieu_kienquang/ket_qua_f399c612.json`, `giao_dien/ket_qua_f399c612.json`, `i3/ket_qua_f399c612.json`. HD5 còn đang chạy lúc viết biên bản này. Bằng chứng của mã bàn giao giữ nguyên.
