# Nhãn SQL có làm đúng điều quy tắc viết không?

Nhãn để chấm v9.0 do SQL của chính dự án sinh ra. Phép thử này viết lại 22 quy tắc lần thứ hai và so hai bản.

```powershell
& $py -m pip install -r requirements-dev.txt                     # có pm4py
& $py -X utf8 -B -m research.second_check.compare                # 125 hồ sơ dev
& $py -X utf8 -B -m research.second_check.compare --copies 24    # thêm khoảng 3.000 log bị sửa ngẫu nhiên, khoảng một phút
```

[second.py](second.py) được viết từ lời quy tắc tiếng Anh và định nghĩa DECLARE, trước khi mở mã SQL. PM4Py quyết định mẫu DECLARE có thỏa hay không; mã chỉ chọn offer, khung thời gian và điều kiện dữ liệu. File được giữ nguyên như lần chạy đầu, có kiểm thử so mã băm. Vì vậy nó không theo định dạng chung của repo.

**Không gọi đây là kiểm chứng độc lập hay ý kiến chuyên gia.** Người viết là một trợ lý AI, cũng loại trợ lý đã giúp xây hệ thống. Trước khi viết nó đã biết ba quy ước từ ghi chú dự án: chỉ tính cuộc gọi hoàn tất (R12), xét R16 theo từng offer, R11 và R22 không áp dụng khi không còn offer mở. Hai bản cùng đọc một lời quy tắc, nên quy tắc sai thì cả hai cùng sai.

## Kết quả, 23-12-2026

Phép so hỏi "có vi phạm hay không", trên các cặp mà SQL có kết luận.

| So trên | Trùng | Vi phạm cả hai cùng thấy | Vi phạm thêm |
|---|---:|---:|---:|
| 125 hồ sơ dev, chỉ theo lời quy tắc | 2.539/2.625 (96,72%) | 165/251 | 0 |
| 125 hồ sơ dev, thêm quy ước đã ghi trong dự án | 2.625/2.625 | 251/251 | 0 |
| Log bị sửa ngẫu nhiên, cả 22 quy tắc | 64.599/64.731 (99,80%) | 7.352/7.437 | 47 |

SQL không kết luận ở 1.269 cặp của log bị sửa; các cặp đó không tính. Phép so trên log bị sửa được thêm sau khi đã đọc SQL, còn `second.py` không đổi.

## Quy ước mà lời quy tắc không nói

| Quy tắc | SQL đang chọn | Ảnh hưởng |
|---|---|---|
| R12 | Cuộc gọi bị bỏ dở không tính là đã gọi | **85 trong 251 vi phạm dev** chỉ có vì quy ước này |
| R15, R16, R22 | "Ngày" là 24 giờ, không phải ngày lịch | 1 vi phạm dev (R16, hủy sau 30 ngày 11 giờ) |
| R20 | Hồ sơ không có sự kiện tạo thì coi như chưa ghi số tiền | Không ảnh hưởng dev; 67 cặp ở log bị sửa |
| R11, R22 | Offer đã được nhận thì không cần hủy; xét từng lần hủy hồ sơ | Không ảnh hưởng dev; 45 cặp |
| R06, R14 | Chỉ tính offer được nhận, không tính mọi offer | Không ảnh hưởng dev; 20 cặp |

Hai quy ước đầu đã ghi trong [phiếu chuyên gia](../expert/README.md). Ba quy ước sau chỉ lộ ra nhờ phép so này. Chưa tìm thấy lỗi nào của SQL. Khi trích con số 100%, phải kèm câu "sau khi thống nhất hai quy ước".
