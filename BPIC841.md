# BPIC 2017 · Một lượt thực nghiệm v8.4.1

Đây là điểm vào cho đợt chính. v8.3 cung cấp 22 chỉ báo kỹ thuật và các đối chứng gốc. v8.4.1 kiểm tra giải thích theo quyền trên chính các hồ sơ đó. Các khóa cũ được giữ nguyên. Từ thư mục gốc, dùng PowerShell 7 và môi trường Python đã chốt.

## Cách chạy

1. Chạy `.\Run-Study841.ps1 -Mode Ready`. Chỉ tiếp tục khi có `PASS`, `heldout_read: false` và `study_sha256` khớp chuỗi 64 ký tự đã nhận độc lập khi chốt phiên bản. Xác nhận đây là lần đầu dùng D4 trên mọi máy và bản sao. Cổng cục bộ chỉ nhận biết các biên nhận tại dự án này.
2. Chỉ chủ dự án chạy đúng một lần `.\Run-Study841.ps1 -Mode Heldout -ConfirmHeldout -LockSha256 <dấu-đợt>`. Thay cả phần trong ngoặc nhọn bằng dấu đợt đã lưu. Không chạy riêng v8.3 hoặc v8.0. Giữ máy hoạt động đến khi lệnh kết thúc.
3. Đọc `results/loan/study_v841/heldout/SUMMARY.md`. Sau khi thành công, `.\Run-Study841.ps1 -Mode Report` chỉ xác minh kết quả hiện có và trả đường dẫn. Có thể dùng `.\Run-Study83.ps1 -Mode D4Report` để xuất thêm bảng và hình E1–E3 từ đầu ra cũ.
4. Nếu có lỗi, giữ nguyên toàn bộ thư mục kết quả, biên nhận và thông báo. Khi đã có `official-attempt.json`, dừng và ghi nhận sự cố. Không xóa dấu, đổi tên thư mục hay chạy lại bằng lệnh cũ. Kết quả v8.3 hoàn thành riêng không đủ để báo E4.

`-Mode Dev` chạy lại toàn bộ trên tập phát triển và đối chiếu từng tệp, có thể mất nhiều phút. Không bắt buộc chạy lại nếu Ready đã đạt. Hai lệnh Ready và Dev không đọc log D4. Kiểm tra tồn tại của đường dẫn đầu vào D4 dùng siêu dữ liệu tệp. Dùng `-Python` nếu vị trí trình thông dịch khác mặc định.

## Giao thức nội bộ chốt sau khi xem dev, trước D4

- Giữ [kế hoạch v8.3](research/bpic83/ANALYSIS.md). E1 gồm độ phủ, đối soát KG–SQL và hàng đợi trên log gốc. E2 gồm 225 kịch bản lỗi, bảy phương pháp và phân tích độ nhạy. Chỉ chênh lệch F1 screen trừ flag trên F1–F9 là chỉ số xác nhận chính. E3 đánh giá đề xuất liên kết, đặc biệt MLP so với gần nhất trên truy vấn mơ hồ. Gợi ý không thay đổi quyết định.
- 512 là cỡ mẫu D4 ban đầu. Báo đủ số đủ điều kiện, loại trùng lệch thời gian và số còn lại theo bộ nạp v5.2. Trình điều phối mở một lượt có biên nhận riêng bao quanh lần chạy gốc v8.3. Các đối chứng cũ có bước nạp nội bộ của riêng chúng. Trong tiến trình dòng lệnh riêng, bộ chuyển tiếp tạm thời tại đầu vào v8.3 gọi nguyên bộ nạp, giữ bản sao trong RAM rồi khôi phục hàm gốc kể cả khi lỗi. E4 không nạp lại log. So khớp mẫu, khóa hồ sơ, phiên bản đồ thị, số sự kiện và 22 quyết định với kết quả đã xác minh. Không chạy trình này như dịch vụ nhiều luồng.
- E4 dùng quyết định nhị phân trên log đầy đủ. Tạo quyền theo hàm băm sự kiện của v8.4.1 với seed 0–9 và ba mức lồng nhau 25%, 50%, 75%. Người kiểm toán được phép biết trạng thái, chỉ thấy bí danh và hoạt động của sự kiện được cấp. Fixed giữ bằng chứng đầu tiên tìm trên log đầy đủ, legacy dùng tập đường dẫn cũ, alternative tìm phương án hợp quyền theo đặc tả mới. Mỗi lượt là một hồ sơ × quy tắc × seed ở một mức quyền.
- So sánh phụ định trước là tỷ lệ đủ bằng chứng của alternative trừ fixed ở 50%. Báo thêm legacy và hai mức còn lại. Tính trên cùng tập lượt của ba phương pháp, báo cả số thêm, mất, chỉ trạng thái, số sự kiện trình bày và lượt vượt giới hạn. Vượt giới hạn ở bất kỳ phương pháp nào thì loại chung và báo riêng theo phương pháp. Mẫu số bằng 0 để trống ước lượng. Bootstrap ghép theo hồ sơ giữ mọi quy tắc và seed, 2.000 lượt, seed 8401, phân vị 2,5% và 97,5%. Đây là phân tích phụ, không chọn mức tốt nhất để kết luận xác nhận.
- Kiểm tra trường công khai theo quyền, nguồn chứng cứ theo đặc tả từng phương pháp và trạng thái theo bộ kiểm kỹ thuật. Dừng khi sai. Đối soát API thật trên cặp nhị phân tại 50%, seed 0 với 7 tình huống vai trò. Phép lọc trước dùng cả 22 quy tắc trên tập sự kiện còn thấy, báo riêng trường hợp trống. Đổi trạng thái chỉ đo độ nhạy của phép lọc. Không có nhãn độc lập về việc tiết lộ trong BPIC.
- E5 dùng 18 tình huống gốc và 33 tình huống mở rộng về tham chiếu chéo. E6 dùng 9 và 24 nhóm tình huống về trả lời theo lịch sử, tám phương pháp, kiểm tra API và quyền. Giữ kết quả mô phỏng đã khóa từ dev tách khỏi D4. Không cộng các bộ chồng lấn, không suy rộng thành an toàn thực tế hoặc tuân thủ pháp luật.
- E7 tách riêng. Phiếu người đọc đầu tiên chưa đủ để tính đồng thuận, xác nhận độc lập hoặc tác động lên thời gian làm việc. Luồng này không đọc phiếu của bất kỳ ai.

## Kiểm toán

Dấu đợt là SHA-256 của `research/bpic841/study.lock.json` chuẩn LF. Tệp này ràng buộc mã, hướng dẫn, kiểm thử, khóa kỹ thuật v8.3, khóa v8.4.1 và manifest dev tích hợp. Biên nhận độc lập v8.3 nằm tại `$env:USERPROFILE/BPIC83-private/verified-v83.json`. Giữ bản sao dấu đợt độc lập trước lần chạy. Dấu băm giúp phát hiện thay đổi khi đối chiếu với bản đã lưu, không chứng nhận đăng ký nghiên cứu bên ngoài.

Mỗi thư mục dev hoặc heldout của đợt có `utility.json` theo mức quyền, seed và quy tắc, `controls.json` cho E5–E6, `SUMMARY.md` và `manifest.json`. Các tệp kỹ thuật gốc ở `results/loan/workflow_v83`. Giữ riêng log, biên nhận, đầu ra từng hồ sơ và các phiếu. Chỉ chia sẻ số liệu tổng hợp đã rà soát.
