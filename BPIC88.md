# BPIC 2017 · v8.8 · Kết luận tuân thủ có giả định tường minh

V8.8 kiểm 22 quy tắc kỹ thuật trên **125 hồ sơ dev** của BPIC 2017 (4.800 sự kiện). Mỗi kết luận "đạt" hoặc "vi phạm" đi kèm tập giả định có tên. Hệ thống chỉ phát hành kết luận khi không giả định nào bị bác. Bộ chạy hoạt động offline, không gửi dữ liệu ra ngoài và không dùng khóa API. D4 chỉ được mở qua lượt chạy chủ sở hữu của [v8.4.1](BPIC841.md), đúng một lần. Nhãn tham chiếu là kết luận closed-world trên log sạch. Đây là chuẩn kỹ thuật, không phải kết luận pháp lý.

## Chạy trên máy của dự án

Cần PowerShell 7, Python trong môi trường dự án và các kết quả dev đã xác minh của v8.3 và v8.4.1. Dùng `-Python` nếu trình thông dịch nằm ở chỗ khác. Thời gian và bộ nhớ dưới đây đo trên máy 16 lõi, 15 GB RAM. Lượt Dev với 8 worker đạt đỉnh khoảng 2 GB.

```powershell
.\Run-Study88.ps1 -Mode Test                    # 33 kiểm thử, vài giây
.\Run-Study88.ps1 -Mode Dev                     # khoảng 2 phút
.\Run-Study88.ps1 -Mode Verify                  # đối chiếu tệp, in dấu mã v8.8
.\Run-Study88.ps1 -Mode Rehearse                # diễn tập đường D4 trên dev, khoảng 8 phút, không đọc D4
.\Run-Study88.ps1 -Mode Verify -Result rehearsal
.\Run-Study88.ps1 -Mode Report -Result dev      # dựng lại báo cáo từ metrics.json
```

Kết quả nằm tại `results/loan/workflow_v88/<dev|rehearsal|heldout>/`, gồm `REPORT.md`, `metrics.json`, `queue.csv`, `risk_coverage.png` và `manifest.json`. Git không theo dõi thư mục `results/`, nên tệp này chép lại các số chính. Hai lần chạy dev với `PYTHONHASHSEED` khác nhau cho `REPORT.md`, `queue.csv` và hình trùng từng byte. `metrics.json` chỉ khác ở trường dấu mã.

## Ý tưởng

1. **Ba tầng kết luận.** Giả định có dạng `loại:đối tượng`:
   - `complete:X`: không mất sự kiện X; `complete:offer`: không mất trọn một offer.
   - `timed:X`, `unique:X`, `linked:X`, `valued:X.f`: các giả định quan sát về thời gian, tính duy nhất, liên kết và giá trị.
   - `semantics:P`: giả định về nghĩa nghiệp vụ; `applies:…`: giả định áp dụng pháp lý.

   Tập giả định phụ thuộc vào mẫu luật và vào chính kết luận. Response VIOLATION chỉ cần `complete:y`. SATISFIED cần `complete:x`, và thêm `complete:offer` nếu luật xét theo offer. Mẫu phủ định khi VIOLATION không cần giả định đầy đủ nào. Mã tại [assumptions.py](v88/assumptions.py).
   - **PROVEN**: quyết định v8.7 chỉ dựa trên giả định quan sát và không giả định nào bị bác. `complete:offer` không kiểm được, nên mọi kết luận cần nó đều rơi xuống tầng dưới.
   - **CONDITIONAL**: kết luận SQL closed-world kèm giả định. Gọi là *đã kiểm* nếu mọi giả định đều qua kiểm tra, *còn mở* nếu chưa.
   - **REFUTED**: một giả định bị bác; hệ thống giữ kết luận lại. Xem [tiers.py](v88/tiers.py).
2. **Tự bác bỏ.** Có hai nguồn: [kiểm toàn vẹn](v88/checks.py) và [692 bất biến](v88/invariants.py) thuộc 13 loại, học từ log sạch dev.
   - Kiểm toàn vẹn bắt: EventID trùng nhưng mâu thuẫn, thiếu thời gian, offer mất liên kết, trường hồ sơ mâu thuẫn.
   - Bất biến gồm đồng xuất hiện, loại trừ, thứ tự, vòng đời cuối, dấu giá trị theo offer, phủ theo offer, v.v.
   - Bất biến vỡ chỉ bác giả định của hoạt động bị nghi. Ví dụ, thứ tự vỡ được quy cho hoạt động chung của các cặp vỡ. Nhờ đó, luật không dùng hoạt động ấy vẫn kết luận được.
3. **Giả định áp dụng pháp lý từ tham chiếu chéo.** [applicability.py](v88/applicability.py) duyệt cạnh REFERS_TO của Điều 2(3)–(6) và Điều 7 trong đồ thị 2008/48/EC.
   - Mỗi luật mang 8–12 giả định `applies:`. Ví dụ, R03 và R09 (Điều 10(1)) chỉ bị loại trừ dưới chế độ Điều 2(4).
   - Thuộc tính hồ sơ giải quyết được 5 giả định: Điều 2(2)(c), (e), (f), "không thuộc Điều 2(3)" và văn bản áp dụng theo ngày.
4. **Sổ phụ thuộc.** [ledger.py](v88/ledger.py) lưu mỗi kết luận cùng các giả định còn mở. Khi một giả định được xác nhận hoặc bác, hệ thống chỉ tính lại các bản ghi phụ thuộc vào nó.

## Kết quả dev

Lưới nhiễu gồm 226 kịch bản không dùng tài liệu ngoài, sinh ra 6.998 view khác nhau.

- Cặp chấm điểm là cặp hồ sơ × luật có nhãn nhị phân: 1.708 cặp trên log sạch, 106.144 cặp ở nhiễu thường gặp F1–F9, 25.723 cặp ở nhiễu mở rộng F10–F18.
- Độ phủ là tỉ lệ cặp có kết luận. Rủi ro là tỉ lệ sai trong các kết luận đó.
- Bất biến học chéo 5 phần theo hồ sơ.
- Ba baseline đóng băng tái lập đúng số đã công bố.

| Phương pháp | Log sạch: phủ, số sai | F1–F9: phủ / rủi ro | F10–F18: phủ / rủi ro |
|---|---|---|---|
| GitHub (upstream) | 100,00%, 98 sai | 83,65% / 13,33% | 100,00% / 14,54% |
| SQL closed world | 100,00%, 0 | 67,07% / 7,92% | 87,79% / 4,88% |
| KG trace | 100,00%, 0 | 56,68% / 5,44% | 87,79% / 4,88% |
| SQL + 3 kiểm toàn vẹn | 100,00%, 0 | 57,20% / 6,74% | 87,79% / 4,88% |
| v8.7 | 60,25%, 0 | 28,79% / 0,00% | 47,67% / 2,36% |
| v8.8 chỉ PROVEN | 30,74%, 0 | 16,37% / 0,00% | 23,84% / 0,80% |
| v8.8 PROVEN + đã kiểm | 40,63%, 0 | 23,36% / 0,00% | 30,91% / 0,62% |
| **v8.8 mọi tầng** | **97,72%, 0** | **45,17% / 0,19%** | **71,99% / 0,50%** |

Ở F1–F9, v8.8 sai 90/47.941 kết luận. Độ chính xác khi báo vi phạm là 98,7%, độ thu hồi vi phạm là 41,3%.

Kết luận SQL bị giữ lại ở tầng REFUTED:

- Ở F1–F9, tầng này chặn 5.545/5.635 kết luận sai của SQL (98,4%), đổi lại giữ cả 17.706 kết luận đúng.
- Ở F10–F18, nó chặn 1.011/1.103 (91,7%), giữ 3.054 kết luận đúng.

| Tầng | F1–F9: kết luận / sai | F10–F18: kết luận / sai |
|---|---|---|
| PROVEN | 17.381 / 0 | 6.132 / 49 (0,80%) |
| CONDITIONAL đã kiểm | 7.418 / 0 | 1.820 / 0 |
| CONDITIONAL còn mở | 23.142 / 90 (0,39%) | 10.566 / 43 (0,41%) |

Toàn bộ 49 lỗi PROVEN ở nhóm mở rộng thuộc F10: CreditScore bị đảo từ 0 thành dương trên khoản Limit raise được chấp nhận. Giá trị sau khi đảo vẫn hợp lệ, nên không kiểm nào bắt được (xem phần giới hạn).

**Loại bỏ thành phần**

| Biến thể | F1–F9: phủ / rủi ro | F10–F18: phủ / rủi ro |
|---|---|---|
| Bác theo vết hoạt động thay cho giả định theo kết luận | 41,31% / 0,16% | 50,29% / 0,71% |
| Chỉ kiểm toàn vẹn, bỏ bất biến | 55,84% / 5,37% | 86,09% / 4,98% |
| Bỏ tầng PROVEN | 45,17% / 0,19% | 71,99% / 0,50% |
| v8.8 | 45,17% / 0,19% | 71,99% / 0,50% |

**Khoảng tin cậy.** Bootstrap theo hồ sơ, 2.000 lần lấy mẫu, hạt giống 880. Δ là v8.8 trừ phương pháp so sánh, đơn vị điểm phần trăm.

| So sánh | F1–F9: Δ rủi ro | F1–F9: Δ phủ | F10–F18: Δ rủi ro | F10–F18: Δ phủ |
|---|---|---|---|---|
| SQL + 3 kiểm | [−7,06; −6,07] | [−13,15; −11,05] | [−4,84; −3,93] | [−18,09; −13,96] |
| KG trace | [−5,68; −4,85] | [−13,01; −10,13] | [−4,84; −3,93] | [−18,09; −13,96] |
| Bác theo vết | [−0,00; +0,07] | [+3,20; +4,62] | [−0,33; −0,12] | [+19,57; +23,85] |
| Chỉ kiểm toàn vẹn | [−5,65; −4,75] | [−11,85; −9,64] | [−4,95; −4,01] | [−16,37; −12,24] |
| v8.7 | [+0,08; +0,32] | [+15,45; +17,37] | [−2,22; −1,52] | [+22,12; +26,57] |

Đọc kết quả:

- Bất biến học được là nguồn chính làm giảm rủi ro.
- Giả định theo từng kết luận mở rộng độ phủ so với bác theo vết mà không tăng rủi ro.
- Bỏ tầng PROVEN không đổi tập kết luận (Δ = 0). PROVEN chỉ gắn nhãn bảo đảm mạnh hơn cho một phần kết luận.
- Ở F1–F9, v8.8 đổi rủi ro 0,19% lấy thêm 16 điểm độ phủ so với v8.7.

**Rủi ro theo độ phủ.** Nhận lần lượt PROVEN, rồi các kết luận CONDITIONAL có tối đa j giả định chưa kiểm. Ở F1–F9: chỉ PROVEN 16,37% / 0; j = 0 cho 23,36% / 0; j = 1 cho 40,36% / 0,21%; j ≤ 3 cho 45,17% / 0,19%. Không cần chỉnh ngưỡng nào.

**Theo họ lỗi (phủ / rủi ro của v8.8):**

| Họ | Phủ / rủi ro | Họ | Phủ / rủi ro |
|---|---|---|---|
| F1 xóa sự kiện | 46,4% / 0,80% | F2 chuyển liên kết offer | 59,2% / 0 |
| F3 complete → schedule | 90,2% / 0 | F4 xóa mốc thời gian | 49,0% / 0 |
| F5 xóa kỳ hạn | 56,0% / 0 | F6 lặp sự kiện mâu thuẫn | 49,3% / 0 |
| F7 mất sự kiện, liên kết, thời gian | 27,5% / 0,08% | F8 đổi liên kết chấp nhận và hoàn trả | 54,0% / 0 |
| F9 đổi liên kết, xóa hoàn trả | 48,4% / 0 | F10 đảo CreditScore | 76,1% / 1,51% |
| F11 đảo MonthlyCost/OfferedAmount | 89,2% / 0 | F12 dời giờ cuộc gọi | 80,1% / 0 |
| F14 lệch RequestedAmount | 89,9% / 0 | F15 xóa trọn một offer | 29,5% / 1,24% |
| F18 tráo liên kết hai offer | 85,6% / 0 | | |

**Câu hỏi cần trả lời trên log sạch.** Sổ có 2.666 bản ghi kết luận, gồm 231 vi phạm (chuẩn có 251).

- 118 vi phạm thuộc ba mẫu giá trị lặp lại: R12 có cuộc gọi kết thúc bằng `ate_abort` (84), R20 có hồ sơ do nhân viên tạo với số tiền 0 (20), R17 có Limit raise với CreditScore 0 (14). Mỗi mẫu là một câu hỏi cho chuyên gia nghiệp vụ, không tự đổi nhãn.
- Câu hỏi đáng hỏi nhất cho chủ dữ liệu là `complete:O_Sent (mail and online)`: 153 bản ghi phụ thuộc, trong đó 100 là vi phạm.
- Sổ phụ thuộc có 19 giả định mở. Đổi một giả định chạm trung bình 937 bản ghi (35,1%).
- Chuỗi 400 lần đổi ngẫu nhiên chạm 285.246 bản ghi, thay vì 1.066.400 nếu tính lại toàn bộ. Kết quả cập nhật tăng dần trùng tính lại toàn bộ ở mọi bước.

## Giả thuyết đăng ký trước cho D4

Ngưỡng chốt ngày 2026-12-22 trong [protocol.py](v88/protocol.py), sau khi xem dev và trước D4. Giá trị dev dưới đây chỉ mô tả, vì ngưỡng được đặt sau khi xem dev. Chỉ D4 kiểm định các giả thuyết này. Giả thuyết nào không đạt được báo là không đạt, không viết lại.

| Mã | Phát biểu | Ngưỡng | Dev |
|---|---|---|---|
| H1 | PROVEN không sai trên các họ chỉ mất thông tin (F1, F3, F4, F5, F7, F15) | số sai = 0 | 0/13.525 |
| H2 | v8.8 ít rủi ro hơn SQL + 3 kiểm | cận trên KTC 95% của Δ rủi ro < 0 ở F1–F9 và F10–F18 | [−7,06; −6,07]; [−4,84; −3,93] |
| H3 | Rủi ro thấp | rủi ro ≤ 1% ở cả hai nhóm | 0,19%; 0,50% |
| H4 | Giả định theo kết luận phủ rộng hơn bác theo vết, không thêm rủi ro | cận dưới Δ phủ > 0, cận trên Δ rủi ro ≤ 0,5 điểm | đạt ở cả hai nhóm |
| H5 | Phủ rộng hơn v8.7 | cận dưới KTC 95% của Δ phủ > 0 ở cả hai nhóm | [+15,45; +17,37]; [+22,12; +26,57] |
| H6 | Log sạch: không sai, ít bác nhầm | 0 sai và phủ ≥ 95% | 0 sai, 97,72% |
| H7 | Đã kiểm an toàn hơn còn mở | tỉ lệ sai CHECKED ≤ UNCHECKED ở cả hai nhóm | 0 ≤ 0,39%; 0 ≤ 0,41% |
| H-Z1 | Offer được chấp nhận có CreditScore 0 thì thuộc Limit raise | 0 phản ví dụ | 0/14 hồ sơ |
| H-Z2 | Hồ sơ có RequestedAmount 0 thì không có A_Submitted | 0 phản ví dụ | 0/20 hồ sơ |

## Chạy D4: chỉ chủ dự án, đúng một lần

Lệnh Heldout của v8.8 **thay cho** `.\Run-Study841.ps1 -Mode Heldout`. Lệnh này gọi nguyên lượt chạy chủ sở hữu v8.4.1: cùng cổng, cùng dấu đợt, cùng biên nhận, không thử lại. Sau đó v8.8 chấm đúng bộ hồ sơ đó từ bộ nhớ: không đọc lại log, không ghi bản sao log ra đĩa. **Không chạy cả hai lệnh.** Chạy riêng v8.4.1 sẽ dùng hết D4 mà không có số của v8.8.

[heldout.py](v88/heldout.py) bọc bộ nạp v5.2 mà v8.3 gọi, đúng chỗ `bridge.observe` của v8.4.1 đang bọc.

- Bộ bọc chuyển nguyên mọi lời gọi, giữ một bản sao trong RAM và không bao giờ tự ném lỗi vào lượt chạy chủ sở hữu.
- Nếu v8.3 hoặc v8.4.1 lỗi sau khi đã nạp D4, v8.8 vẫn chấm từ ledger v5.3 đã công bố của D4. Khi đó `metrics.json` ghi `v83_verified: false`.
- D4 lớn khoảng 4 lần dev. Phần chấm của v8.8 ước cần 3,5–4 GB, nên hãy đóng bớt ứng dụng để còn ít nhất 6 GB RAM trống trước khi chạy.
- Dấu đợt được ghi ngay khi lượt chạy bắt đầu, và lệnh không chạy lại được. Nếu máy tắt hoặc tiến trình chết sau lúc đó, kể cả trước khi D4 được đọc, lượt duy nhất vẫn tính là đã dùng và sẽ không có số. Trước khi chạy: cắm nguồn, tắt chế độ ngủ, tạm dừng OneDrive.

1. Chạy `.\Run-Study841.ps1 -Mode Ready -LockSha256 <dấu-đợt-v8.4.1>`. Chỉ tiếp tục khi có `PASS` và `heldout_read: false`.
2. Chốt mã v8.8 rồi chạy `-Mode Dev` và `-Mode Rehearse`. Sau đó chạy `-Mode Verify` cho `dev` và `rehearsal`; cả hai phải báo `OK` và in cùng dấu mã v8.8.
   - Dấu mã bao gồm giả thuyết trong `protocol.py`.
   - Nếu mã đổi, xóa thư mục `results/loan/workflow_v88/rehearsal` rồi diễn tập lại.
   - Lưu dấu mã v8.8 độc lập, cạnh dấu đợt v8.4.1.
3. Chạy đúng một lần, giữ máy hoạt động đến khi xong:

   ```powershell
   .\Run-Study88.ps1 -Mode Heldout -ConfirmHeldout -LockSha256 <dấu-đợt-v8.4.1> -CodeSha256 <dấu-mã-v8.8>
   ```

   - Trước khi mở D4, lệnh này kiểm mã, loại và dấu mã của kết quả dev và diễn tập, rồi học bất biến trên dev.
   - Ngay trước khi bộ nạp đọc D4, sau mọi cổng của v8.3, nó ghi `results/loan/workflow_v88/heldout-attempt.json`.
   - v8.4.1 ghi kết quả của mình tại `results/loan/study_v841/heldout` như thường lệ.
   - Nếu phần chấm của v8.8 lỗi, nó ghi `heldout-failed.json` và không thử lại.
4. Đọc mục 13 của `results/loan/workflow_v88/heldout/REPORT.md`. `.\Run-Study841.ps1 -Mode Report` vẫn xác minh được phần v8.4.1.

## Giới hạn

- Nhãn là kết luận closed-world trên log sạch, không phải sự thật pháp lý. Lưới nhiễu là nhiễu tổng hợp. Các lượt lặp trên cùng một hồ sơ không độc lập, nên khoảng tin cậy lấy mẫu theo hồ sơ.
- Bất biến học trên 125 hồ sơ của một quy trình. Khả năng chuyển sang quy trình hay tổ chức khác chưa được kiểm.
- Tầng PROVEN không làm tăng số kết luận. Nó chỉ tách ra những kết luận có bảo đảm mạnh hơn.
- Trên log sạch, 39 kết luận đúng bị bác nhầm (2,3%).
- Một sự kiện bị xóa có thể trông y hệt vi phạm thật, ví dụ khi O_Sent bị xóa. Trường hợp này không bác được: kết luận giữ giả định `complete:` mở và vào hàng câu hỏi cho chủ dữ liệu. Vì vậy F1 và F15 còn rủi ro khoảng 1%.
- Đảo CreditScore 0 thành dương trên khoản Limit raise được chấp nhận tạo ra giá trị hợp lệ (dev có 4/18 khoản như vậy). Không bất biến nào bắt được trường hợp này. `complete:offer` cũng luôn mở.
- So với v8.7 trên F1–F9, v8.8 đổi rủi ro 0,19% lấy thêm độ phủ. Bài viết cần nêu rõ đánh đổi này.
- Lớp pháp lý dựa trên văn bản 2008/48/EC có trong đồ thị. Các giả định `applies:` cần chuyên gia pháp lý độc lập trả lời. Chưa đo thời gian người duyệt thực tế.

## Liên hệ nghiên cứu

Tự kiểm tra lại thông tin xuất bản trước khi trích dẫn.

- Câu trả lời chắc chắn trên dữ liệu thiếu: Imieliński & Lipski (1984), *Incomplete information in relational databases*, JACM; Libkin (2016), *SQL's three-valued logic and certain answers*, ACM TODS.
- Trả lời nhất quán trên dữ liệu mâu thuẫn: Arenas, Bertossi & Chomicki (1999), *Consistent query answers in inconsistent databases*, PODS.
- Duy trì niềm tin theo giả định: Doyle (1979), *A truth maintenance system*; de Kleer (1986), *An assumption-based TMS*, Artificial Intelligence.
- Lỗi và bất định trong event log: Suriadi et al. (2017), *Event log imperfection patterns for process mining*, Information Systems; Pegoraro & van der Aalst (2019), *Mining uncertain event data in process mining*, ICPM.
- Dự đoán có lựa chọn và đường rủi ro theo độ phủ: El-Yaniv & Wiener (2010), JMLR; Geifman & El-Yaniv (2017), NeurIPS.
- Dữ liệu: van Dongen (2017), *BPI Challenge 2017*, 4TU.ResearchData. Văn bản pháp lý: Chỉ thị 2008/48/EC và Chỉ thị (EU) 2023/2225.
