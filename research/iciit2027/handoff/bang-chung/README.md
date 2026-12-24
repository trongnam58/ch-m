# Bằng chứng nghiệm thu v10

Mỗi tệp ứng với một dòng trong [bảng nghiệm thu](../NGHIEM_THU_V10.md). Người làm chỉ điền `READY`. Người kiểm tra độc lập chạy lại rồi mới
điền `VERIFIED`.

Đặt trước, từ thư mục gốc của repo:

```powershell
$env:OPENBLAS_NUM_THREADS = 1
$py = "$env:USERPROFILE\.venvs\nsai-compliance\Scripts\python.exe"
```

| Kịch bản | Việc | Thời gian |
|---|---|---|
| `& $py -X utf8 -B research/iciit2027/handoff/bang-chung/truoc_sua.py` | Tái hiện các lỗi trên đúng mã `7eeaa3a`, lấy từ git vào thư mục tạm | 10 giây |
| `& $py -X utf8 -B research/iciit2027/handoff/bang-chung/sau_sua.py` | Cùng các ca trên mã hiện tại, rồi chạy lệnh từ đầu với chính sách thử | 30 giây |
| `& $py -X utf8 -B research/iciit2027/handoff/bang-chung/go_sua.py` | Gỡ từng bản sửa sau hai lần kiểm tra trên bản chép tạm, xem kiểm thử có bắt được không | 1 phút |
| `& $py -X utf8 -B -m pytest -q -p no:cacheprovider research/iciit2027/handoff/bang-chung/kiem_doc_lap.py` | Mười ca của phiên độc lập ĐL01, giữ nguyên | 10 giây |
| `& $py -X utf8 -B research/iciit2027/handoff/bang-chung/dev_doc_lap.py` | Phép kiểm trên dev của ĐL01, giữ nguyên | 20 giây |

Hai kịch bản đầu và kịch bản cuối cần dữ liệu dev, kết quả dev của v9.0 và bản nháp `lawkg` có trên máy. Không kịch bản nào gọi mô hình, không ghi vào `results/`, không in mã hồ
sơ. Mọi quyết định duyệt trong đó là giả lập.

Ba loại đầu vào được phân biệt ở mọi tệp:

- **giả lập**: hồ sơ tổng hợp hoặc quyết định duyệt do kiểm thử đặt ra;
- **phát lại**: câu trả lời của mô hình viết sẵn trong kiểm thử, hoặc bản nháp đã lưu từ trước;
- **mô hình thật**: chưa có lượt nào trong đợt này.
