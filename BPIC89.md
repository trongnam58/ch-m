# BPIC 2017 · v8.9 · Bằng chứng bị mất và bị giấu, một cơ chế

Một người hỏi về một hồ sơ vay. Họ chỉ được xem một phần nhật ký, và nhật ký có thể bị lỗi. V8.9 trả lời trong đúng phần họ được xem, nói rõ phần nào thiếu và vì sao thiếu, và chỉ ra vai trò có thể xem phần còn lại. Bản này nối ba việc vốn tách rời: kiểm tuân thủ bằng luật ký hiệu, quyền truy cập suy từ nhật ký sự kiện, và lời giải thích dựng từ đồ thị tri thức.

Mọi lệnh đều offline, trừ `Live`. Không lệnh nào đọc D4. Đáp án để chấm là kết luận SQL closed-world trên log sạch, thấy hết: một chuẩn kỹ thuật, không phải kết luận pháp lý. Bản này nối tiếp [v8.8](BPIC88.md); lý do thiết kế nằm trong [tài liệu thiết kế](docs/superpowers/specs/2026-12-22-bang-chung-mat-va-bi-giau-design.md). Việc còn lại của chủ dự án nằm trong [VIEC-CAN-LAM.md](VIEC-CAN-LAM.md).

## Chạy

Cần PowerShell 7 và Python của dự án. Thời gian đo trên máy 16 lõi, 15 GB RAM, 3 tiến trình.

```powershell
.\Run-Study89.ps1 -Mode Test        # kiểm thử, khoảng 1 phút
.\Run-Study89.ps1 -Mode Dev         # 125 hồ sơ dev, khoảng 3 phút; ghi mô hình phát hành
.\Run-Study89.ps1 -Mode Verify      # đối chiếu tệp, in dấu mã
```

Kết quả nằm ở `results/loan/workflow_v89/<dev|external|live|desk>/`. Git không theo dõi thư mục `results/`.

### Chạy trên máy khác

Cần Python 3.11 và `pip install -r requirements-dev.txt`. Git không chứa dữ liệu, nên `Dev` cần thêm 39 MB chép từ máy đã có kết quả, giữ nguyên đường dẫn:

- `results/loan/qa_v2_dev/dev.parquet`
- `results/loan/study_v841/dev/`, `results/loan/workflow_v53/dev/`, `results/loan/workflow_v54/dev/`, `results/loan/workflow_v55/dev/`, `results/loan/workflow_v83/dev/`, `results/loan/workflow_v83/reproduction/`
- `scratch/compare_1310a41_v37/upstream/`

Đã thử ngày 22-12-2026 trên một bản sao sạch của Git cộng các tệp này: số liệu và mô hình trùng hoàn toàn với bản gốc. Thiếu dữ liệu thì một kiểm thử được bỏ qua, các kiểm thử còn lại vẫn chạy.

### Hai lượt chạy của chủ dự án

**1. Kiểm chứng ngoài dev.** Offline. Ước tính 5 phút và 2,5 GB RAM trống, từ các phần đã chạy thử riêng (ít RAM hơn thì thêm `-Workers 2`). Nên commit và gắn tag trước khi chạy, để có bằng chứng về ngày chốt giả thuyết.

```powershell
.\Run-Study89.ps1 -Mode External
```

- Dùng 2.500 hồ sơ thật ngoài dev, ngoài D4 và ngoài các hồ sơ đã công bố: 1.500 hồ sơ chỉ để đề xuất vai trò, 1.000 hồ sơ để đo log sạch, 300 trong số đó để đo lỗi F1–F18.
- Các hồ sơ này **không phải chưa từng thấy**: v6.0–v6.5 và v8.0 đã xử lý chúng ở dạng số gộp. Không phần nào của v8.9 được khớp hay chọn trên chúng. Khi viết bài, hãy gọi đây là "tập ngoài dev", không gọi là "tập chưa thấy".
- Mô hình, bất biến, giả thuyết và cỡ mẫu đã khóa trong mã. Lệnh dừng nếu mã hoặc mô hình khác lượt `Dev`, và không ghi đè kết quả cũ. Giả thuyết nào không đạt thì báo là không đạt.

**2. Đo LLM.** Gửi tối đa 140 lượt gọi tới Cerebras bằng khóa của bạn, khoảng 30 phút vì giới hạn 5 lượt mỗi phút. `CEREBRAS_API_KEY` được đọc từ môi trường hoặc `.env` cục bộ; không ghi khóa vào lệnh.

```powershell
.\Run-Study89.ps1 -Mode Live -ConfirmExternal
```

- 70 lượt đọc câu hỏi, 60 lượt sắp xếp lời giải thích. Mọi phản hồi được lưu, nên chạy lại thì đi tiếp chứ không gửi lại.
- Kết quả ở `live/LIVE.md` và `live/live.json`. Tệp sau có từng đoạn văn để người đọc chấm độ dễ hiểu.

### Hỏi thử một hồ sơ

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -B -m v89 policy      # đề xuất vai trò từ nhật ký dev, chưa cấp quyền cho ai
#   đọc và sửa results/loan/workflow_v89/desk/policy.json: vai trò, người kiểm toán, người bị thu hồi
& $py -X utf8 -B -m v89 approve     # phê duyệt đúng nội dung đó; sửa thêm là mất hiệu lực
& $py -X utf8 -B -m v89 ask --person User_118 --case Application_1000158214 --question "Vì sao R07?"
& $py -X utf8 -B -m v89 audit       # nhật ký truy cập tự kiểm; ghi lại newest_hash ở nơi khác
```

Với chính sách đề xuất, chưa sửa gì, câu hỏi trên cho câu trả lời:

```text
R07 chưa đủ căn cứ, nghiêng về đạt với xác suất 85%.
R07 kiểm tra: Gửi mail and online trước khi chấp nhận đúng offer.
Phần được xem có: O_Accepted 1 lần, ngày 5.
Quyền hiện tại không gồm: O_Create Offer; O_Sent (mail and online). Không rõ phần đó có gì.
Chưa kiểm được: có mất sự kiện O_Accepted không; liên kết offer của O_Accepted.
Đây là kiểm tra kỹ thuật trên nhật ký, chưa phải kết luận pháp lý.
```

Hỏi "R07 thì hỏi ai?" thì hệ thống nêu thêm vai trò xem được phần còn thiếu (VT1, VT2).

Lệnh `ask` tin tên người ở dòng lệnh. Muốn dùng thật phải đặt đăng nhập phía trước.

## Ý tưởng

1. **Thiếu vì lỗi và thiếu vì quyền là một bài toán.** Cả hai đều là thiếu bằng chứng, nên dùng chung tập giả định của v8.8. Khác nhau ở nguồn: phần bị giấu do chính sách nói rõ, phần bị lỗi phải suy từ dấu hiệu trong nhật ký. Hai loại được ghi riêng, nên hệ thống không đổ lỗi cho nhật ký khi người hỏi chỉ thiếu quyền ([judge.py](v89/judge.py)).
2. **Kết luận khi đủ chắc, thay vì chặn hết.** V8.8 giữ lại mọi kết luận dính một giả định bị bác. V8.9 dùng một mô hình xác suất nhỏ, chỉ nhìn dạng của bằng chứng chứ không nhìn nội dung hồ sơ, và kết luận khi xác suất đúng vượt ngưỡng. Ngưỡng được đặt để tỉ lệ sai không quá ngân sách 0,5% trên hồ sơ mô hình chưa thấy ([gate.py](v89/gate.py)). Mô hình học từ phép hỏng ngẫu nhiên ([noise.py](v89/noise.py)), không học từ F1–F18.
3. **Ba mức trả lời.** *Kết luận*; *nghiêng về* kèm xác suất khi từ 80%; *chưa rõ*. Phần chưa kết luận xếp thành hàng đợi theo khả năng vi phạm.
4. **Quyền suy từ nhật ký, người duyệt quyết định.** Vai trò được đề xuất từ việc mỗi người đã làm; quản trị viên sửa và duyệt. Quyết định cấp quyền dùng vai trò, việc đã tham gia hồ sơ và mục đích hỏi. Mọi lời từ chối giống hệt nhau ([rights.py](v89/rights.py)).
5. **GraphRAG có kiểm quyền từng bước.** Đồ thị nối quy tắc, điều luật, loại sự kiện, vai trò và sự kiện. Nút cấm bị loại trước khi vào tập làm việc ([kg.py](v89/kg.py)). Nhờ các cạnh này, hệ thống chỉ ra được vai trò có thể xem phần còn thiếu: chuyển việc, không chuyển dữ liệu.
6. **LLM chỉ có hai cửa hẹp** ([llm.py](v89/llm.py)): chọn quy tắc và ý hỏi từ danh sách đóng, và sắp xếp, nối các dữ kiện thành lời. Bộ soát ([explain.py](v89/explain.py)) chỉ nhận dữ kiện chép **nguyên văn**, cộng với cụm nối trong một danh sách đóng. LLM không ra kết luận, không cấp quyền, không nhận mã hồ sơ, mã người, ngày tháng thật hay số tiền; thời gian chỉ có dạng "ngày 5", đếm từ sự kiện đầu tiên người hỏi được xem.
7. **Nhật ký truy cập là một nhật ký sự kiện.** Mỗi yêu cầu để lại chuỗi sự kiện, được kiểm bằng chính bộ sinh SQL của các quy tắc vay. Mỗi yêu cầu phải theo đúng một trong hai đường đi hợp lệ, và mỗi quyết định cấp quyền được chạy lại theo chính sách của lúc đó ([service.py](v89/service.py)).

## Kết quả dev

Mỗi ô là **độ phủ / tỉ lệ sai**. Số dev là mô tả: thiết kế và ngưỡng được chọn trên dev. Bảng đầy đủ, khoảng tin cậy và từng họ lỗi nằm trong `dev/REPORT.md`.

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 100,0% / 0,00% | 66,3% / 12,75% | 67,1% / 7,92% | 87,8% / 4,88% | 47,4% / 17,53% | 60,1% / 13,37% |
| Đủ quyền mới trả lời | 100,0% / 0,00% | 53,2% / 0,00% | 67,1% / 7,92% | 87,8% / 4,88% | 38,1% / 7,67% | 49,7% / 5,19% |
| Đủ quyền và không có dấu hiệu lỗi | 97,7% / 0,00% | 52,9% / 0,00% | 45,2% / 0,19% | 72,0% / 0,50% | 27,4% / 1,21% | 43,4% / 0,31% |
| Tầng v8.8, có khai báo phần bị giấu | 97,7% / 0,00% | 47,8% / 0,00% | 45,2% / 0,19% | 72,0% / 0,50% | 28,5% / 1,20% | 40,7% / 0,44% |
| v8.9, mức đặt 0,25% | 98,7% / 0,00% | 52,9% / 0,00% | 57,8% / 0,17% | 80,8% / 0,48% | 31,1% / 0,03% | 41,6% / 0,21% |
| v8.9, mức đặt 0,5% (chính) | 99,4% / 0,00% | 54,2% / 0,00% | 59,5% / 0,48% | 82,3% / 0,60% | 34,6% / 0,39% | 47,1% / 0,38% |
| v8.9, mức đặt 1% | 100,0% / 0,00% | 56,2% / 0,00% | 62,1% / 1,63% | 83,9% / 0,60% | 37,4% / 1,34% | 49,8% / 0,38% |
| v8.9, mức đặt 2% | 100,0% / 0,00% | 56,7% / 0,44% | 63,5% / 3,05% | 84,0% / 0,61% | 38,6% / 2,80% | 50,5% / 0,50% |

Tỉ lệ sai trên **mọi câu kết luận**, kể cả câu "không áp dụng":

| Phương pháp | log sạch | thiếu quyền | lỗi F1–F9 | lỗi F10–F18 | thiếu quyền + F1–F9 | thiếu quyền + F10–F18 |
|---|---|---|---|---|---|---|
| SQL trên phần được xem | 0,00% | 27,92% | 11,74% | 9,25% | 33,35% | 30,40% |
| Đủ quyền mới trả lời | 0,00% | 0,00% | 11,74% | 9,25% | 14,75% | 12,18% |
| Đủ quyền và không có dấu hiệu lỗi | 0,00% | 0,00% | 0,14% | 0,40% | 2,41% | 2,00% |
| Tầng v8.8, có khai báo phần bị giấu | 0,00% | 0,01% | 0,14% | 0,40% | 2,14% | 1,92% |
| v8.9, mức đặt 0,25% | 0,00% | 0,02% | 0,12% | 0,40% | 0,11% | 0,29% |
| v8.9, mức đặt 0,5% (chính) | 0,00% | 0,02% | 0,50% | 0,48% | 0,45% | 0,43% |
| v8.9, mức đặt 1% | 0,00% | 0,01% | 1,89% | 0,47% | 1,16% | 0,36% |
| v8.9, mức đặt 2% | 0,00% | 0,34% | 3,20% | 0,46% | 2,38% | 0,47% |

- **Vấn đề có thật.** Lọc nhật ký theo quyền rồi mới kiểm cho 12,75% kết luận sai ngay trên log sạch; tính cả câu "không áp dụng" thì 27,92%.
- **Vừa thiếu quyền vừa có lỗi là chỗ v8.9 giúp rõ nhất.** Mốc đơn giản mạnh nhất là "đủ quyền và không có dấu hiệu lỗi". So với mốc này, v8.9 vừa phủ rộng hơn vừa ít sai hơn: sai 0,45% trên mọi câu so với 2,41% (F1–F9), và 0,43% so với 2,00% (F10–F18). Phần lớn chênh lệch nằm ở câu "không áp dụng"; riêng các cặp đạt hoặc không đạt ở F10–F18 thì hai bên ngang nhau (0,38% và 0,31%).
- **Khi thấy hết nhật ký, v8.9 đổi rủi ro lấy độ phủ.** Ở F1–F9, v8.9 phủ thêm 14,4 điểm nhưng sai 0,50% trên mọi câu, so với 0,14% của mốc đơn giản. Khi nhật ký sạch và chỉ thiếu quyền, phần hơn là nhỏ: 1,3 điểm.
- **Đánh đổi cần nêu trong bài.** Khi thiếu quyền, v8.9 kết luận ít vi phạm hơn v8.8 (31,9% so với 46,0% trên log sạch). Phần chênh được nêu dưới dạng "nghiêng về không đạt" kèm xác suất; tính cả phần đó, v8.9 nêu 46,4%.
- **Không lộ phần bị giấu.** Sửa phần bị giấu 3.092 lần không làm đổi câu trả lời lần nào. Ngược lại, nhãn tính trên toàn bộ nhật ký đổi theo phần bị giấu ở 28,4% cặp, tức là đưa nhãn đó ra là làm lộ.
- **Hàng đợi hữu ích nhưng không hơn cách đơn giản.** 20% đầu chứa 78,2% đến 89,6% số vi phạm còn bỏ ngỏ. Thứ tự tốt nhất chỉ dùng mã quy tắc và kết quả SQL đạt 80,3% đến 94,2%. Đừng viết rằng mô hình xếp hàng đợi tốt hơn.
- **Chuyển việc.** Chuyển một lần cho vai trò khác nâng phần có kết luận trên log sạch từ 54,2% lên 75,2%, không ai xem quá quyền.
- **Đồ thị không làm kết luận chính xác hơn.** Đồ thị và SQL cùng quyền trả về cùng sự kiện ở 17.006/17.006 truy vấn. Đóng góp của đồ thị là nối luật với sự kiện, người và vai trò.
- **Xác suất "nghiêng về" hơi nói quá** khi vừa thiếu quyền vừa có lỗi: nói 93,3% thì đúng 90,9% (F1–F9), nói 91,7% thì đúng 89,3% (F10–F18).

## Giả thuyết cho lượt ngoài dev

Chốt ngày 22-12-2026 trong [protocol.py](v89/protocol.py), sau khi xem dev và trước lượt chạy ngoài dev. Cột cuối là kết quả trên dev, chỉ để mô tả.

|  | Giả thuyết | Tiêu chí | Trên dev |
|---|---|---|---|
| H1 | Lọc log theo quyền rồi mới kiểm gây kết luận sai | cận dưới KTC 95% của tỉ lệ sai ≥ 5% | đạt |
| H2 | Ở mức đặt 0,5%, v8.9 sai không quá 1% trên mọi câu kết luận, kể cả câu không áp dụng | cận trên KTC 95% của tỉ lệ sai trên mọi câu ≤ 1% mỗi tình huống | đạt |
| H3a | Ở mức đặt 0,5%, v8.9 phủ rộng hơn tầng v8.8 | cận dưới KTC 95% của Δ phủ > 0 mỗi tình huống | đạt |
| H3b | Ở mức đặt 0,5%, v8.9 phủ rộng hơn mốc đủ quyền và không có dấu hiệu lỗi | cận dưới KTC 95% của Δ phủ > 0 mỗi tình huống | đạt |
| H4a | Ở mức đặt 0,25%, v8.9 vẫn phủ rộng hơn tầng v8.8 | cận dưới KTC 95% của Δ phủ > 0 mỗi tình huống | **không đạt** |
| H4b | Ở mức đặt 0,25%, v8.9 không rủi ro hơn tầng v8.8 | cận trên KTC 95% của Δ tỉ lệ sai ≤ 0,25% mỗi tình huống | đạt |
| H5 | Phần bị giấu không ảnh hưởng câu trả lời, còn nhãn tính trên toàn log thì có | 0 câu trả lời đổi khi sửa phần bị giấu; nhãn toàn log có đổi | đạt |
| H6 | Khai báo phần bị giấu thì hệ thống không đổ lỗi cho nhật ký | ≤ 10% góc nhìn trên log sạch bị báo lỗi nhật ký; không khai báo thì > 10% | đạt |
| H7 | Duyệt đồ thị có kiểm quyền từng bước không giữ sự kiện cấm và cho cùng kết quả với SQL | trùng 100%; 0 sự kiện cấm; lọc cuối có giữ | đạt |
| H8 | Dự đoán nghiêng về đúng từ 80% trở lên | đúng ≥ 80% mỗi tình huống | đạt |
| H9a | Hàng đợi đưa phần lớn vi phạm lên đầu | 20% đầu chứa ≥ 70% vi phạm, mỗi tình huống | đạt |
| H9b | Hàng đợi hơn mọi thứ tự chỉ dựa vào mã quy tắc và kết quả SQL | 20% đầu chứa nhiều vi phạm hơn thứ tự đơn giản tốt nhất, mỗi tình huống | **không đạt** |
| H10 | Kể cả dự đoán nghiêng về, v8.9 nêu được không ít vi phạm hơn v8.8 và không kém chính xác hơn nhiều | cận dưới KTC 95% của Δ thu hồi ≥ -2% và của Δ chính xác ≥ -5%, mỗi tình huống | đạt |

H4a và H9b không đạt ngay trên dev. Hai tiêu chí này được viết trước khi có số tương ứng nên giữ nguyên.

## So với bộ kiểm của kienquang/neuron_symbolic_MDE

Trên cùng nhật ký dev có lỗi, sau khi đưa R12 về cùng quy ước: độ phủ / tỉ lệ sai / tỉ lệ vi phạm tìm được.

| Bộ kiểm | lỗi F1–F9 | lỗi F10–F18 |
|---|---|---|
| kienquang, cùng quy ước R12 | 84,6% / 10,34% / 68,4% | 100% / 9,66% / 87,8% |
| v8.9, mức đặt 0,5% | 59,5% / 0,48% / 56,6% | 82,3% / 0,60% / 79,8% |

V8.9 sai ít hơn nhiều, còn bộ kiểm của họ kết luận nhiều hơn và tìm được nhiều vi phạm hơn. Phép so này cấp sẵn quy tắc cho họ, nên không đo bước dịch luật thành quy tắc, phần chỉ họ làm được. Kết quả trên 200 mẫu họ công bố, tốc độ và các giới hạn nằm trong [bản so sánh](research/compare_v89/README.md).

## Giới hạn

- Vai trò suy từ hành vi, không phải quyền thật của ngân hàng. BPIC2017 không có phòng ban, cấp bậc hay lịch sử cấp quyền; bản này không bịa thêm.
- Ngân sách sai là **quy tắc thiết kế, không phải bảo đảm thống kê**. Mô hình phát hành là trung bình của ba mô hình đã cho điểm, ngưỡng là ngưỡng thấp nhất đạt trong nhiều ngưỡng, và lấy mẫu lại không cho thấy bất định khi không có lỗi nào. Hãy viết "được hiệu chỉnh về 0,5%", đừng viết "bảo đảm dưới 0,5%".
- Với lỗi khác hẳn, tỉ lệ sai chỉ đo được chứ không cam kết được: ở mức đặt 1%, F1–F9 đã sai 1,63%.
- Mục tiêu 1% đặt cho cả tình huống, không cho từng họ lỗi hay từng loại câu. Các họ vượt 1% trên mọi câu: F1 thiếu quyền 1,38%, F15 thiếu quyền 1,88%, F1 1,22%, F15 2,02%, F7 1,04%.
- Phép hỏng ngẫu nhiên và F1–F18 có chung các phép sửa cơ bản (mất sự kiện, mất cả offer, sai giờ, sai liên kết). Vì vậy F1–F18 là một *hỗn hợp* lỗi chưa gặp, không phải loại lỗi chưa gặp.
- Vai trò dev được đề xuất từ cả 125 hồ sơ, gồm cả hồ sơ dùng để đo. Lượt ngoài dev tách riêng hai phần.
- 70 câu hỏi thử do cùng một tác giả viết, sau khi khóa bộ đọc offline. Nên thêm câu hỏi của người dùng thật trước khi trích số.
- Bộ soát bảo đảm lời của LLM nói đúng dữ kiện, không bảo đảm câu dễ hiểu. Vì chỉ nhận nguyên văn, LLM ở cửa này chỉ đổi thứ tự và nối câu; chỗ LLM có thể giúp nhiều hơn là đọc câu hỏi.
- Khi bật LLM, mọi từ có chữ số hoặc `@` trong câu hỏi bị che trước khi gửi, trừ mã quy tắc và "14 ngày", "30 ngày". Tên riêng viết hoa cũng bị che. Tên viết thường, hoặc một tên đứng riêng ở đầu câu, thì không phân biệt được với từ thường. Đừng gõ tên khách hàng vào câu hỏi.
- Ai sửa được cả tệp nhật ký truy cập thì vẫn bỏ hoặc thêm được một yêu cầu trọn vẹn, hợp lệ. Chỉ `newest_hash` lưu ở nơi khác mới cho thấy điều đó.
- Chưa đo thời gian người duyệt tiết kiệm được.
- 22 quy tắc do người viết sẵn; hệ thống không tự đọc luật để sinh quy tắc. R06 không có đáp án chuẩn nên không bao giờ có kết luận.
- Mọi số đo đến từ một bộ dữ liệu, BPIC2017, và lỗi nhật ký là lỗi mô phỏng. Chỉ thị 2008/48/EC chỉ là mốc lịch sử: Chỉ thị (EU) 2023/2225 thay nó cho hợp đồng mới từ 20-11-2026.

## Liên hệ nghiên cứu

Tự kiểm tra lại thông tin xuất bản trước khi trích dẫn. Chưa tìm thấy bài nào gộp đủ bốn phần (thiếu do lỗi, thiếu do quyền, giải thích qua đồ thị, tự kiểm nhật ký truy cập); điều đó không chứng minh đây là bài đầu tiên.

- **Trả lời khi chỉ được xem một phần.** Mô hình Truman và non-Truman trong kiểm soát truy cập cơ sở dữ liệu (Rizvi và cộng sự, SIGMOD 2004); arXiv 1512.01479; Partial Evidence Bench, arXiv 2605.05379.
- **Quyền trong RAG và tác tử.** Khảo sát arXiv 2612.15133; FIDES, arXiv 2505.23643; rò rỉ từ GraphRAG, arXiv 2605.28645; GraphRAG có riêng tư vi phân, arXiv 2611.09658.
- **Vai trò và quyền từ nhật ký sự kiện.** OrgMining 2.0, arXiv 2011.12445.
- **Tuân thủ khi nhật ký thiếu, và neuro-symbolic cho quy trình có quy định.** Abducing Compliance of Incomplete Event Logs, arXiv 1606.05446; arXiv 2606.13405; GraphCompliance, arXiv 2510.26309.
- **Riêng tư trong giải thích AI.** Tổng quan arXiv 2505.02828.
- **Dự đoán có lựa chọn và kiểm soát rủi ro.** El-Yaniv & Wiener (JMLR 2010); Geifman & El-Yaniv (NeurIPS 2017); Selective Conformal Risk Control, arXiv 2512.12844.
- **Dữ liệu và văn bản.** van Dongen (2017), *BPI Challenge 2017*, 4TU.ResearchData; Chỉ thị 2008/48/EC.
