# Quy trình thử với người duyệt

Câu hỏi: gợi ý của v10 có làm người duyệt xin ít bản ghi thừa hơn, bỏ sót ít hơn và kết luận vượt căn cứ ít hơn không?

1. **Chuẩn bị.** Chạy `python -m v10.usertest make --tasks 12`. Đọc `key.json`: nếu mọi việc đã đủ kết luận có cùng một đáp án thì đổi `--seed` trước khi phát phiếu, và ghi lại việc đổi đó. Lệnh tạo hai phiếu X và Y, hai bảng trả lời trống và `key.json`. Không phát `key.json`.
2. **Người tham gia.** Ít nhất 6 người, chia đều hai nhóm bằng cách bốc thăm. Gọi họ là P01, P02... Không ghi tên, chức vụ hay email vào bất kỳ tệp nào. Người đã xem mã hoặc kết quả của v10 không tham gia.
3. **Giải thích trong 10 phút.** Đọc chung một việc mẫu ngoài bộ phiếu. Nói rõ được phép trả lời "chưa đủ".
4. **Làm bài.** Mỗi người làm 12 việc theo thứ tự trong phiếu, tự bấm giờ từng việc. Hai nhóm làm cùng các việc; mỗi việc chỉ một nhóm thấy gợi ý, nên ai cũng làm cả hai kiểu.
5. **Ghi bảng trả lời.** Mỗi người chỉ ghi vào bảng của nhóm mình. Mỗi dòng: người, việc, số phút, các loại bản ghi muốn xin (cách nhau bằng dấu chấm phẩy), có chuyển cho người khác không (có hoặc không), kết luận (đạt, không đạt, chưa đủ).
6. **Chấm.** `python -m v10.usertest score tra-loi-X.csv tra-loi-Y.csv`. Chấm một lần, sau khi đủ mọi người.
7. **Báo cáo.** Số người, số câu trả lời, mọi chỉ số kèm mẫu số của nó cho hai kiểu làm, kể cả chỉ số bất lợi. Với vài người, chỉ mô tả, không kiểm định. Không bỏ người nào sau khi đã xem kết quả; ai bỏ dở thì ghi số lượng.

Không làm: điền thay người tham gia, dùng mô hình đóng vai người duyệt rồi gọi là thực nghiệm, đổi phiếu sau khi đã có người trả lời.
