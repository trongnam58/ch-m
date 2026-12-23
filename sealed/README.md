# Lượt chạy D4 một lần: v9.0, lớp cách hiểu luật, rồi v8.8

D4 là 512 hồ sơ đã khóa từ đầu, chỉ chủ đề tài được mở và chỉ mở một lần. Thư mục này nối hệ thống chính
v9.0 (`v90/`) và lớp cách hiểu luật (`openlaw/`) vào lượt đó. Mã của `v90/`, `openlaw/` và `v88/` giữ nguyên.

## Các bước

Chạy từ gốc của nhánh `development/v9.0`. Cả ba lệnh đều offline, không gọi API.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"

& $py -X utf8 -B -m sealed rehearse     # 1. diễn tập trên 512 hồ sơ External, in dấu mã. Không đọc D4
& $py -X utf8 -B -m sealed check        # 2. kiểm mọi cổng, in dấu mã và RAM trống. Không đọc D4
& $py -X utf8 -B -m sealed owner --confirm-d4 --seal <dấu mã>   # 3. MỞ D4, chỉ chủ đề tài chạy
```

Trước bước 3: đẩy nhánh lên GitHub để chứng minh mã và giả thuyết có trước khi mở; cắm sạc; tạm dừng OneDrive;
đóng ứng dụng để còn ít nhất 5 GB RAM trống. Không chạy riêng chế độ Heldout của `Run-Study88.ps1` hay
`Run-Study841.ps1`: chúng mở D4 theo đường cũ.

Phần v9.0 và `openlaw` mất khoảng 27 phút với `--workers 3` khi diễn tập. Phần v8.8 lâu hơn và chưa đo được trước.
Sửa bất kỳ tệp `.py` nào trong `sealed/`, `v90/`, `openlaw/`, `src/`, `research/` hay các thư mục `v…` cũ thì dấu mã
đổi và phải diễn tập lại.

## Thứ tự và khi bị ngắt

1. Ghi phiếu mở `results/loan/sealed/attempt.json` cùng dấu của toàn bộ mã.
2. Chấm v9.0 (cạnh v8.9 và SQL), rồi `openlaw`. Kết quả nằm trong `results/loan/sealed/heldout/`.
3. Chạy v8.8 và chuỗi cũ mà nó bọc, trong tiến trình riêng, với phiếu riêng.

Mã chính chạy trước vì chuỗi cũ làm việc lâu trên D4 trước khi v8.8 chấm được; nó hỏng thì số của v9.0 vẫn còn.
Bị ngắt ở bước 2: chạy lại đúng lệnh cũ, chỉ được với đúng dấu mã cũ. Phép chấm tất định và chưa có số nào của
phần dở được ghi ra. Bước 3 đã bắt đầu thì không chạy lại, dù hỏng. RAM trống dưới 5 GB: bước 3 tự hoãn, chạy lại
lệnh cũ khi đủ RAM.

## Phép đo

- Hồ sơ: qua bộ đọc cũ của v5.2, đối chiếu cam kết lấy mẫu `V4.0.1-cohort.json`, bỏ hồ sơ không đủ điều kiện và hồ
  sơ gần trùng với dev. Số còn lại ít hơn 512.
- Log sạch đo trên mọi hồ sơ còn lại; lỗi và vi phạm cài thêm trên 300 hồ sơ đầu theo thứ tự băm cố định.
- Vai trò, bất biến, phụ thuộc và mô hình phát hành lấy từ 125 hồ sơ dev. Không học gì từ D4.
- Giả thuyết và ngưỡng: `v90/protocol.py`, `openlaw/protocol.py`, không đổi so với lượt External.

## Phải nói trong bài báo

- Vai trò suy từ dev, nên người chỉ xuất hiện trong D4 không có vai trò và không có góc nhìn. External thì học vai
  trò từ 125 hồ sơ External khác, nên số theo quyền của hai lượt không so trực tiếp được.
- H3 của v9.0 và L1 của `openlaw` đã không đạt trên External. Chúng được giữ nguyên, không sửa để đạt.
- Tệp D4 được đọc hai lần trong cùng một lượt đăng ký trước: một lần cho v9.0, một lần cho chuỗi cũ.
- Lượt diễn tập dùng hồ sơ External đã biết. Số của nó không phải kết quả.
