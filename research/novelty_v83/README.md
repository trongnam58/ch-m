# v8.3 có đóng góp khoa học ở đâu?

Rà soát phạm vi ngày 21-12-2026 · BPIC 2017 · mã tại [cdeca49](https://github.com/trongnam58/ch-m/commit/cdeca498d2249852f18045ed94f243ca1c22f7e0). Báo cáo riêng, lập sau khi xem dev. Không thay thế [giao thức đã chốt](../bpic83/ANALYSIS.md).

**Đánh giá của người phản biện.** Dự án đã có một kết quả thực nghiệm đáng theo đuổi về rủi ro gán sai bằng chứng khi đối tượng thực bị mất khỏi nhật ký. Các thành phần và nhiều cách kết hợp đã có tiền lệ. Hiện chưa đủ căn cứ tuyên bố một thuật toán neuro-symbolic mới vượt trội, phát hiện vi phạm pháp luật trong thực tế hoặc giúp người duyệt tiết kiệm thời gian. Đề tài mạnh nhất nằm ở điều kiện khiến bộ kiểm theo đối tượng tự tin chọn nhầm và cách định lượng đánh đổi khi hoãn.

**Phạm vi v8.3.** [Lõi xử lý hồ sơ](../../v83/integration.py#L100) kiểm tra 22 chỉ báo kỹ thuật và truy vết bằng chứng đến đúng hồ sơ và offer. [Kiểm tra ghép cặp](../../v83/matched.py#L8) đối chiếu KG với SQL trên 8 quy tắc, 14 quy tắc còn lại có đối soát SQL riêng. [Bộ phân loại GitHub](../../v52/controls.py#L39) là nhánh đối chứng trong benchmark. Phép đo chính so sánh hai cách gắn cờ khi dữ liệu bị nhiễu.

## 1. Những gì người khác đã làm

| Chủ đề | Bằng chứng gần nhất | Hệ quả với v8.3 |
|---|---|---|
| Cùng dữ liệu, cùng đồ thị, cùng nhiều offer | [Christfort và cộng sự, Process Science, 24-11-2026](https://link.springer.com/article/10.1007/s44311-026-00061-9) định nghĩa OC-DCR, khám phá ràng buộc từ đồ thị sự kiện, xét nhiều offer trên BPIC17 và đo căn chỉnh ở 8 mức nhiễu. Xem các mục BPIC17 showcase và Alignment benchmarking. | Đây là đối chứng độc lập gần nhất về thiết kế. Hai bên cùng xét nhiều offer và nhiễu trên BPIC17. Công trình này đo căn chỉnh và thời gian. V8.3 đo chất lượng sàng lọc, gợi ý liên kết và chi phí hoãn khi thiếu bằng chứng. Hai bên dùng thước đo khác nhau. |
| Ràng buộc đúng đối tượng | [Park và van der Aalst, 2022](https://arxiv.org/abs/2210.12080) theo dõi ràng buộc trên các đối tượng tương tác. [Küsters và van der Aalst, 2025](https://arxiv.org/abs/2506.11541) cung cấp truy vấn, lọc và kiểm tra ràng buộc đa đối tượng. | Đề xuất đối chiếu OCPQ cho các luật có thể biểu diễn tương đương. Không phạt một công cụ chỉ vì không biểu diễn được một luật ngoài phạm vi. |
| Thiếu và mâu thuẫn | [Basin và cộng sự, RV 2012](https://people.inf.ethz.ch/basin/pubs/rv12.pdf) dùng ba giá trị cho nhật ký thiếu hoặc bất đồng. [Chesani và cộng sự, 2016](https://arxiv.org/abs/1606.05446) xét các cách bổ sung vết thiếu. [Felli và cộng sự, 2023](https://doi.org/10.1016/j.engappai.2023.106895) xử lý bất định ở luồng điều khiển, thời gian và dữ liệu bằng SMT. | Trả chưa xác định, tìm thông tin thiếu hay xét nhiều cách hoàn tất đều có nền tảng trước đó. Không đồng nhất cơ chế kiểm tra hữu hạn trong v8.3 với bảo đảm đúng cho mọi lịch sử có thể có. |
| Khôi phục định danh | [Zetzsche và cộng sự, HERE, 2025](https://link.springer.com/article/10.1007/s12599-025-00935-5) kết hợp luật, Transformer và chuyên gia để sửa Case ID. [Sun và cộng sự, ACL 2021](https://aclanthology.org/2021.acl-long.278/) cho phép từ chối ghép khi thực thể thiếu đối tác trong KG. | V8.3 đã biết hồ sơ và cần tìm đúng offer bên trong hồ sơ. Ý tưởng từ chối khi đối tác vắng mặt đã có. Nên khảo sát riêng điều kiện còn hay mất dấu vết giúp nhận ra sự vắng mặt. |
| Neural kết hợp luật | [Gaikwad và cộng sự, 2026](https://arxiv.org/abs/2603.26461) dùng Logic Tensor Networks và Declare trong quá trình huấn luyện bộ phát hiện bất thường. | [Bộ chọn của v8.3](../../v5/neural.py#L119) loại ứng viên không phù hợp trước. Còn một ứng viên thì chọn bằng luật. Còn nhiều mới dùng MLP. Đây là phối hợp dạng tuần tự. Phép đo chính chưa kiểm định đóng góp neural. |
| Nguồn luật và giải thích | [GraphCompliance, bản v2](https://arxiv.org/abs/2510.26309) căn chỉnh đồ thị chính sách và ngữ cảnh. [Leonardi và cộng sự, 2025](https://doi.org/10.3390/app151810184) trích luật từ hướng dẫn rồi kiểm tra hồ sơ y tế. [Grohs và cộng sự, 2026](https://link.springer.com/article/10.1007/s44311-026-00044-w) phân tích chênh lệch giữa quy định và mô hình quy trình. | V8.3 dùng 22 chỉ báo đã đặc tả. Không trình bày là tự dịch đầy đủ Directive hoặc đã xác định vi phạm pháp luật. |
| Chất lượng dữ liệu và nguồn lực | [Kabierski và cộng sự, 2026](https://link.springer.com/article/10.1007/s44311-026-00043-x) phân loại lỗi trong dữ liệu đa đối tượng. [Shoush và Dumas, 2022](https://link.springer.com/chapter/10.1007/978-3-030-98581-3_14) phân nguồn lực cho can thiệp quy trình. | Có thể đóng góp phép đo hậu quả của từng kiểu mất dữ liệu lên bằng chứng. Ngân sách tra cứu mô phỏng chưa cho biết hiệu quả trên người. |

**Trường hợp có thể trùng nhóm.** Bản thảo [Graph Retrieval-Augmented Generation for Explainable Business Process Compliance Checking](https://www.researchgate.net/publication/407470420_GRAPH_RETRIEVAL-AUGMENTED_GENERATION_FOR_EXPLAINABLE_BUSINESS_PROCESS_COMPLIANCE_CHECKING) được lập chỉ mục với BPIC 2017, Directive 2008/48/EC và tên Trong-Nam Do trong danh sách tác giả. Chỉ đọc được phần văn bản tác giả do công cụ tìm kiếm lập chỉ mục. Chưa truy xuất được PDF gốc trực tiếp hoặc xác nhận quan hệ giữa các nhóm. Tạm tách khỏi căn cứ độc lập. Nếu là tiền thân của cùng nhóm, cần trích dẫn, nêu phần dùng lại, chỉ rõ phép đo và dữ liệu phân tích nào mới. Không lấy tỷ lệ báo động của hai thiết kế để so thứ hạng.

## 2. Điều mà số liệu hiện có thực sự kiểm tra

Đối chiếu [kết quả dev](../bpic83/PAPER.md) với [cách tạo cờ](../../v82/workflow.py#L19), [bộ chấm](../../v82/benchmark.py#L69), [quyết định và chứng cứ](../../v83/integration.py#L100), [nguồn chuẩn](../../v53/benchmark.py#L194) và [hàm gán nhãn](../../v40/benchmark.py#L23).

- Câu hỏi chính là mức tăng F1 của cờ sàng lọc trên F1–F9. Chênh lệch +10,86 điểm phần trăm, KTC 95% [+9,11, +12,94]. Có thêm 2.233 lượt báo đúng và 19 lượt báo sai. R12 chiếm 2.111/2.233 lượt đúng mới, tương đương 94,54%. R15 chiếm 122 lượt còn lại. Khi bỏ cả hai luật, phần tăng mất đi do định nghĩa của cờ chỉ thay đổi tại hai luật đó.
- Cờ sàng lọc trùng hoàn toàn cờ KG theo log trong nhóm chính. F1 lần lượt đạt 69,89% với sàng lọc, 70,01% với SQL theo đối tượng, 48,58% với bộ phân loại GitHub có AST cho sẵn. So với SQL, chênh lệch −0,12 điểm, KTC [−1,45, +1,39]. Sàng lọc có ít hơn 1.836 lượt báo sai và bỏ sót thêm 1.015 lượt dương trên cùng mẫu có thể chấm. Chi phí tương đối của hai lỗi quyết định lựa chọn. Với tổn thất tuyến tính chỉ gồm hai lỗi và cùng trọng số theo lượt, mốc hòa vốn cho chi phí một bỏ sót bằng 1.836/1.015 ≈ 1,81 lần một báo sai. Đây là phép tính thăm dò chưa tính cờ ngoài mẫu và thời gian thật.
- Nhánh kết hợp thăm dò đạt 75,13% F1 trên nhóm chung. Nó đối chiếu SQL khi KG báo mâu thuẫn. Chênh lệch so với KG là +5,24 điểm, KTC [+4,40, +6,01]. Nhánh này không phải MLP. Không thay câu hỏi chính sau khi đã xem kết quả dev.
- Trên log sạch có 1.029/2.750 kết luận nhị phân, đều là đạt. Có 251 cờ, 0 kết luận vi phạm tự động và 0 chứng nhận. Trên nhóm nhiễu mở rộng, nhánh quyết định gốc có 290/12.263 lượt kết luận khác chuẩn sạch, gồm 78 lượt cho qua sai và 212 lượt báo vi phạm sai. Cả 212 đến từ can thiệp F11 lên số tiền hoặc chi phí. Đây là khác biệt so với trạng thái trước can thiệp, không phải 290 lỗi chương trình hoặc 290 hồ sơ vi phạm. Xem [cách tạo nhiễu](../../v55/faults.py#L119).
- 419/468 truy vấn chỉ còn một ứng viên khả thi. Trong 49 truy vấn còn nhiều ứng viên thuộc 24 hồ sơ, Top-1 trước ngưỡng của MLP là 44/49, gần nhất sau lọc là 42/49, gần nhất trước lọc là 28/49. Khi giữ cùng bộ lọc, MLP tăng +4,08 điểm, KTC [−9,62, +16,67]. So với mốc 28/49 sẽ lẫn hiệu ứng lọc vào hiệu ứng học. [Pilot](../../v83/study.py#L190) đo tác dụng của gợi ý dòng bằng chứng KG, không tách riêng tác dụng MLP.

## 3. Phát hiện đáng kiểm chứng tiếp

**Giả thuyết.** Khi lỗi dữ liệu đồng thời làm biến mất đối tượng thật và mã tham chiếu của nó, số ứng viên quan sát được có thể giảm xuống một trong lúc khả năng gán đúng lại giảm. Giá trị của việc hoãn phụ thuộc vào dấu vết còn quan sát được.

Ví dụ tối giản trong [mã đối soát](dev_diagnostic.py) có hai lịch sử đều qua kiểm tra cấu trúc. Cả hai đều tạo A và B. Sự kiện tiếp theo thuộc A ở lịch sử thứ nhất và thuộc B ở lịch sử thứ hai. Xóa lần tạo B và che mã của sự kiện cần ghép làm hai đầu vào giống hệt nhau. Bộ kiểm chỉ còn A nên gợi ý A ở cả hai. Mọi quy tắc tất định buộc chọn cùng một đáp án trên hai đầu vào giống hệt sẽ sai ít nhất một trường hợp. Kết luận này chỉ áp dụng cho thông tin quan sát nêu trên. Từ chối hoặc thu thêm chứng cứ là các lựa chọn còn lại. Đây là phản ví dụ cho suy luận “duy nhất nên đúng”, không phải định lý mới về học máy.

Đối soát bổ sung giữ nguyên mô hình, 125 hồ sơ dev, 468 truy vấn, 5 mức và 3 seed. Dùng cùng tập lần tạo bị che theo từng truy vấn, seed và mức. [Cách che](../../v83/edges.py#L185) của `joint` xóa thêm mã offer trên các sự kiện trước đó liên quan đến offer bị mất, vẫn giữ các dòng hoạt động đó. So bộ gợi ý gốc `v82` với [điều kiện hoãn](../../v83/edges.py#L26) `possible_orphan`.

| Kiểu mất | Số lượt | Gợi ý sai gốc → sau hoãn | Gợi ý đúng gốc → sau hoãn | Từ chối gốc → sau hoãn |
|---|---:|---:|---:|---:|
| Chỉ mất sự kiện tạo | 7.020 | 106 → 10 | 4.979 → 4.892 | 1.935 → 2.118 |
| Mất cả lần tạo và các mã liên quan | 7.020 | 106 → 106 | 4.979 → 4.979 | 1.935 → 1.935 |

Trong 1.785 lượt mà offer đích bị mất ở mỗi chế độ, số gợi ý sai sau hoãn lần lượt là 0 và 96. Chính 96 lượt chuyển từ hoãn sang gợi ý sai thuộc **30 truy vấn của 20 hồ sơ**. Trong cả 96 lượt, cả đích ghi trong log và offer bị chọn nhầm đều vượt qua phép kiểm cấu trúc trên lịch sử trước truy vấn còn nguyên, khi chỉ che mã cần tìm. Điều đó cho thấy mơ hồ đã tồn tại với bộ điều kiện này trước khi ứng viên thật biến mất. 93/96 lượt sai đến từ nhánh chỉ còn một ứng viên và 3/96 từ MLP. Đây là cơ cấu lỗi trong nhóm mất đích. Trên toàn bộ chế độ mất đồng thời, hai nhánh có độ khó khác nhau và số sai trên đề xuất đã phát lần lượt là 93/4.859 và 13/226. Không từ cơ cấu lỗi suy ra MLP tốt hơn hay kém hơn.

Trên 7.020 lượt chỉ mất sự kiện tạo, cơ chế hoãn tránh 1,37 lượt sai trên 100 truy vấn [0,81, 2,00] và hoãn 1,24 lượt đúng [0,69, 1,82]. Khi mất đồng thời, số sai tránh được bằng 0 trong mẫu. Khoảng mô tả dùng bootstrap ghép 2.000 lần theo hồ sơ, seed 8001. Không coi 7.020 lượt là 7.020 hồ sơ độc lập. Tần suất mất dữ liệu được tạo nhân tạo. Không suy ra tỷ lệ ngoài đời.

### Tái hiện và giới hạn

Chạy từ gốc dự án trên máy có gói dev đã xác minh. Không cần chạy lại thí nghiệm chính thức.

```powershell
& "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe" -B -X utf8 -m research.novelty_v83.dev_diagnostic
```

[Đầu ra tổng hợp](dev_diagnostic.json) đối chiếu 120 số đếm với tệp lưu, gồm 2 cơ chế × 5 mức × 2 trạng thái đích × 2 chính sách × 3 kết quả. Đây là phân tích bổ sung sau khi xem dev. Nó sử dụng lại bộ sinh nhiễu, máy dự đoán và OfferID đã ghi. Không có thẩm định chủ thể thực hoặc nhãn pháp lý bên ngoài. Không mở D4 hoặc sửa thiết kế đã khóa.

## 4. Điều kiện để bảo vệ bài nghiên cứu

1. Giữ phép đo chính và D4 theo kế hoạch. Báo cả kết quả âm. Phần phân rã 96 lượt là thăm dò, không gán hồi tố là giả thuyết chính. Để xác nhận đóng góp mới, lập kế hoạch riêng trước dữ liệu độc lập chưa quan sát.
2. So với OC-DCR hoặc OCPQ trên tập con cùng nghĩa, cùng dữ kiện và cùng cách tính cờ. Tách lớp biểu diễn khỏi ngữ nghĩa. Với liên kết, thêm đối chứng luôn hoãn, chỉ chọn khi duy nhất, gần nhất sau lọc, bộ ước lượng đích vắng mặt. So ở cùng tỷ lệ phát gợi ý và cùng ngân sách.
3. Trên một log đa đối tượng khác hoặc mẫu có đối soát nguồn, tách ba câu hỏi. Đích thật còn trong tập ứng viên không? Nếu còn, xếp hạng có chọn đúng không? Nếu sai, người kiểm duyệt có đưa ra hành động sai hay được ngăn lại? Cần đo riêng đúng trạng thái nhưng sai offer hoặc sai chứng cứ.
4. Pilot hiện chỉ cho biết tính khả dụng. Muốn chứng minh lợi ích của gợi ý liên kết, cần một thử nghiệm riêng có người thật và ngẫu nhiên hóa việc hiển thị gợi ý. Báo cả số sai được ngăn, số đúng bị hoãn, lượt tra cứu ngoài và thời gian.
5. Công bố được quy tắc, bộ sinh nhiễu, phản ví dụ, mã chấm và hướng dẫn tái lập trên dữ liệu người khác có quyền truy cập. Kiểm tra quy định chia sẻ và ghi rõ thành phần nào cần gói riêng. Hiện clone Git riêng lẻ chưa tái lập toàn bộ dev.

**Tên bài gợi ý** · *When a Single Candidate Is Wrong: Evidence Loss and Abstention in Object-Centric Process Monitoring*.

## 5. Phạm vi tìm kiếm

Rà soát theo chủ đề bằng truy vấn Anh và Việt, không đặt năm bắt đầu, đến ngày nêu trên. Tìm trên web học thuật, arXiv, nhà xuất bản, kho tác giả và chỉ mục thư mục. [Nhật ký 86 chuỗi tìm trong 40 nhóm](search.csv) và [15 mục được giữ để so sánh hoặc xác minh tiếp](evidence.csv). Các trường hợp có nhiều địa chỉ được gộp theo DOI, arXiv và tên bài khi chọn mục. Số URL trong nhật ký là số dòng tiêu đề có URL đọc được theo nhóm, không phải số nghiên cứu. Bỏ kết quả chỉ trùng từ khóa, mô tả quảng cáo, nguồn lặp hoặc không xác minh được phương pháp. Mục có thể trùng nhóm được ghi riêng vì liên quan trực tiếp đến dữ liệu.

Không truy cập được trực tiếp một số API thư mục và PDF. Độ sâu đọc theo từng nguồn có ghi trong bảng. Đây là rà soát phạm vi, chưa phải tổng quan hệ thống toàn bộ cơ sở dữ liệu. Chưa xác nhận được một công trình độc lập trùng toàn bộ chuỗi kiểm tra của v8.3. Điều này không đủ để khẳng định ưu tiên công bố.
