# Sáu câu chính sách theo cách hiểu của kienquang (1310a41)

**Quyết định 24/12/2026:** chủ dự án chọn sáu đáp án dưới đây làm giả định nghiên cứu cho v10.2, sau khi đã thấy bảng số trong tệp này. Đã ghi vào `results/loan/v10.2/answers.json` bằng lệnh `python -m v10 answer`. Đây không phải ý kiến chuyên gia hay của ngân hàng.

Người đọc: chủ dự án và phiên kiểm độc lập. Làm sau khi bàn giao v10.2. Mã lúc đo là `f399c612…`.

    python -B -X utf8 research/iciit2027/handoff/bang-chung/v102/ss/cach_hieu_kienquang/do.py <tên tệp mới>

**Đáp án này được suy từ mã và 30 quy tắc của họ, không phải do tác giả tuyên bố.** Mỗi câu được kiểm bằng cách chạy bộ kiểm của họ trên một hồ sơ bịa nhỏ, 10 ca, khớp cả 10. Đây không phải ý kiến chuyên gia, và không độc lập với ta: hai bên khai báo cùng 22 quy tắc.

| Câu | Họ | v9.0 | Căn cứ trong mã của họ |
|---|---|---|---|
| Q1 gửi online có tính là đã gửi | Không | Không | Năm quy tắc chỉ nhận `O_Sent (mail and online)` |
| Q2 cuộc gọi bỏ dở có tính là đã gọi | **Có** | Không | R12 chỉ xét tên hoạt động, không đọc trạng thái. Họ có thể không chủ ý chọn điều này |
| Q3 hạn 14 ngày khi chưa ký | Có | Có | R15 không đòi `O_Accepted` |
| Q4 hạn 30 ngày khi chưa ký | Có | Có | R16 không đòi `O_Accepted` |
| Q5 điểm 0 nghĩa là chưa ghi | Không | Không | R17 đòi `CreditScore > 0`, điểm 0 là vi phạm |
| Q6 số tiền 0 nghĩa là chưa ghi | Không | Không | R20 đòi `RequestedAmount > 0`, số 0 là vi phạm |

## Kết quả khi cả nhãn lẫn v10.2 theo đáp án này

Đổi Q2 làm cả 85 vi phạm R12 thành đạt: 251 vi phạm còn 166. Nguồn: `ket_qua_nhom_dung.json`, câu trả lời là giả lập. Đo lại sau khi [sửa phép đo](../README.md); bản cũ `ket_qua.json` cho v10.2 F1 0,890, 0,741 và 0,590.

| Log | Cách | Độ phủ | Sai trong kết luận | Precision | Recall | F1 (95%) |
|---|---|---:|---:|---:|---:|---:|
| Sạch | kienquang | 1,000 | 0,008 | 1,000 | 0,922 | 0,959 (0,928–0,982) |
| | v10.2 | 0,988 | 0,000 | 1,000 | 0,880 | 0,936 (0,888–0,975) |
| Lỗi lẻ | kienquang | 0,982 | 0,130 | 0,413 | 0,771 | 0,538 (0,469–0,597) |
| | v10.2 | 0,753 | 0,009 | 0,924 | 0,612 | 0,737 (0,677–0,788) |
| Mất cả cụm | kienquang | 0,994 | 0,090 | 0,527 | 0,753 | 0,620 (0,553–0,676) |
| | v10.2 | 0,734 | 0,005 | 0,926 | 0,430 | 0,587 (0,513–0,657) |

Kết luận chính không đổi: ta sai ít hơn khi log hỏng, họ phủ và tìm được nhiều hơn. Ở kiểu mất cả cụm F1 của họ nhỉnh hơn, hai khoảng chồng nhau.

## Dùng thế nào

- **Báo cả hai bảng.** Bảng trên là cấu hình đã chọn của v10.2; bảng Q2 = "không" ở [ss](../README.md) là phép so. Phải nói rõ rằng đáp án được chọn sau khi đã thấy cả hai kết quả. Lựa chọn này làm F1 của v10.2 giảm ở cả ba loại log, không tăng.
- **Không trộn với v9.0.** External và D4 đã chấm một lần với Q2 = "không". Nhãn và số của chúng giữ nguyên, không chạy lại. Phiếu E10H không có câu R12 nên đáp án không đổi, nhưng một gợi ý còn hỏi lại Q1.
- Năm câu trùng nhau không chứng minh cách hiểu đó đúng luật. [Bản chốt cách hiểu luật](../../../../../../expert/CHOT-CACH-HIEU.md) cho rằng hai hạn ở Q3 và Q4 không áp dụng khi chưa ký.
- Lỗi lộ ra khi ghi đáp án: phần giải thích vẫn lấy kết luận của v9.0, nên phiên làm việc nêu nhầm 85 vi phạm R12. Đã sửa ở `v10/explain.py`; bằng chứng ở [sau_ban_giao](../../sau_ban_giao). Bảng trên không bị ảnh hưởng vì phép đo gọi thẳng hàm phán theo đáp án.
- Nhãn mới vẫn khác bộ kiểm của họ ở 13 lượt trên log sạch (R05 3, R07 3, R09 3, R16 4), do ta xét từng offer.
