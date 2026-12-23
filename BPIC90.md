# BPIC 2017 · v9.0 · Phục hồi sự kiện mất, báo vi phạm không kèm bằng chứng, bớt trấn an sai

V9.0 thêm ba phần vào [v8.9](docs/nen-tang/V8.9.md), giữ nguyên cách làm của v8.9 ở những chỗ khác:

1. **Phục hồi.** Suy lại sự kiện bị mất từ dấu vết ghi cùng thời khắc, rồi mới kiểm.
2. **Báo vi phạm.** Vai trò được quản trị viên duyệt có thể biết một quy tắc có bị vi phạm hay không, mà không được xem bằng chứng.
3. **Bớt trấn an sai.** Không nói "nghiêng về đạt" khi bằng chứng bị giấu hoặc khi nhật ký kiểm ra không đạt.

Mọi lệnh đều offline, trừ `Live`. Không lệnh nào trong nhánh này đọc D4; D4 đã được mở một lần, xem [kết quả](#kết-quả-d4). Đáp án để chấm là kết luận SQL trên log sạch, thấy hết: một chuẩn kỹ thuật, không phải kết luận pháp lý. Lý do thiết kế nằm trong [tài liệu thiết kế](docs/superpowers/specs/2026-12-23-phuc-hoi-va-bao-vi-pham-design.md). Việc còn lại của chủ dự án nằm trong [VIEC-CAN-LAM.md](VIEC-CAN-LAM.md).

## Chạy

```powershell
.\Run-Study90.ps1 -Mode Test        # kiểm thử, khoảng 3 phút
.\Run-Study90.ps1 -Mode Dev         # 125 hồ sơ dev, khoảng 9 phút; ghi mô hình phát hành
.\Run-Study90.ps1 -Mode Verify      # đối chiếu tệp, in dấu mã
```

Kết quả nằm ở `results/loan/workflow_v90/<dev|external|live|desk>/`; Git không theo dõi thư mục này. `Dev` dừng nếu không tái lập được số v8.9 đã công bố. Dữ liệu cần chép sang máy khác nằm trong [README.md](README.md). `External` cần mô hình do `Dev` ghi. Mô hình v8.9 đã công bố nằm sẵn trong `v90/base/release.json`.

Ngày 23-12-2026 mã được gom từ các thư mục phiên bản cũ vào một gói `v90/`. Cách tính không đổi: chạy lại `Dev` ra đúng mô hình và các bảng cũ. Riêng số bit của kẻ đoán lệch ở chữ số thập phân thứ năm, vì mã cũ duyệt một tập hợp không có thứ tự; nay đã sắp xếp nên chạy lại luôn ra cùng số.

Hai lượt của chủ dự án:

```powershell
.\Run-Study90.ps1 -Mode External                  # một lần duy nhất, offline, ước 20–40 phút
.\Run-Study90.ps1 -Mode Live -ConfirmExternal     # tối đa 140 lượt gọi Cerebras bằng khóa của bạn
```

`External` chấm cả v8.9 và v9.0 trên cùng hồ sơ, nên không cần chạy External của v8.9. Lượt này dùng 125 hồ sơ để đề xuất vai trò (bằng dev, vì càng nhiều hồ sơ thì vai trò đề xuất càng rộng), 1.000 hồ sơ để đo log sạch, 300 trong số đó để đo lỗi. Các hồ sơ này không phải chưa từng thấy: v6.0–v6.5 và v8.0 đã xử lý chúng ở dạng số gộp.

### Hỏi thử và cấp quyền nghe kết quả

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -B -m v90 policy          # đề xuất vai trò; đọc và sửa desk/policy.json
& $py -X utf8 -B -m v90 approve
& $py -X utf8 -B -m v90 grants          # phiếu trống: vai trò nào được nghe về quy tắc nào
#   ghi mã quy tắc vào results/loan/workflow_v90/desk/grants.json, ví dụ "VT4": ["R07"]
& $py -X utf8 -B -m v90 approve_grants
& $py -X utf8 -B -m v90 ask --person User_118 --case Application_1000158214 --question "R07 đạt không?"
& $py -X utf8 -B -m v90 audit
```

```text
R07 chưa rõ.
Đây là kiểm tra kỹ thuật trên nhật ký, chưa phải kết luận pháp lý.
Bộ kiểm đọc toàn bộ nhật ký, chốt một lần: R07 đạt hoặc không áp dụng.
```

Không có phiếu được duyệt thì dòng cuối không xuất hiện. Sửa chính sách là phiếu mất hiệu lực. Tệp `desk/fixed.json` chứa các câu đã trả lời, hãy bảo vệ nó như dữ liệu hồ sơ. Lệnh `ask` tin tên người ở dòng lệnh; muốn dùng thật phải đặt đăng nhập phía trước.

## Kết quả dev

Mỗi ô là **độ phủ / tỉ lệ sai**. Số dev là mô tả: thiết kế và ngưỡng được chọn trên dev.

Bảng chính, tám quy tắc có vi phạm thật trong dev (R05, R07, R09, R12, R15, R16, R17, R20). R05 và R09 có cùng nhãn ở cả 125 hồ sơ, nên thực chất là bảy quy tắc khác nhau; bảng này đếm cả hai:

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 100,0% / 0,00% | 69,2% / 23,68% | 71,0% / 11,12% | 87,7% / 3,18% | 53,6% / 27,94% | 62,9% / 18,43% |
| v8.9 | 98,4% / 0,00% | 44,0% / 0,00% | 57,7% / 1,19% | 81,8% / 1,49% | 27,9% / 1,20% | 39,1% / 1,13% |
| **v9.0** | 97,1% / 0,00% | 49,5% / 0,00% | 77,4% / 0,93% | 81,9% / 1,43% | 41,0% / 0,95% | 45,9% / 1,02% |
| v9.0 và câu trả lời của bộ kiểm | 97,1% / 0,00% | 98,8% / 0,00% | 77,4% / 0,93% | 81,9% / 1,43% | 77,7% / 1,09% | 82,1% / 1,59% |

Cả 21 quy tắc:

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| v8.9 | 99,4% / 0,00% | 54,2% / 0,00% | 59,5% / 0,48% | 82,3% / 0,60% | 34,6% / 0,39% | 47,1% / 0,38% |
| **v9.0** | 98,8% / 0,00% | 45,5% / 0,00% | 78,2% / 0,38% | 82,3% / 0,58% | 37,4% / 0,43% | 40,4% / 0,47% |
| v9.0 và câu trả lời của bộ kiểm | 98,8% / 0,00% | 99,5% / 0,00% | 78,2% / 0,38% | 82,3% / 0,58% | 78,4% / 0,44% | 82,4% / 0,64% |

Tốt lên:

- **Phủ tăng, tỉ lệ sai gần như giữ nguyên.** Ở F1–F9 thêm 19,7 điểm trên tám quy tắc. Khi tính R05 và R09 một lần, tỉ lệ sai ở thiếu quyền + F1–F9 **tăng** từ 0,62% lên 1,05%. Tỉ lệ sai trên mọi câu kết luận của 21 quy tắc từ 0,34% đến 0,46% ở các tình huống có lỗi.
- **Chịu được sự kiện mất cùng lúc.** Mất ba thời khắc: sai 0,17% so với 1,44% của v8.9. Mất phần cuối nhật ký, kiểu không học: 0,30% so với 3,02%.
- **Không bỏ qua vi phạm mà nhật ký có ghi.** Với 463 vi phạm cài thêm trên log đủ, v9.0 nêu ra 90% (v8.9: 10%) và không trấn an trường hợp nào (v8.9: 57%).

Xấu đi, cần nêu khi viết bài:

- **Nhiều vi phạm bị nói đạt hoặc không áp dụng hơn:** ở thiếu quyền + F1–F9 từ 10 lên 108 trên 15.575, ở F1–F9 từ 125 lên 157. 100 trong 108 đến từ F6 (một sự kiện bị ghi hai lần với trạng thái mâu thuẫn), và tất cả đều ở R12. Đổi lại, số vi phạm bị nói "nghiêng về đạt" giảm từ 2.188 xuống 123.
- **Kết luận nhầm là không đạt ở lỗi F4:** 89 câu, v8.9 không có câu nào.
- **Thiếu quyền, cả 21 quy tắc: phủ giảm từ 54,2% xuống 45,5%.** Phần mất là các câu "đạt" ở quy tắc chưa ai từng vi phạm, nói ra khi không thấy bằng chứng. Đó là chủ ý.
- **Dự đoán "nghiêng về" ở F10–F18 kém đi:** đúng 78,7% so với 95,7%, và 20% đầu hàng đợi chứa 72,6% vi phạm so với 89,6%. Bộ lỗi này đổi giá trị thành 0, nên nhật ký trông như có vi phạm thật.
- **Vi phạm chỉ làm thiếu một sự kiện vẫn khó thấy:** khi thiếu quyền, v9.0 nêu ra 11% so với 23% của v8.9. Nó trông giống hệt một bản ghi bị mất.
- **Mất trọn nguồn O:** không hơn v8.9. **Mất trọn một offer (F15):** đủ quyền thì ít câu sai hơn v8.9 (54 so với 68), thiếu quyền thì nhiều hơn (39 so với 29).
- **Ngân sách 0,25% không dùng được:** phủ thấp hơn v8.9 (mức 0,5%) ở mọi tình huống, chỉ trừ F1–F9 khi tính cả 21 quy tắc.

### Câu trả lời của bộ kiểm làm lộ bao nhiêu

Đây là **tiết lộ có kiểm soát**, không phải không lộ. Đo với một kẻ đoán biết chính sách và đã học từ hồ sơ khác, được nghe cả tám quy tắc:

| Nhật ký | Ba câu | Hai câu, `quiet: true` |
|---|---|---|
| log sạch | 2,26 bit mỗi góc nhìn | 0,99 bit |
| log hỏng | 3,53 bit | 1,46 bit |

Lợi nhất cho kẻ đoán: đoán đúng `O_Cancelled` có xảy ra hay không tăng từ 83,1% lên 91,1% trên dev, và tới 99,2% trên External, 99,7% trên D4 (từ 88 xuống 2 lần đoán sai trong 598). Dùng hai câu thì còn 44 lần sai trong 598. Vì vậy với log sạch, ba câu gần như nói ra việc offer có bị hủy hay không. Kẻ đoán giỏi hơn có thể biết thêm nhiều hơn. Nên duyệt càng ít cặp vai trò và quy tắc càng tốt.

Phần trả lời riêng của người hỏi thì không đổi khi phần bị giấu bị sửa: 0/3.092 lần.

## Kết quả External

Chạy một lần ngày 23-12-2026, mã `d7ac7623…`. Mỗi ô là độ phủ / tỉ lệ sai. **Đạt 10/11 giả thuyết.**

Tám quy tắc có vi phạm thật:

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 100,0% / 0,00% | 51,2% / 30,62% | 70,6% / 11,87% | 89,1% / 3,20% | 40,5% / 43,65% | 47,6% / 30,05% |
| v8.9 | 99,5% / 0,00% | 31,2% / 0,14% | 58,5% / 1,26% | 84,0% / 0,86% | 19,0% / 2,28% | 28,3% / 0,60% |
| v9.0, mức đặt 0,5% (chính) | 98,1% / 0,00% | 44,0% / 0,09% | 79,1% / 1,17% | 84,7% / 0,95% | 38,1% / 1,30% | 41,9% / 0,66% |
| v9.0 và câu trả lời của bộ kiểm | 98,1% / 0,00% | 98,1% / 0,04% | 79,1% / 1,17% | 84,7% / 0,95% | 79,6% / 1,42% | 84,8% / 1,04% |

Cả 21 quy tắc:

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 100,0% / 0,00% | 50,5% / 24,52% | 66,9% / 8,29% | 89,0% / 4,65% | 36,6% / 32,24% | 46,7% / 26,06% |
| v8.9 | 99,8% / 0,00% | 36,4% / 0,05% | 59,9% / 0,50% | 83,9% / 0,35% | 23,2% / 0,75% | 32,5% / 0,21% |
| v9.0, mức đặt 0,5% (chính) | 99,3% / 0,00% | 32,3% / 0,05% | 78,9% / 0,47% | 84,2% / 0,38% | 27,4% / 0,73% | 29,5% / 0,38% |
| v9.0 và câu trả lời của bộ kiểm | 99,3% / 0,00% | 99,1% / 0,02% | 78,9% / 0,47% | 84,2% / 0,38% | 79,2% / 0,57% | 84,2% / 0,42% |

- **H3 không đạt:** ở thiếu quyền + F10–F18, cận trên của Δ tỉ lệ sai so với v8.9 là 0,27 điểm, ngưỡng là 0,25. 17 trong 27 câu sai tăng thêm nằm ở F15 (mất trọn một offer).
- **Vi phạm bị nói đạt hoặc không áp dụng tăng**, tám quy tắc: từ 356 lên 565 ở F1–F9, từ 54 lên 440 khi thêm thiếu quyền.
- **H10 đạt** (83,2% ở F10–F18), dù không đạt trên dev.
- **Mức 1% chỉ đúng khi tính cả 21 quy tắc.** Riêng tám quy tắc có vi phạm, tỉ lệ sai là 1,17% ở F1–F9 và 1,30% khi thêm thiếu quyền.
- **Phủ khi thiếu quyền thấp hơn dev ở mọi phương pháp**, vì các vai trò đề xuất từ mẫu External được xem ít loại sự kiện hơn.

## Kết quả D4

D4 là 512 hồ sơ để niêm phong đến cuối. Chủ dự án mở đúng một lần ngày 23-12-2026, bằng đúng mã, giả thuyết và mô hình đã khóa trước đó (mã v9.0 `d7ac7623…`). Không hồ sơ nào bị loại. Log sạch đo trên 512 hồ sơ, lỗi cài thêm trên 300 hồ sơ. Vai trò, bất biến, phụ thuộc và mô hình lấy nguyên từ 125 hồ sơ dev. **Đạt 10/11 giả thuyết.**

Tám quy tắc có vi phạm thật:

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 100,0% / 0,00% | 66,1% / 22,27% | 71,7% / 12,08% | 89,4% / 3,71% | 51,7% / 30,60% | 61,3% / 21,35% |
| v8.9 | 99,7% / 0,00% | 44,7% / 0,01% | 59,2% / 1,42% | 84,8% / 1,11% | 29,3% / 1,45% | 41,2% / 1,02% |
| v9.0, mức đặt 0,5% (chính) | 97,7% / 0,00% | 50,4% / 0,00% | 79,0% / 1,17% | 84,7% / 1,24% | 42,4% / 1,05% | 48,1% / 0,87% |
| v9.0 và câu trả lời của bộ kiểm | 97,7% / 0,00% | 97,6% / 0,00% | 79,0% / 1,17% | 84,7% / 1,24% | 79,3% / 1,34% | 84,6% / 1,25% |

Cả 21 quy tắc:

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 100,0% / 0,00% | 63,9% / 12,30% | 67,8% / 8,37% | 89,3% / 4,85% | 45,8% / 18,74% | 58,7% / 14,87% |
| v8.9 | 99,9% / 0,00% | 53,3% / 0,00% | 60,6% / 0,56% | 84,5% / 0,45% | 34,5% / 0,50% | 47,2% / 0,36% |
| v9.0, mức đặt 0,5% (chính) | 99,1% / 0,00% | 45,3% / 0,00% | 79,1% / 0,48% | 84,4% / 0,51% | 37,6% / 0,48% | 40,9% / 0,41% |
| v9.0 và câu trả lời của bộ kiểm | 99,1% / 0,00% | 99,0% / 0,00% | 79,1% / 0,48% | 84,4% / 0,51% | 79,4% / 0,55% | 84,4% / 0,51% |

- **H3 không đạt, lần thứ hai, ở đúng chỗ cũ.** Ở thiếu quyền + F10–F18, Δ tỉ lệ sai so với v8.9 là [0,03; 0,30] điểm, ngưỡng là 0,25. Cả khoảng nằm trên 0: ở đây v9.0 sai nhiều hơn v8.9 thật, dù ít. Số câu sai, kể cả câu "không áp dụng" nói sai, từ 105 lên 153; cả 48 câu tăng thêm nằm ở F15, tức mất trọn một offer (79 lên 127). Khi đủ quyền thì ngược lại: F15 giảm từ 210 xuống 135.
- **Bỏ sót nhiều vi phạm hơn, trấn an nhầm ít hơn.** Ở thiếu quyền + F1–F9, tám quy tắc, trong 32.514 vi phạm:

  | | v8.9 | v9.0 |
  |---|---:|---:|
  | Vi phạm bị nói đạt hoặc không áp dụng | 11 | 375 |
  | Như trên, cộng cả "nghiêng về đạt" | 2.604 | 506 |
  | Kết luận nhầm là không đạt | 449 | 115 |

  322 trong 375 đến từ F6. Khi đủ quyền, dòng đầu tăng từ 494 lên 634 trên 32.731.
- **Lỗi F4, đủ quyền: 328 câu kết luận nhầm là không đạt**, v8.9 không có câu nào (External: 361).
- D4 không có hồ sơ nào nhận lỗi F12. Nhóm F10–F18 ở đây chỉ gồm F10, F11, F14, F15, F18.
- **Mức 1% chỉ đúng khi tính cả 21 quy tắc** (cận trên cao nhất 0,73%). Riêng tám quy tắc có vi phạm, tỉ lệ sai là 1,17% ở F1–F9, 1,24% ở F10–F18 và 1,05% ở thiếu quyền + F1–F9.
- **Phủ tăng rõ ở F1–F9** (thêm 18,6 đến 20,9 điểm trên tám quy tắc), nhưng ở F10–F18 chỉ ngang v8.9, và trên tám quy tắc đó còn sai nhiều hơn một chút (Δ [0,05; 0,24] điểm).
- **Thiếu quyền, cả 21 quy tắc: phủ thấp hơn v8.9** (45,3% so với 53,3%), như trên dev và External.
- **Khi log không hỏng, không vi phạm cài thêm nào bị trấn an** (0/3.728). Phần bị giấu không làm đổi câu trả lời riêng của người hỏi (0/6.556).
- Đừng so ngang cột "thiếu quyền" của D4 với External: D4 dùng vai trò của dev, External đề xuất vai trò từ 125 hồ sơ khác.
- D4 cùng một nhật ký, cùng một ngân hàng với dev. Nó kiểm hệ thống trên hồ sơ mới, không kiểm trên quy trình mới.

Cùng lượt mở này, v8.8 đạt 9/9 giả thuyết đã đăng ký ([V8.8](docs/nen-tang/V8.8.md)), và lớp cách hiểu luật đạt 4/5 ([openlaw](openlaw/README.md)). Mã mở D4 nằm ở thư mục `sealed/`, nhánh `development/v9.0`, commit `469bef7`. **Không chạy lại, và không chỉnh hệ thống theo các số này.**

## Kết quả Live

Chạy ngày 23-12-2026, 122 lượt gọi. Đo LLM ở hai việc được phép, không phải ở việc kiểm quy tắc.

| Cách đọc 70 câu hỏi | Đúng | Hỏi lại | Sai quy tắc | Sai ý hỏi |
|---|---|---|---|---|
| Bộ đọc offline | 45 | 21 | 3 | 1 |
| LLM một mình | 58 | 4 | 4 | 4 |
| Offline, chưa rõ thì hỏi LLM | 61 | 2 | 5 | 2 |

LLM bớt số câu phải hỏi lại (21 còn 2), đổi lại số câu đọc sai tăng từ 4 lên 7. Với lời giải thích, bộ soát nhận 58/60 đoạn; đoạn bị từ chối được thay bằng dữ kiện gốc. 70 câu hỏi do tác giả viết.

## Giả thuyết cho lượt ngoài dev

Chốt ngày 23-12-2026 trong [protocol.py](v90/protocol.py), sau dev và trước External. Trên dev đạt 10/11. H10 (nghiêng về đúng từ 80%) không đạt ở F10–F18; ngưỡng giữ nguyên từ v8.9.

Bản gốc của giả thuyết nằm ở commit `23192e3`, nhánh `development/v9.0`, trước khi gom mã. Khi gom, chỉ các dòng import của `protocol.py` đổi. Dấu mã vì vậy khác bản trong commit đó; giả thuyết, ngưỡng và cỡ mẫu giữ nguyên.

## Giới hạn

- Phụ thuộc giữa các sự kiện học từ log dev. Quy trình khác phải học lại.
- Độ phủ của dòng "bộ kiểm" giả định mọi vai trò được nghe mọi quy tắc và ba câu không gộp. Câu "không vi phạm" gồm cả đạt và không áp dụng, nên dễ đúng hơn việc nêu đích danh "đạt". Đừng so ngang dòng này với các dòng khác.
- Mô hình có học từ các kiểu vi phạm cài thêm ở hồ sơ khác. Bảng vi phạm cài thêm cho biết cơ chế hoạt động, không cho biết tần suất phát hiện ngoài đời.
- Mức đặt 0,5% là quy tắc thiết kế, không phải bảo đảm. Chỉ đổi thứ tự rút mẫu bootstrap, tỉ lệ sai của v8.9 ở F1–F9 đã đổi từ 0,48% thành 0,53%.
- Một câu "không đạt" có thể dựa trên cách hiểu chưa được chuyên gia xác nhận. Khi bộ kiểm báo vi phạm, hệ thống nêu cách hiểu đó.
- Câu trả lời của bộ kiểm được chốt một lần; vi phạm xảy ra sau ngày chốt không được báo.
- Khi chỉ thiếu quyền mà log không hỏng, 0% sai không phải thành tích riêng của v9.0: trên dev, chỉ trả lời khi thấy đủ thứ quy tắc đọc cũng được vậy, phủ 48,3% so với 49,5%. So với một SQL biết từ chối, v9.0 phủ nhiều hơn hẳn khi log hỏng, đổi lại tỉ lệ sai cao hơn (F1–F9: 77,4% / 0,93% so với 48,2% / 0,48%), xem [research/abstaining_sql](research/abstaining_sql/README.md) (chỉ dev, làm sau khi biết kết quả).
- Trên chính các vi phạm còn đứng vững ở mọi cách hiểu luật, v9.0 gần như không kết luận: 0/14 trên dev, 1/73 trên External, 0/44 trên D4. Bước chưa từng làm trông giống bản ghi bị mất. Phần lớn được báo "nghiêng về không đạt" (ít nhất 38/44 trên D4).
- Các giới hạn khác của [v8.9](docs/nen-tang/V8.9.md) vẫn đúng: vai trò suy từ hành vi, một bộ dữ liệu, lỗi mô phỏng, quy tắc do người viết.
