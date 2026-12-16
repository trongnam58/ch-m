# Chạy một phần lần chạy chính thức trên Kaggle (2 key thêm)

Máy local không đủ RAM cho hơn 2 cửa sổ (mỗi cửa sổ ~2,5–3,5 GB). Kaggle (notebook CPU, ~30 GB RAM — kiểm lại thông số
hiện tại trên trang Kaggle) chạy 2 key còn lại song song. Kết quả gộp về `results\cap_official` trên máy.

**Điều kiện để kết quả Kaggle gộp được:** cùng code và cùng dữ liệu đến từng byte → dùng gói do
`tools/kaggle/pack_for_kaggle.py` tạo từ máy này, **không** kéo từ GitHub (git trên Windows đổi xuống dòng → dấu code
`199640a02cf180d2` thành `ab8eb67e5b93b03a`, dấu dữ liệu cũng có thể đổi → `score_cap` từ chối chấm chung).

## 0. Chia việc (không được trùng: hai nơi chạy cùng một cấu hình sẽ ghi đè nhau)

Còn lại (tính tới 24/11): Z (đang chạy dở, key 1), N (gần xong, key 2), và 9 lượt.

| Nơi | Key | Cấu hình |
|---|---|---|
| Máy local, cửa sổ 1 | `CEREBRAS_API_KEY` | Z (tiếp), Z-noProcess, Z-noNotes |
| Máy local, cửa sổ 2 | `CEREBRAS_API_KEY_2` | N (tiếp), Z-noLegal, X lặp 2, Y lặp 3 |
| Kaggle | `CEREBRAS_API_KEY_3` | Z-noMass, Y lặp 2 |
| Kaggle | `CEREBRAS_API_KEY_4` | Z-noHint, X lặp 3 |

Dừng 2 cửa sổ local đang chạy (`Ctrl + C` — an toàn, khoản đang dở chạy lại từ cache) rồi chạy lại với danh sách mới:
```powershell
# cửa sổ 1
.\scripts\run_queue.ps1 -KeyVar CEREBRAS_API_KEY -Jobs "Z","Z-noProcess","Z-noNotes"
# cửa sổ 2
.\scripts\run_queue.ps1 -KeyVar CEREBRAS_API_KEY_2 -Jobs "N","Z-noLegal","X@results\cap_official_rep2","Y@results\cap_official_rep3"
```

## 1. Chuẩn bị (một lần)

1. **2 key Cerebras mới** ở tài khoản khác 2 key hiện tại (cùng tài khoản → dùng chung hạn mức, không nhanh hơn).
2. **Tài khoản Kaggle đã xác minh số điện thoại** (cần để bật Internet cho notebook).
3. **Tạo gói** (ở thư mục dự án, PowerShell):
   ```powershell
   C:\Users\hayab\.venvs\nsai-compliance\Scripts\python.exe tools\kaggle\pack_for_kaggle.py
   ```
   Phải in `OK: … dấu code 199640a02cf180d2 (khớp), không có .env, không có chuỗi giống key` và ghi
   `C:\Users\hayab\nsai_kaggle\nsai_project.zip` (~46 MB). Báo `DỪNG` → không tải lên, gửi thông báo cho người hỗ trợ.

## 2. Tải gói lên Kaggle làm Dataset

1. kaggle.com → **Create → New Dataset**.
2. Kéo thả `nsai_project.zip`. Tiêu đề: `nsai-project`. **Visibility: Private**.
3. **Create**. Kaggle tự giải nén: dataset có thư mục `project/` bên trong.

## 3. Tạo notebook và gắn key

1. **Create → New Notebook**.
2. Bên phải, **Session options**: *Accelerator* = **None** (chỉ cần CPU); **Internet** = **On**.
3. **Add Input** → tab *Your Work* / *Datasets* → chọn `nsai-project`.
4. Menu **Add-ons → Secrets** → **Add Secret** hai lần:
   - Label `CEREBRAS_API_KEY_3`, Value = key mới thứ nhất
   - Label `CEREBRAS_API_KEY_4`, Value = key mới thứ hai

   Bật công tắc gắn cả hai secret vào notebook này. Key chỉ nằm trong Secrets — **không** dán vào ô code.
5. Xoá ô code mẫu, dán **toàn bộ** nội dung `tools/kaggle/kaggle_run.py` vào một ô. Phần `JOBS` ở đầu đã khớp bảng
   mục 0; chỉ sửa nếu chia việc khác.

## 4. Chạy

Nên chạy dạng **Save Version → Save & Run All (Commit)**: chạy nền tới ~12 giờ, tắt trình duyệt cũng không sao, kết
quả nằm ở tab **Output** của phiên bản. (Chạy tương tác bằng nút Run cũng được nhưng phiên có thể tắt khi máy bạn ngủ /
mất mạng; trước khi chạy dạng Commit, kiểm Secrets vẫn được gắn cho notebook.)

Script tự làm theo thứ tự và **dừng ngay** nếu sai:
1. Python ≥ 3.11 · 2. chép dự án sang `/kaggle/working` · 3. khôi phục kết quả phiên trước (nếu gắn) ·
4. `pip install -r requirements.txt` · 5. **kiểm dấu code = 199640a02cf180d2** · 6. nạp key từ Secrets (không in) ·
7. 2 hàng đợi song song (`--min-interval 30 --max-tokens 8000`), còn ERROR thì chờ 30 phút chạy lại, ~11,5 giờ thì
ngừng nhận lượt mới · 8. nén kết quả mỗi 30 phút và lúc kết thúc → `/kaggle/working/nsai_results.zip`.

Mỗi key ~1 cấu hình / ngày (1 triệu token / ngày) → **mỗi phiên Kaggle xong ~1 cấu hình mỗi key**; cần khoảng **2
phiên** (2 ngày) cho bảng mục 0.

## 5. Tải kết quả về sau mỗi phiên

Tab **Output** của phiên bản → tải `nsai_results.zip` về, ví dụ `C:\Users\hayab\nsai_kaggle\phien1.zip`.

**Phiên sau chạy tiếp phần dở:** tạo Dataset mới (Private) từ chính file zip vừa tải, tên `nsai-results-phien1`, rồi
**Add Input** dataset đó vào notebook (giữ cả `nsai-project`) và chạy lại. Bước 3 của script tự chép kết quả cũ vào,
`run_cap_generation` chỉ chạy các khoản còn thiếu / ERROR; câu trả lời đã có trong cache không gọi lại API.

## 6. Gộp về máy

Chỉ chép các cấu hình **Kaggle chạy** (không ghi đè cấu hình máy local đang chạy). PowerShell, ở thư mục dự án:
```powershell
$z = "C:\Users\hayab\nsai_kaggle\phien1.zip"            # file vừa tải
$t = "C:\Users\hayab\nsai_kaggle\giai_nen"; Remove-Item $t -Recurse -ErrorAction SilentlyContinue
Expand-Archive $z -DestinationPath $t
$map = @{ "results\cap_official" = @("Z-noMass","Z-noHint"); "results\cap_official_rep2" = @("Y"); "results\cap_official_rep3" = @("X") }
foreach ($dir in $map.Keys) { foreach ($cfg in $map[$dir]) {
  New-Item -ItemType Directory -Force $dir | Out-Null
  foreach ($f in "predictions_$cfg.json","llm_cache_$cfg.json","run_$cfg.log") {
    $src = Join-Path $t (Join-Path $dir $f)
    if (Test-Path $src) { Copy-Item $src (Join-Path $dir $f) -Force; "đã chép $dir\$f" } } } }
```
Kiểm sau khi gộp (không gọi API):
```powershell
C:\Users\hayab\.venvs\nsai-compliance\Scripts\python.exe -c "import json,glob; [print(f, json.load(open(f,encoding='utf-8'))['code']['sha256']) for f in glob.glob('results/cap_official*/predictions_*.json')]"
C:\Users\hayab\.venvs\nsai-compliance\Scripts\python.exe scripts\run_cap_pipeline.py post --pred-dir results\cap_official --configs X Y --conformance
```
Mọi file phải ghi `199640a02cf180d2`; `post` phải chạy hết và T2 báo 0 vi phạm. `score_cap` sẽ in "Chú ý: … khoản chưa
có dấu dữ liệu" cho các file cũ — bình thường; nếu nó **dừng** vì "phiên bản dữ liệu khác nhau" thì gói Kaggle không
khớp dữ liệu máy — báo người hỗ trợ, đừng dùng `--allow-mixed`.

## 7. Sự cố thường gặp

| Thông báo | Nguyên nhân | Cách xử lý |
|---|---|---|
| `DỪNG: Kaggle đang dùng Python 3.x, cần >= 3.11` | Ảnh Kaggle cũ | Settings → Environment → chọn *Always use latest environment*, chạy lại |
| `DỪNG: không thấy dataset dự án` | Chưa Add Input `nsai-project` | Add Input rồi chạy lại |
| `DỪNG: dấu code … ≠ 199640a02cf180d2` | Dataset không phải gói từ `pack_for_kaggle.py` (VD kéo từ GitHub) | Tạo lại gói, tải lại dataset |
| `secret … trống` / lỗi Secrets | Chưa gắn secret vào notebook | Add-ons → Secrets → bật công tắc cho notebook |
| Log có `401 Wrong API Key` | Key sai | Sửa value trong Secrets |
| Log có nhiều `429` | Hết hạn mức ngày / phút | Bình thường — script tự chờ 30 phút; hết phiên thì chạy tiếp phiên sau |
| Log có `Câu trả lời bị cắt` lặp nhiều lần | `--max-tokens 8000` không đủ | Dừng, báo người hỗ trợ (không tự đổi giữa chừng) |
