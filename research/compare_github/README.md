# v9.0 và bộ kiểm của kienquang/neuron_symbolic_MDE

So **bộ kiểm** với bộ kiểm, tại commit `1310a41` của họ. Bộ kiểm của họ luôn nhận đúng định nghĩa quy tắc của họ, nên phép so này không đo bước dịch luật thành quy tắc, phần họ làm được còn v8.9 thì không. Mọi dữ liệu ở đây đều đã được xem trước, nên các số chỉ mô tả. Offline, không đọc D4. Chạy ngày 22-12-2026.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$events = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
& $py -X utf8 -B -m research.compare_github.compare errors                  # khoảng 5 phút
& $py -X utf8 -B -m research.compare_github.compare items --events $events  # dưới 1 phút
& $py -X utf8 -B -m research.compare_github.compare speed                   # dưới 1 phút
```

Kết quả nằm ở `results/loan/workflow_v90/compare/` (không theo dõi bằng Git). Cần chạy `python -m v90 dev` trước, và chép bốn tệp mã của họ vào `downloads/` như [upstream.py](upstream.py) ghi.

## 1. Nhật ký có lỗi, 125 hồ sơ dev

Nhãn chuẩn là kết luận SQL của ta trên log sạch. Hai bên hiểu R12 khác nhau: ta chỉ tính cuộc gọi đã hoàn tất, họ tính mọi dòng. Hàng "cùng quy ước R12" bỏ các dòng gọi chưa hoàn tất trước khi đưa R12 cho họ. **Đây là hàng nên dùng khi so sánh.**

| Lỗi | Bộ kiểm | Độ phủ | Tỉ lệ sai | Vi phạm: chính xác | Vi phạm: thu hồi |
|---|---|---:|---:|---:|---:|
| F1–F9 | kienquang, nguyên trạng | 83,65% | 13,33% | 52,4% | 45,3% |
| | **kienquang, cùng quy ước R12** | **84,64%** | **10,34%** | **62,3%** | **68,4%** |
| | v8.9, mức đặt 0,5% | 59,52% | 0,48% | 98,0% | 56,6% |
| | **v9.0, mức đặt 0,5%** | **78,2%** | **0,38%** | **98,5%** | **71,0%** |
| F10–F18 | kienquang, nguyên trạng | 100% | 14,54% | 51,9% | 55,6% |
| | **kienquang, cùng quy ước R12** | **100%** | **9,66%** | **63,0%** | **87,8%** |
| | v8.9, mức đặt 0,5% | 82,25% | 0,60% | 98,4% | 79,8% |
| | **v9.0, mức đặt 0,5%** | **82,3%** | **0,58%** | **98,6%** | **80,3%** |

- v8.9 sai ít hơn nhiều: khoảng 22 lần ở F1–F9 và 16 lần ở F10–F18.
- Bộ kiểm của họ kết luận nhiều hơn và **tìm được nhiều vi phạm hơn**. Đổi lại, khoảng 4 trong 10 cảnh báo vi phạm của họ là nhầm; ở v8.9 là khoảng 2 trong 100.
- Không được viết rằng v8.9 tìm vi phạm đầy đủ hơn. Chênh lệch thu hồi có lợi cho v8.9 ở hàng "nguyên trạng" chỉ do R12.
- Các quy tắc khác vẫn có thể lệch định nghĩa. Chưa có khoảng tin cậy cho hàng "cùng quy ước R12".

## 2. 200 mẫu R01–R22 mà họ công bố

| Nhóm | Số mẫu | Bộ kiểm của họ khớp nhãn | v8.9 kết luận | v8.9 khớp nhãn |
|---|---:|---:|---:|---:|
| Thật, thuộc dev của ta | 75 | 75 | 75 | 70 |
| Thật, ngoài dev | 61 | 61 | 56 | 46 |
| Bị sửa hoặc tổng hợp | 64 | 64 | 10 | 10 |
| Tổng | 200 | 200 | 141 | 126 |

- **Bộ mẫu này không xếp hạng được hai bộ kiểm.** Với đúng quy tắc, bộ kiểm của họ khớp 200/200, nên nhãn trùng hoàn toàn với cách hiểu quy tắc của họ. Số 178/200 họ công bố là của cả quy trình, khi LLM phải tự sinh quy tắc.
- Cả 15 chỗ v8.9 khác nhãn đều do định nghĩa: v8.9 trùng SQL của ta ở mọi mẫu có kết luận. R12 (4 mẫu) do cuộc gọi chưa hoàn tất; R16 (2) do ta xét từng offer; R11 và R22 (9) do ta không áp dụng quy tắc khi không còn offer nào mở lúc hủy hồ sơ.
- 64 mẫu bị sửa hoặc tổng hợp mang mã hồ sơ không có trong log và thiếu `EventID`, `OfferID`, vòng đời. V8.9 cần các trường này nên bỏ ngỏ 54 mẫu. Nó không kết luận sai mẫu nào trong nhóm.
- 136 mẫu thật được đối chiếu từng dòng với log gốc rồi lấy lại các trường thiếu, nên v8.9 có nhiều dữ liệu hơn tệp mẫu. 75 mẫu dev là hồ sơ đã dùng để huấn luyện mô hình phát hành.
- 100 mẫu bẫy R23–R30 nằm ngoài 22 quy tắc. V8.9 không xử lý loại này nên không chấm.

## 3. Tốc độ

125 hồ sơ dev, 22 quy tắc mỗi hồ sơ, một tiến trình, trung vị ba vòng trên cùng máy: v8.9 **2,2 ms** mỗi hồ sơ, bộ kiểm của họ **58,4 ms**. Chỉ tính bộ kiểm; không tính nạp dữ liệu, gọi LLM hay viết giải thích. Bộ kiểm của họ làm việc trên khung pandas, nên con số này nói về cách cài đặt, không nói về phương pháp.
