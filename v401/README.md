# v4.0.1

Đọc PREREGISTRATION.md trước khi chạy. Giữ nguyên thư mục dev của v4.0 để kiểm tra lại 38 trường hợp cũ và tái lập các phiên bản trước. Phiên bản này dùng Python 3.11, môi trường requirements.txt của dự án, đầu vào như v40/README.md. Dùng PowerShell 7, thư mục bytecode riêng, một luồng cho các thư viện toán học. Dùng dấu khóa ở ngoài gói.

```powershell
python -m v401 --lock-sha256 $pin check
python -m v401 --lock-sha256 $pin dev
python -m v401 --lock-sha256 $pin preflight
```

Chỉ tạo dev một lần. Kết quả ở results/loan/workflow_v401/dev. Đọc sau khi preflight đạt. records.jsonl tách status (theo log), observed (các lần ghi nhận) và supported (cấp hồ sơ). probes là dữ liệu chẩn đoán ngoài phạm vi chính. Không tự suy ra tư cách pháp lý. Biên nhận receipt chỉ chứng minh bản ghi khớp. Danh sách nguồn xác nhận độc lập hiện trống. Chức năng screen nhận tệp Parquet khác với --log, --input-sha256, --output, --neural tùy chọn, --receipt và --receipt-sha256 nếu cần.

Tệp stress.json có scenarios cho mỗi seed, pooled_selected cho nhóm hồ sơ bị tác động, clean_by_rule cho từng mã. Xem số đếm cùng mẫu số. Xem regressions.json để kiểm tra 38 lỗi cũ. Mô hình chỉ chạy truy vấn khi có khóa thiếu. retrieval.json đo riêng truy hồi khi cố ý che khóa. Gợi ý không làm thay đổi quyết định hoặc đường chứng cứ.

Chỉ khi có quyền xem mã hồ sơ, dùng lệnh reserve-ids để ghi V4.0.1-cohort.json tại gốc repo. Lưu dấu băm tệp riêng và commit biên bản trước khi mở. Lệnh này kiểm dấu băm của tệp nguồn và chỉ giải mã cột định danh. Tuyệt đối không dùng nó thay cho phép chạy heldout. heldout-test và verify-heldout yêu cầu --commitment-sha256 cùng --review-protocols như bản v4.0. Kết quả được giữ riêng. Pilot BPIC401 có gói và khóa riêng.
