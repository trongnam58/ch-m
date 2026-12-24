# Đánh giá sau D4 và kiểm tra phần nối sự kiện

Phạm vi gồm v9.0, OpenLaw và các thay đổi đang làm trên nhánh `development/law-module` tại `46fee51`. Các phần `linking`, `oblex`, `rule_audit`, `sensitivity` và thay đổi LawKG chưa được ghi đủ vào commit này. [Đánh giá trước D4](DANH_GIA_V90.md) phản ánh thời điểm cũ. Đã có [kết quả D4](../../BPIC90.md#kết-quả-d4).

**Đủ cơ sở viết bài hội nghị ứng dụng về kiểm tra quy tắc nghiệp vụ khi log thiếu và quyền xem bị giới hạn.** Cần sửa cách báo cáo và bổ sung đối chứng trước khi nộp. Kết quả hiện có chưa xác lập độ chính xác pháp lý, mức tiết kiệm thời gian của người duyệt hay khả năng tự động suy quy tắc từ văn bản.

## 1. Kết quả có thể bảo vệ

Đã chạy 499 kiểm thử ngoại tuyến, xác minh Dev và External, kiểm tra ba tệp v9.0 của D4 theo manifest và đối chiếu số lượt áp dụng, số kết luận, số sai giữa OpenLaw và v9.0 ở cả sáu tình huống. Không mở lại dữ liệu D4. Các phân tích bổ sung dưới đây dùng thống kê đã lưu, dữ liệu nối sự kiện và dev.

Trên D4, v9.0 đạt 10/11 tiêu chí và [OpenLaw](../../openlaw/README.md#kết-quả-d4) đạt 4/5. Log sạch có 512 hồ sơ. Các thử nghiệm gây lỗi dùng 300 hồ sơ. Bảng sau xét tám quy tắc có vi phạm trên dev, khi thiếu quyền kèm F1–F9. Mẫu số là 108.154 lượt kiểm áp dụng được, gồm 32.514 lượt vi phạm kỹ thuật. Các lượt này có thể thuộc cùng một hồ sơ.

| Chỉ số | v8.9 | v9.0 | Khoảng 95% của chênh lệch, điểm phần trăm |
|---|---:|---:|---:|
| Độ phủ kết luận | 29,32% | 42,43% | +12,23 đến +14,10 |
| Tỉ lệ sai trong kết luận | 1,45% | 1,05% | −0,70 đến −0,11 |
| Recall chỉ tính kết luận vi phạm | 19,44% | 31,51% | +9,61 đến +14,57 |
| Kết luận đạt hoặc không áp dụng sai khi có vi phạm | 11 | 375 | +0,95 đến +1,31 |
| Gợi ý nghiêng về đạt sai khi có vi phạm | 2.593 | 131 | −9,46 đến −5,60 |

Khoảng tin cậy ghép cặp theo hồ sơ trích từ `intervals.broken.rights_common`. [Cách đếm](../../v90/evaluate.py#L59) tách kết luận khỏi gợi ý. Số kết luận tăng từ 31.716 lên 45.894, số sai trong đó tăng từ 460 lên 482. Phát hiện thăm dò về việc chuyển dịch giữa hai loại lỗi cũng xuất hiện ở External. Cần định giá từng loại lỗi trước khi suy ra lợi ích ròng.

- **H3 chưa đạt.** Thiếu quyền kèm F10–F18 trên 21 quy tắc có chênh lệch tỉ lệ sai trên mọi phát biểu kết luận từ +0,033 đến +0,297 điểm phần trăm. Cận trên vượt biên +0,25. Khi chỉ thiếu quyền, độ phủ trên 21 quy tắc giảm từ 53,3% xuống 45,3%.
- **L1 chưa đạt.** Với thiếu quyền kèm F10–F18, 24/352 nhãn `HOLDS` sai so với tham chiếu log đầy đủ, cận trên 95% là 13,77%. Ở F1–F9, 569/579 nhãn `LOG_ONLY` sai theo tham chiếu này. Chỉ dùng nhãn sau để yêu cầu đối chiếu chứng từ.
- **Tiết lộ có kiểm soát.** Ở 6.556 phép đổi sự kiện ẩn, trả lời riêng theo quyền không đổi. Khi cho phép nghe thêm kết quả tổng hợp, mô hình đoán `O_Cancelled` trên 598 lượt xem log sạch đạt 85,28% trước khi nghe, 99,67% với ba thông báo và 92,64% khi gộp còn hai. Đây là một mô hình suy đoán thực nghiệm trên một loại sự kiện. [Số bit](../../v90/leak.py#L124) đo độ bất ngờ của thông báo theo mô hình dự đoán.

## 2. Ba đối chứng dễ bị bỏ sót

### Nối sự kiện

Chấm lại hai tệp trong `results/loan/linking/` so với [bản chốt AI](../linking/CHOT-NOI-SU-KIEN.md). Bản chốt tổng hợp từ nhiều nguồn có liên quan đến quá trình phát triển, nên các chỉ số dưới đây chỉ đo mức khớp. Có 8/36 sự kiện có dấu vết, với tổng cộng 15 liên kết.

| Phương pháp | Khớp cả tập hoạt động | Khớp cả tập ở 8 mục có dấu vết | F1 có dấu vết | Micro-F1 từng liên kết |
|---|---:|---:|---:|---:|
| Luôn trả không có | 28/36 | 0/8 | 0 | 0 |
| LLM chỉ thấy tên | 25/36 | 0/8 | 77,78% | 45,16% |
| LLM thấy cả mô tả | 27/36 | 1/8 | 82,35% | 46,15% |

Với mô tả, 26/27 mục khớp là hai bên cùng trả trống. Mô hình tìm đúng 9 liên kết, thêm 15, bỏ sót 6. Precision 37,5%, recall 60%. Khả năng nhận ra có dấu vết cao hơn khả năng chỉ ra đúng hoạt động. Đây là F1 nối sự kiện, không đo F1 truy xuất điều khoản. Nên chấm thêm dấu vết rõ và một phần, đánh giá trên người đọc độc lập và lấy mẫu lại theo khoản.

### Độ nhạy với cách hiểu

Trong [phép đo trên log sạch](../../openlaw/measure.py#L151), lấy `pairs − settled` và so với `violations − violations under every reading`. Hai số bằng nhau trên cả ba tập. Mọi cặp thay đổi trạng thái vi phạm đều xuất phát từ một vi phạm theo quy ước mặc định.

| Tập | Tổng cặp | Cặp phụ thuộc cách hiểu | Vi phạm vẫn còn ở mọi cách hiểu | Độ chính xác khi gán mọi vi phạm là phụ thuộc và các cặp khác là ổn định |
|---|---:|---:|---:|---:|
| Dev | 691 | 237 | 14 | 97,97% |
| External | 5.587 | 1.563 | 73 | 98,69% |
| D4 | 2.881 | 814 | 44 | 98,47% |

Đây là đối chứng chẩn đoán dùng kết quả SQL sạch cho bài toán nhị phân. Nó không sinh câu hỏi, không phân biệt thiếu quyền và không có quyền xem thêm ở triển khai thực tế. Cần đo lợi ích riêng của OpenLaw ở khả năng xác định **hỏi ai, hỏi gì và khi nào cần thêm chứng từ**. Trên dev, duyệt đủ 20 cách chọn ba trong sáu câu cho trung bình 116,4/237 cặp được làm rõ. Q1, Q2, Q4 đạt cao nhất với 169/237. Bộ ba đã chốt làm rõ 599/814 cặp trên D4 theo mô phỏng. Đây chưa phải số phút người thật tiết kiệm.

### Mức phù hợp giữa quy tắc và luật

[Đối chiếu nội bộ](../rule_audit/README.md#kết-quả) xếp 6/22 quy tắc vào nhóm quan sát được một phần nghĩa vụ, 10 quy tắc vào nhóm quy ước nghiệp vụ và 6 quy tắc có dẫn chiếu sang nội dung khác. Hai nhóm sau chiếm 142/251 vi phạm trên dev. R05 và R09 khác sự kiện kích hoạt nhưng cho cùng nhãn ở 125/125 hồ sơ dev, trong đó 25 hồ sơ bị tính vi phạm ở cả hai. Cần báo cáo độ nhạy khi gộp hai kiểm tra tương quan cao.

[LawKG](../../lawkg/README.md#kết-quả-nối-23-12-2026) thử sáu khoản. Lệnh [join](../../lawkg/__main__.py#L85) sinh và đối chiếu một câu hỏi cho R07, trùng Q1 viết tay. Lệnh này chỉ in kết quả đối chiếu. [Điều khoản gốc](../../v90/base/kg.py#L85) vẫn lấy theo danh mục. Trên [OblEx26](../oblex/README.md#kết-quả-23-12-2026), lần đo đầu trên phần dành riêng chỉ từ chối 6/153 trường hợp bị xóa điều kiện, 79/153 nếu tính cả cảnh báo. Kết quả sau khi sửa cần ghi riêng.

## 3. Lỗi tái hiện được và thứ tự xử lý

1. [Bộ chấm nối sự kiện](../linking/score.py#L111) nhận cùng tệp `final.json` hai lần và in “Hai người với nhau” đạt 100%, kappa 1,00. Đã thử trong thư mục tạm. Chưa thấy bằng chứng kết quả này được dùng làm kết quả người thật. Nên từ chối cùng tệp, phân biệt nguồn AI với người, kiểm tra mã người đọc riêng. Hai người độc lập vẫn có thể trả lời giống nhau.
2. [Báo cáo OpenLaw](../../openlaw/report.py#L32) ghi “Số kết luận” cho `notes` và nói mỗi kết luận đều có nhãn. Ở F1–F9 trên D4 có 73.393 lượt có nhãn và 12.457 lượt không nhãn, tức thiếu 14,51% trong 85.850 lượt trả lời nhị phân. [Bộ đếm](../../openlaw/measure.py#L77) ghi 85.845 kết luận thuộc nhóm có nhãn chuẩn nhị phân. Cần in riêng ba mẫu số và nêu nhóm có nhãn chuẩn không áp dụng. Giữ nguyên số gốc và công bố đính chính.
3. Các tệp nghiên cứu mới còn nằm ngoài commit. Chốt mã, đầu vào tổng hợp đã khử dữ liệu nhận dạng và hướng dẫn tái lập. Nhánh `development/v9.0-wide` tại `aef499a` dùng 29.520 hồ sơ ngoài các nhóm đã chọn, trong đó thử lỗi trên 3.000. Không coi đây là phép chạy trùng 512 hồ sơ D4 trên hai máy.
4. Dùng dev cho thí nghiệm bỏ từng thành phần, so cùng mức phủ và cùng ngân sách duyệt. Nếu thay phương pháp, dùng mẫu xác nhận mới. Không điều chỉnh theo D4 rồi trình bày như kiểm chứng mù. Muốn khẳng định hiệu quả hỗ trợ con người cần đo thời gian và lỗi trên cùng bộ tác vụ.

## 4. Đối chiếu tính mới

Nghiên cứu trước đã đánh giá nhiều cách hiểu của đặc tả và ưu tiên câu hỏi giúp giảm bất định. [Van der Aa và cộng sự, Behavioral Spaces](https://hanvanderaa.com/assets/pdf/infsyst-2018-vanderaa-checking.pdf#page=19). Sự không chắc chắn khi ánh xạ sự kiện với hoạt động cũng đã được đưa vào kiểm tra quy trình. [Efficient Process Conformance Checking](https://research.tue.nl/en/publications/efficient-process-conformance-checking-on-the-basis-of-uncertain-/). Lọc sự kiện theo quyền và kiểm soát thông tin có thể suy ra từ câu trả lời đều có tiền lệ. [Dynamic Access Control](https://air.unimi.it/handle/2434/664995), [Controlled Query Evaluation](https://ijcai.org/proceedings/2019/247).

Đề xuất tập trung vào cách phân biệt ba nguyên nhân cần người xem xét gồm thiếu chứng cứ, thiếu quyền và bất đồng về quy tắc. Đo hệ quả của từng cách xử lý đối với lỗi bỏ qua vi phạm, số lượt cần duyệt và thông tin bị suy ra. Việc tách các nguyên nhân hiện mới có [phân tích mô tả trên dev](../sensitivity/README.md). Chưa đủ chứng cứ để tuyên bố đây là phương pháp đầu tiên.
