# v9.0 · Phục hồi sự kiện mất, báo vi phạm không kèm bằng chứng, không trấn an sai

Ngày 23-12-2026. Chủ dự án đã duyệt cả ba phần. Người đọc: người bảo trì mã và người viết bài.

## Vấn đề

Đo trên dev, v8.9 sai ít nhưng có ba chỗ yếu:

1. **Độ phủ thấp khi nhật ký lỗi.** Trên tám quy tắc có vi phạm thật, v8.9 chỉ kết luận 58% cặp ở F1–F9. Nhiều sự kiện bị mất vẫn còn dấu vết: `O_Accepted` và `A_Pending` luôn ghi cùng thời khắc.
2. **Người thiếu quyền không có câu trả lời.** Khi bằng chứng bị giấu, không suy luận nào trong phần được xem có thể thay nó.
3. **Trấn an sai.** Dev không có vi phạm nào ở 13 quy tắc, nên mô hình học rằng "chưa ai vi phạm" và nói "nghiêng về đạt", kể cả khi nhật ký ghi rõ một vi phạm. Với vi phạm cài thêm, v8.9 còn kết luận "đạt" ở vài trường hợp bằng chứng bị giấu.

## Mục tiêu và ngoài phạm vi

- v9.0 là gói mới `v90/`. `v88/` và `v89/` không đổi một byte; phần không đổi được import từ v8.9.
- Không đọc D4, không gọi API trong `dev` và `external`.
- Không giả định phục hồi được mọi thứ. Không phân biệt được thì nói chưa kết luận được.
- Không nối vào lượt D4 của v8.8. Việc đó cần chủ dự án quyết định riêng.

## Các cách đã cân nhắc

| Cách | Được | Mất | Chọn |
|---|---|---|---|
| Nới ngưỡng v8.9 | vài điểm phủ | sai tăng nhanh: mức 1% cho 1,89% ở F1–F9 | không |
| Dùng LLM đoán phần mất | linh hoạt | không kiểm được, gửi dữ liệu ra ngoài | không |
| Suy lại từ dấu vết ghi trùng | thêm khoảng 20 điểm phủ ở F1–F9 | phụ thuộc quy trình; yếu khi mất cả thời khắc | **có** |
| Đưa nhãn tính trên toàn log cho mọi người | phủ gần 100% | lộ phần bị giấu cho mọi người | không |
| Bộ kiểm trả lời một câu cho vai trò được duyệt | phủ gần 100% cho người được nghe | lộ một lượng đo được | **có**, mặc định tắt |

## Thiết kế

**Phục hồi** ([repair.py](../../../v90/repair.py)). Học phụ thuộc cùng thời khắc từ log sạch. Một góc nhìn hỏng cho ra tối đa tám nhật ký khả dĩ; kết luận chỉ dùng khi mọi nhật ký khả dĩ cho cùng kết quả. Ba chốt giữ vi phạm thật khỏi bị "sửa" thành đạt: sự kiện phục hồi không được tính là đã làm nghĩa vụ của chính nó; thời gian đã ghi không bị dời; sự kiện phục hồi không dùng cho quy tắc mà bằng chứng của nó là sự kiện cần chứng minh. Thứ tự mà một quy tắc kiểm thì không được học.

**Phát hành** ([gate.py](../../../v90/gate.py)). Giữ mô hình và quy tắc ngưỡng của v8.9, thêm hai nguồn học: sự kiện mất cùng lúc ([loss.py](../../../v90/loss.py)) và vi phạm cài thêm ([plant.py](../../../v90/plant.py)). Trọng số của vi phạm cài thêm là tỉ lệ vi phạm mà n hồ sơ sạch chưa loại trừ được, 1 − 0,05^(1/n). Vi phạm cài thêm không tham gia đặt ngưỡng. F1–F18 không dùng để học.

**Không trấn an sai** ([judge.py](../../../v90/judge.py), [gate.py](../../../v90/gate.py)).

- Quy tắc chưa từng có vi phạm trong log học: không kết luận "đạt" hay "không áp dụng" khi bằng chứng cần cho câu đó bị giấu.
- Mọi quy tắc: không nói "nghiêng về đạt" khi bằng chứng bị giấu, hoặc khi phần được xem kiểm ra không đạt.
- Quy tắc chuỗi cần mọi loại sự kiện, vì sự kiện nào cũng có thể chen vào giữa.

**Báo vi phạm** ([breach.py](../../../v90/breach.py), [service.py](../../../v90/service.py)).

- Bộ kiểm đọc toàn bộ nhật ký. Người thiếu quyền nhận một trong ba câu: vi phạm, không vi phạm, không có câu trả lời.
- Chỉ dành cho cặp (vai trò, quy tắc) mà quản trị viên phê duyệt riêng. Phê duyệt gắn với đúng một phiên bản chính sách; đổi chính sách là mất hiệu lực. Mặc định không ai được nghe.
- Câu trả lời chốt một lần cho mỗi hồ sơ và quy tắc, 120 ngày sau sự kiện đầu tiên người hỏi được xem. Hỏi lại mỗi ngày sẽ cho thấy ngày câu trả lời đổi, tức là ngày của một sự kiện bị giấu.
- Chế độ `quiet` gộp "không vi phạm" với "không có câu trả lời", vì trên nhật ký hỏng chính sự im lặng cũng nói lên điều gì đó.
- Câu này không vào gói dữ kiện, không gửi cho LLM. Nhật ký truy cập ghi rằng đã trả lời, không ghi trả lời gì.

## Đo

v8.9 và v9.0 chấm trên cùng góc nhìn; chương trình dừng nếu không tái lập được số v8.9 đã công bố. Báo riêng nhóm quy tắc có vi phạm thật, vì ở nhóm còn lại luôn nói "đạt" cũng đúng 100%. Thêm ba phép đo: tám kiểu mất cùng lúc (năm kiểu không học), vi phạm cài thêm, và số bit mà câu trả lời của bộ kiểm làm lộ. Giả thuyết cho lượt ngoài dev chốt trong [protocol.py](../../../v90/protocol.py).

## Rủi ro còn lại

- Vi phạm làm thiếu một sự kiện và lỗi làm mất đúng sự kiện đó cho cùng một nhật ký.
- Nhật ký bị đổi giá trị thành 0 trông giống vi phạm thật; v9.0 nói "nghiêng về không đạt".
- Tệp lưu câu trả lời đã chốt chứa thông tin đã tiết lộ, cần được bảo vệ như dữ liệu hồ sơ.
