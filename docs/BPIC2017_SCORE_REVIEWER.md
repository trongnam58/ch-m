# Phiếu rà điểm tín dụng theo offer

Ở phiếu v2, người rà chỉ điền `answer`, `basis` và `seconds`. Giữ nguyên định danh, thời điểm, nội dung chứng cứ và các cột còn lại. Bộ tổng hợp sẽ từ chối phiếu đã thay đổi phần chỉ đọc. Nếu phát hiện dữ liệu nguồn sai, ghi vấn đề vào `basis` và báo cho người điều phối. Giữ riêng phiếu cũ nếu cần phân công lại.

Với mỗi dòng được giao, hãy xác định trên log của application liệu một sự kiện tạo **đúng offer** có ghi điểm dương trước sự kiện chấp nhận đang xét hay không. Bạn có thể tra toàn bộ sự kiện của application trong gói dữ liệu nguồn. Giữ nguyên các cột định danh.

| Giá trị cho cột `answer` | Cách sử dụng |
|---|---|
| `positive` | Tìm thấy bản ghi của đúng offer, có điểm dương và có dấu thời gian sớm hơn lần chấp nhận. |
| `flag` | Xác nhận các bản ghi tạo đúng offer trước mốc chỉ ghi điểm 0. |
| `uncertain` | Chưa phân định được do thiếu dòng, thiếu điểm, chưa rõ thứ tự hay định danh mâu thuẫn. |

Bắt đầu bấm giờ khi mở dòng. Dừng sau khi quyết định và ghi căn cứ. Điền thời gian theo giây vào `seconds`. Trong `basis`, ghi mã sự kiện, mốc thời gian, căn cứ xác định đúng offer, hoặc dữ liệu cần tra thêm. Làm việc độc lập và dùng cùng một cách tra cứu xuyên suốt. Câu trả lời mô tả thông tin ghi trên log.

Nếu được giao lập tham chiếu độc lập, dùng gói sự kiện nguồn, điền các giá trị trên vào `reference` và ghi căn cứ trong `basis`. Hoàn tất bản tham chiếu trước khi xem phiếu của người rà.
