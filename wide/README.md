# Chạy v9.0 trên diện rộng BPIC 2017

Chấm bản v9.0 đã khóa trên hồ sơ BPIC 2017 ngoài D4. Offline, không cần API key. Dừng giữa chừng thì chạy lại đúng lệnh cũ là tiếp tục.

| Phần | Hồ sơ mới | Đo gì | Thời gian, 3 tiến trình |
|---|---|---|---|
| `clean` | 29.520 | log sạch, thiếu quyền, tám kiểu mất sự kiện | khoảng 1–1,5 giờ |
| `errors` | 3.000 | lỗi F1–F18, vi phạm cài thêm | khoảng 2,5 giờ |

Thời gian suy từ một lô của mỗi phần, chưa chạy trọn lần nào. Mỗi tiến trình dùng tới 1,5 GB RAM: 3 tiến trình cần khoảng 6 GB trống. Thiếu RAM thì dùng `--workers 1` hoặc `2`.

## Chuẩn bị

Cần Windows, Git, Python 3.11. Chạy trong PowerShell:

```powershell
git clone -b development/v9.0-wide <địa chỉ repo> v90-wide
cd v90-wide
Expand-Archive <đường dẫn>/du-lieu-dien-rong.zip -DestinationPath . -Force
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Git không chứa dữ liệu. Xin chủ đề tài tệp `du-lieu-dien-rong.zip`, gồm:

| Tệp | Giải nén vào |
|---|---|
| `dev.parquet` | `results/loan/qa_v2_dev/` |
| cả thư mục `dev` của v9.0 | `results/loan/workflow_v90/dev/` |
| `benchmark_items.json` | `downloads/loan_sources/Kienquang_1310a41/` |
| `bpic2017_events.parquet` | `data/interim/` |

Phải dùng thư mục `dev` trong tệp zip, đừng tự chạy lại `python -m v90 dev`: mô hình học trên máy khác có thể lệch vài chữ số cuối, chương trình sẽ từ chối. Đừng tự mở `bpic2017_events.parquet` để xem hồ sơ, vì trong đó có cả D4.

## Chạy

Xong phần đầu mới chạy phần sau.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv\Scripts\python.exe -X utf8 -B -m wide clean  --workers 3 --events data/interim/bpic2017_events.parquet
.\.venv\Scripts\python.exe -X utf8 -B -m wide errors --workers 3 --events data/interim/bpic2017_events.parquet
```

Mỗi phần chấm lại hồ sơ External trước. Ra khác số đã công bố thì dừng ngay và in chỗ lệch; khi đó đừng dùng kết quả, gửi lại dòng lỗi. Khớp thì mới chấm hồ sơ mới.

Mỗi lô của `errors` mất khoảng 25 phút, nên lâu mới in dòng đầu tiên. Máy nhiều nhân và nhiều RAM thì tăng `--workers`.

Gửi lại hai thư mục `results/loan/wide/clean` và `results/loan/wide/errors`. Báo cáo là `REPORT.md` trong mỗi thư mục.

**Không làm:** không chạy `python -m sealed owner` hay chế độ `Heldout` nào ở nhánh khác. Các lệnh đó mở 512 hồ sơ D4, chỉ được mở một lần, bởi chủ đề tài. Không sửa mã trong lúc chạy.

## Cách đo

- D4 bị loại theo mã hồ sơ trước khi đọc sự kiện, đối chiếu với cam kết lấy mẫu. Hồ sơ ngoài danh sách cho phép bị từ chối.
- Thứ tự hồ sơ như lượt External: 125 hồ sơ đầu để đề xuất vai trò, 1.000 hồ sơ kế tiếp đã chấm ở External, còn lại là mới. Kết quả chỉ tính trên hồ sơ mới.
- Mô hình, bất biến và phụ thuộc lấy từ 125 hồ sơ dev. Không học thêm gì.
- Chấm bằng chính mã của `v90/`. `wide/` chỉ chia lô, cộng số và viết báo cáo.
- Tiêu chí lấy nguyên của v9.0, chốt ngày 23-12-2026 trước khi chạy ([protocol.py](protocol.py)).

## Khi viết bài báo

- Đây là **kết quả mở rộng, không phải kiểm chứng độc lập**: v6.0–v6.5 và v8.0 đã xử lý nhóm hồ sơ này ở dạng số gộp. External và D4 mới là lượt kiểm chứng.
- Tiêu chí không đạt thì ghi là không đạt, không chỉnh v9.0 theo số này.
- Lỗi F1–F18 và vi phạm cài thêm sinh theo lô 300 hồ sơ. Mỗi lô mượn sự kiện từ 300 hồ sơ đó và 700 hồ sơ External, đúng cỡ và cách sinh của lượt External.
- Không đo ở đây: H8 (số bit lộ), H9 (phần bị giấu) và lớp `openlaw`.
