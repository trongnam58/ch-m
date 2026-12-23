# Hàng đợi "nên kiểm trước" không có R06

R06 bị loại khỏi việc chấm từ trước khi có kết quả, nhưng câu trả lời tổng quan của v9.0 vẫn xếp nó vào danh sách "nên kiểm trước". Vị trí đó chưa từng được đo. Thư mục này chạy đúng dòng lệnh của v9.0, chỉ khác là R06 đứng ngoài danh sách và người hỏi được báo điều đó.

```powershell
& $py -X utf8 -B -m research.queue_without_r06 ask --person User_118 --case Application_1000158214 --question "Tổng quan hồ sơ?"
```

Mã của `v90/` không đổi, `python -m v90 ask` vẫn chạy như cũ. Hỏi riêng "R06 đạt không?" vẫn được trả lời như cũ. Bảng xếp hạng đã công bố vốn không tính R06, nên không số nào thay đổi.
