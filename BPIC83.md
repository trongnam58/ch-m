# BPIC83 · Việc bạn cần làm

Bản thực nghiệm v8.3 dùng 22 chỉ báo kỹ thuật. **Chỉ bạn mở D4 một lần.** Thử nghiệm với người thật chạy riêng, có thể tổ chức trước hoặc sau D4. Tất cả lệnh dưới đây chạy từ thư mục gốc bằng PowerShell 7 trên máy đã chuẩn bị.

| Việc của bạn | Thời điểm | Xác nhận xong khi |
|---|---|---|
| Kiểm tra lịch sử dùng D4 và chấp thuận kế hoạch | Trước khi mở D4 | Đã lưu phiên bản Git, hai dấu và lịch sử tiếp xúc |
| Tự mở D4 | Khi sẵn sàng, duy nhất một lần | Có biên nhận hoàn thành và kết quả được kiểm tra |
| Phê duyệt và điều phối BPIC83 | Nếu nghiên cứu lợi ích người duyệt | Đã thu phiếu thật, khóa đáp án rồi chấm |
| Kiểm tra trước khi công bố | Sau thu thập | Có số thực chấm, sai lệch, các giới hạn và quyền công bố |

## 1. Trước khi mở D4

- [ ] Đọc [kế hoạch phân tích](research/bpic83/ANALYSIS.md), chốt câu hỏi và cách diễn giải. Tự xác nhận có ai từng xem D4 ở máy, nhánh, bản sao hoặc thử nghiệm cũ nào chưa. Nếu có, ghi rõ lúc nào, xem gì, có dùng để chọn phương pháp hay không. Nếu đã dùng để tinh chỉnh, không gọi kết quả đó là kiểm định trên mẫu chưa từng thấy.
- [ ] Kiểm tra vị trí lưu dữ liệu. Workspace nằm trong thư mục OneDrive. Xác nhận quyền truy cập và đồng bộ phù hợp với dữ liệu. Giữ biên nhận, đầu ra riêng và bản sao lưu ở nơi chỉ người được phép truy cập. Kiểm tra nguồn điện, ổ đĩa, tránh ngủ máy và không chạy đồng thời các phiên bản.
- [ ] Chạy khối sau, lưu kết quả và mã commit riêng với nhật ký nghiên cứu. Dừng nếu mã đã đổi ngoài dự kiến hoặc `Ready` không trả `PASS` và `heldout_read: false`.

```powershell
git status --short --branch
git rev-parse HEAD
Get-FileHash -Algorithm SHA256 -LiteralPath 'research/bpic83/analysis.lock.json'
.\Run-Study83.ps1 -Mode Ready
```

Hai dấu đối chiếu trên máy được lưu riêng ở `$env:USERPROFILE/BPIC83-private/verified-v83.json`. Không tạo lại dấu để vượt kiểm tra.

| Dấu SHA-256 | Giá trị |
|---|---|
| Nguồn v8.3 | `dff508ce5026ba263970d38e812fc83e45c9d980ffb9a352fc017494c328f160` |
| Manifest dev | `745ff9411a8d7064c15f994942da8f31e80b84e6b2e28b2aaadf0e2bd4cfe3a8` |

## 2. Chỉ khi bạn quyết định mở D4

- [ ] Chạy khối dưới **đúng một lần**. Lệnh này mở tập dự trữ. Không dùng lệnh Heldout của v8.0, v8.2 hoặc bản khác. Không cần tự chạy từng baseline. D4 chọn ban đầu 512 hồ sơ. Cỡ mẫu phân tích cuối cùng do bộ nạp tính sau loại trừ.

```powershell
$proof = Get-Content -LiteralPath "$env:USERPROFILE/BPIC83-private/verified-v83.json" -Raw | ConvertFrom-Json
.\Run-V83.ps1 -Mode Heldout -ConfirmHeldout -LockSha256 $proof.source_sha256 -DevSha256 $proof.manifest
```

**Nếu có lỗi hoặc mất điện**, giữ nguyên toàn bộ thư mục, console và các tệp `official-*.json` ở `results/loan/workflow_v83/`. Không xóa biên nhận, không tự chạy lại, không ghi đè. Ghi thời điểm, thông báo lỗi và liệu dữ liệu đã được đọc hay chưa. Điều tra trước khi đánh giá tính hợp lệ của lần chạy.

- [ ] Chỉ khi hoàn thành thành công, lưu riêng `official-attempt.json`, `official-completed.json`, `heldout/manifest.json` và đầu ra các phiên bản liên quan. Kiểm tra số được chấm và xuất bảng bằng lệnh sau. Lệnh `D4Report` chỉ đọc kết quả đã hoàn thành. Lỗi xuất báo cáo không yêu cầu chạy lại thí nghiệm.

```powershell
(Get-Content -Raw -LiteralPath 'results/loan/workflow_v83/heldout/manifest.json' | ConvertFrom-Json).sample
.\Run-Study83.ps1 -Mode D4Report
```

Đọc `results/loan/bpic83_analysis/heldout/index.html`, `SUMMARY.md`, 12 CSV và `figures.pdf`. Lưu `analysis.json` cùng bộ báo cáo. Không đẩy log, mã hồ sơ, hàng đợi, phiếu hay gói dữ liệu nội bộ lên GitHub. Khi cần hỗ trợ phân tích, ưu tiên bản tổng hợp đã được phép chia sẻ.

## 3. Thử nghiệm người duyệt riêng

Kế hoạch đã có ở `$env:USERPROFILE/BPIC83-private/grant.json`. Mỗi người thử có 16 câu dev và 4 câu mô phỏng. **Không cần làm phần này để chạy D4.** Cần hoàn thành nếu muốn báo cáo kết quả trên người thật. Xem [quy trình chi tiết](v83/STUDY.md).

1. Kiểm thẩm quyền chia sẻ dữ liệu, đồng thuận, thiết bị, thời hạn giữ dữ liệu và cách rút lui. Phân vai bằng bí danh, bốc thăm người thử P001–P003. P004 và P005 lập đáp án độc lập. P006 chỉ phân xử bất đồng. Tránh người đã biết câu trả lời. Giữ bảng tên và nhật ký đồng thuận riêng, ngoài repo.
2. Chạy `.\Run-Study83.ps1 -Mode PilotCheck`. Kết quả `MATCH` cho biết nội dung khớp. Chỉ người có thẩm quyền sau khi duyệt mới đổi riêng `"approved": false` thành `"approved": true` trong `grant.json` và lưu bản đã duyệt. Giữ UTF-8 và không sửa các trường khác.
3. Chạy `.\Run-Study83.ps1 -Mode Readers` và lưu riêng `design_sha256`. Các thư mục sau nằm trong `$env:USERPROFILE/BPIC83-private/round01`. Phát riêng HTML đúng bí danh trong `readers` cho P004 và P005. Thu hai JSON đã đồng thuận vào `inbox`, giữ nguyên tên.
4. Chạy `.\Run-Study83.ps1 -Mode Adjudicate`. Nếu `disputes` lớn hơn 0, chỉ phát HTML trong `adjudication` cho P006 và thu JSON vào `inbox`. Nếu không có bất đồng, bỏ qua P006.
5. Chạy `.\Run-Study83.ps1 -Mode Seal`. Lưu riêng `gold_sha256` trước khi phát HTML trong `sealed/forms` cho từng người thử. Mỗi người chỉ nhận phiếu của mình, tối đa 120 giây mỗi câu. Giữ cùng điều kiện và hướng dẫn. Thu JSON đã đồng thuận vào `inbox`. Không điền thay, làm lại hay gộp đợt thiếu phiếu.
6. Chấm một lần sau khi thu đủ. Lưu riêng `report/summary.json` và `report/aggregate.csv`. Không chia sẻ thư mục `private`. Kiểm tra số phiếu hết giờ toàn bộ, mẫu trả lời trùng, bất đồng và trường hợp rút lui.

```powershell
$gold83 = Read-Host 'Nhập gold_sha256 đã lưu ở bước Seal'
.\Run-Study83.ps1 -Mode Score -GoldSha256 $gold83
.\Run-Study83.ps1 -Mode PilotReport
```

## 4. Trước khi nộp bài

- [ ] Hoàn tất [bản thảo](research/bpic83/PAPER.md) với số liệu thực. Giữ dev, D4 và pilot riêng, báo cả kết quả âm và thiếu dữ liệu. Đối chiếu số liệu, nguồn tài liệu, nguồn dữ liệu, phiên bản, phê duyệt và quyền công bố.
- [ ] Muốn tuyên bố phát hiện vi phạm luật thực tế cần có chứng cứ ngoài log và nhãn chuyên môn độc lập. Muốn chứng minh lợi ích chung cho con người cần nghiên cứu xác nhận lớn hơn pilot. Không suy ra hai kết luận này từ D4 kỹ thuật.

## Phần kỹ thuật đã chuẩn bị

Không cần chạy lại dev. `.\Run-Study83.ps1 -Mode DevReport` xác minh hoặc tạo bản tổng hợp dev từ đầu ra đã khóa. `-Mode Audit` tính lại điểm dev trước khi mở D4 và có thể mất vài phút. `-Mode Ready` là bước kiểm tra cuối trước D4. Sau khi đã bắt đầu D4, cổng này chặn mở lại theo thiết kế. Bộ báo cáo dùng Matplotlib theo [requirements bổ sung](research/bpic83/requirements.txt). Chỉ cần cài khi dựng môi trường mới theo [V8.3](V8.3.md). Git chỉ chứa mã và tài liệu, dữ liệu cùng gói tái lập nội bộ được giữ riêng.
