# R1 · Hồi quy trên mã đóng băng

Người đọc: phiên kiểm độc lập và chủ dự án. Ngày 24/12/2026. `PYTHONHASHSEED=0`, `OPENBLAS_NUM_THREADS=1`, chạy từ gốc repo. Không gọi API, không mở D4, không chạy 3.000 hồ sơ. Số ca đạt không tự nó chứng minh việc đã xong; bằng chứng từng mục nằm ở [bảng nghiệm thu](../../../NGHIEM_THU_V102.md).

## Dấu mã, trước và sau

| | Trước | Sau |
|---|---|---|
| v10 | `1fbeba19226701bbedb4398ae8adc803e074e880b0ddfe6ac2b399884042b8c4` | `1fbeba19226701bbedb4398ae8adc803e074e880b0ddfe6ac2b399884042b8c4` |
| lawkg | `7d1a581a195d9d08b993745d15e070ed31b69587351550aab36f0425a16dfbbb` | `7d1a581a195d9d08b993745d15e070ed31b69587351550aab36f0425a16dfbbb` |
| v90 | `d7ac7623a9dc7bf54ca6bfe5cf094f67224f4a3c0fd1ec9e404a72d70a044194` | `d7ac7623a9dc7bf54ca6bfe5cf094f67224f4a3c0fd1ec9e404a72d70a044194` |
| openlaw | `7b1d433c246e2602e9a931161620101c35b6726b854e4f42e99884ac2ea561bb` | `7b1d433c246e2602e9a931161620101c35b6726b854e4f42e99884ac2ea561bb` |

So với ảnh chụp 2.042 tệp lấy trước khi bắt đầu v10.2: không tệp nào trong `v90/`, `openlaw/`, `data/`, `results/` đổi hay mất. Có 34 tệp đổi: 24 ở `v10/`, 7 ở `lawkg/`, 2 ở `research/compare_github/`, và `GIAO_VIEC_V102.md`. Tệp cuối đổi lúc 01:55 cùng lúc với `CHOT_V102.md`; không tìm thấy lệnh nào của phiên này sửa nó.

Dấu "sau" lấy khi mọi lượt đo đã xong. Ba dấu v10, v90, openlaw do `v10.__main__._audit` tính, dấu lawkg do `lawkg.review.code_digest` tính.

## Bộ thử của dự án

| Phần | Thu thập | Đạt | Trượt | Lỗi thiết lập | Bỏ qua | Mã thoát | Đầu ra |
|---|---:|---:|---:|---:|---:|---:|---|
| `v10/tests`, bốn luồng | 562 | 562 | 0 | 0 | 0 | 0 | `v10_1.txt` … `v10_4.txt` |
| `lawkg`, `openlaw`, `compare_github`, `ca_nghiem_thu`, `phan_vi_du` | 380 | 380 | 0 | 0 | 0 | 0 | `ngoai_v10_380.txt` |
| `v90` | 294 | 294 | 0 | 0 | 0 | 0 | `v90.txt` |
| `research`, trừ `compare_github` và `iciit2027` | 85 | 85 | 0 | 0 | 0 | 0 | `research.txt` |
| Luồng thật từ tệp luật tới hành động, hai luồng | 8 | 8 | 0 | 0 | 0 | 0 | `luong_that_1.txt`, `luong_that_2.txt` |

Các bài cần tệp luật gốc đọc chúng từ `LAW_FILES`. Thiếu biến đó thì chúng bị bỏ qua, nên phải đặt biến khi kiểm lại.

## Kiểm độc lập có sẵn, chạy nguyên trạng

| Lệnh | Mã thoát | Kết quả |
|---|---:|---|
| `kiem_kg_luat/audit_kg.py` | 0 | Chạy hết |
| `kiem_kg_luat/ca_nghiem_thu.py` | 0 | 12 đạt |
| `kiem_kg_luat/kiem_ban_thu.py` | **1** | **7 trượt**, 6 đạt; xem dưới |
| `kiem_ho_so/phan_vi_du.py` | 0 | 14 đạt |
| `kiem_ho_so/do_dev.py` | 0 | 6 câu chính sách khác nhau |
| `kiem_doc_lap.py` | 0 | 10 đạt |
| `dev_doc_lap.py` | 0 | Chạy hết |
| `sau_sua.py` | 0 | Phần G01 dừng ở "Chưa có quyền theo trường"; xem dưới |
| `go_sua.py` | 0 | "Mọi kiểm thử bắt được lỗi của nó" |
| `check_v10.py` | **1** | Bảng v10.1: READY 9 (V01–V05, V07, V09, V10, G01), VERIFIED 2 (V06, V08). Không phải chứng nhận v10.2 |
| `git diff --check` | 0 | Không có lỗi khoảng trắng |

**Bảy ca trượt của `kiem_ban_thu.py`.** Bài này gọi hàm nội bộ `references.citations` của v10.1. Vị trí mà hàm này trả về nay gồm cả danh sách điểm, nên bài cũ nhận về tập rỗng. Tệp gốc giữ nguyên và vẫn bị tính là trượt. Bản thay thế đi qua API hiện tại, giữ đủ độ chặt của bài gốc, là [kiem_ban_thu_tren_san_pham.py](../legal_kg/kiem_ban_thu_tren_san_pham.py): 15/15 đạt. Phiên kiểm độc lập cần tự xét bản thay thế này có tương đương không.

**`sau_sua.py` dừng ở G01.** v10.2 đóng mọi trường cho tới khi có bảng quyền theo trường được duyệt, còn bài cũ không tạo bảng đó. Vì vậy phần G01 của bài cũ **chưa được kiểm** bằng tệp này. Ca tương ứng trên CLI thật ở [giao_dien](../giao_dien/ket_qua.json).

## CLI thật

[chay_cli.py](../giao_dien/chay_cli.py) chạy các lệnh trong thư mục trống; kết quả ở [ket_qua.json](../giao_dien/ket_qua.json). So với lần trước, màn hình có trường bị che vẫn giống hệt nhau với mọi giá trị; khác biệt chỉ ở dòng giải thích đầy đủ hơn và thông báo lỗi có tên tệp. Đường dẫn thư mục cá nhân trong tệp đã được thay bằng `<home>`.

## Lần chạy trước

`truoc_bo_sung/` là đầu ra trên mã trước khi bổ sung (`ba01e96e…`). Trong lượt này, bản chạy đầu của `luong_that.py`, `sinh_quy_pham.py`, `do_can_cu.py` và `do_dot_bien.py` thoát mã 1 vì tôi gọi sai cách hoặc đưa sai thư mục đầu vào. Đã chạy lại đúng cách; kết quả được ghi là của lần chạy đúng.
