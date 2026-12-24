# Mục 10 · ND1: bộ phiếu cho người duyệt thật

Người đọc: chủ dự án và phiên kiểm độc lập. Chưa có người thật nào tham gia. Chưa được kết luận tiết kiệm thời gian.

Theo [quy trình đã có](../../QUY_TRINH_NGUOI_DUYET.md). Phần dưới chỉ ghi điều v10.2 thêm vào.

## Đã chuẩn bị

- Gợi ý trong phiếu lấy từ `v10/choose.py`, không còn từ bộ chọn cũ. `key.json` ghi `"hints from": "v10/choose.py, 10.2"` và dấu mã.
- 12 việc, mỗi việc chỉ một nhóm thấy gợi ý, chia 6 và 6. Phiếu không có mã hồ sơ, người hay ngày.
- Lệnh chấm đếm thêm **số người bỏ dở** và **số câu thiếu**. Phiếu trùng, một người ở hai nhóm, việc lạ, câu trả lời lạ, số phút âm, thiếu cột, lệch ô: bị từ chối và không ghi `score.json`.
- `--out DIR` để diễn tập ở nơi khác.

Bài thử: `python -B -X utf8 -m pytest -q -p no:cacheprovider v10/tests/test_usertest.py v10/tests/test_controls.py`.

Diễn tập bằng **người bịa** (4 người, 48 câu), lưu ở [dien_tap/try](dien_tap/try/score.json):

    python -B -X utf8 -m v10.usertest try --tasks 12 --seed "dien tap" --out research/iciit2027/handoff/bang-chung/v102/nguoi_duyet/dien_tap

Phiếu và bảng trả lời mang đuôi `-mo-phong`, phiếu mở đầu bằng dòng "BẢN MÔ PHỎNG", `key.json` và `score.json` ghi `"kind": "rehearsal, invented people"`. Lệnh không ghi đè: muốn chạy lại thì dùng thư mục mới. Hạt giống `dien tap` khác hạt giống phát thật, để đáp án lưu trong repo không lộ đáp án của bộ phát thật. Hai kiểu làm cho số bằng nhau vì người bịa không đọc gợi ý. Đây không phải kết quả. Phiếu thiếu, trùng và sai trường được thử trong `test_usertest.py`, không nằm trong thư mục này.

## Trước khi phát phiếu

Hạt giống mặc định cho 5 việc đã đủ kết luận, cả 5 đều "đạt". Quy trình yêu cầu đổi hạt giống khi đó. Đã xem 6 hạt giống trước khi có bất kỳ câu trả lời nào; `v10.2 b` có cả "đạt" (3) và "không đạt" (1), 8 việc "chưa đủ", và chia đều hơn giữa bốn quy tắc (4, 2, 3, 3):

    python -B -X utf8 -m v10.usertest make --tasks 12 --seed "v10.2 b"

Chỉ có một việc "không đạt", nên bộ này nói được rất ít về khả năng phát hiện vi phạm.

## E10H · Hướng dẫn người tổ chức

1. **Đồng thuận.** Nói trước cho từng người: mục đích nghiên cứu, khoảng thời gian, dữ liệu thu (mã ẩn danh, số phút, câu trả lời), không đánh giá năng lực cá nhân. Người tham gia đồng ý trước khi nhận phiếu. Giữ bản đồng thuận riêng, không để trong repo và không ghi mã P01 cạnh tên.
2. **Quyền dừng.** Ai cũng được dừng bất cứ lúc nào, không cần lý do. Hỏi người đó có cho giữ các câu đã làm không; không cho thì xóa dòng của họ và ghi số người đã rút.
3. **Thu phiếu.** Người tham gia tự ghi. Người tổ chức không sửa, không điền thay. Người tham gia không thấy `key.json`.
4. **Bảo quản.** Để phiếu ngoài thư mục đồng bộ công khai, chỉ người tổ chức mở được, xóa sau khi bài báo xong theo hạn đã nói với người tham gia. Không đưa lên GitHub.
5. **Chấm một lần**, khi đã thu đủ:

       python -B -X utf8 -m v10.usertest score tra-loi-X.csv tra-loi-Y.csv

6. **Báo cáo.** Chỉ số liệu tổng hợp: số người, số người bỏ dở, thời gian giữa, yêu cầu thừa, chuyển người, bỏ sót, kết luận vượt căn cứ, mỗi số kèm mẫu số, cho cả hai kiểu làm. Vài người thì chỉ mô tả, không kiểm định. Trường có quy định về nghiên cứu với người thì theo quy định đó trước.
