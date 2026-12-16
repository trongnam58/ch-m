# Phiếu hướng dẫn người duyệt Điều 8(1)

Đọc `protocol.json` để xem văn bản khoản và thành phần cần rà. Trong `evidence.jsonl`, mỗi dòng chứa toàn bộ sự kiện ghi nhận của một application cùng các offer của nó. Điền một bản sao của `labels.csv`, giữ đủ các dòng và ba cột định danh. Mỗi người duyệt làm việc độc lập, chỉ dùng gói bằng chứng và các nguồn có thể đối chiếu. Lưu mã người duyệt, ngày duyệt và phiên bản gói cùng bản trả lời.

Với mỗi offer, hãy xác định phạm vi áp dụng, thời điểm chủ nợ đánh giá khả năng trả nợ và thời điểm giao kết hợp đồng. Ghi nguồn cho ý nghĩa của hai mốc và căn cứ chúng thuộc cùng thỏa thuận. Một đánh giá ở cấp application có thể liên quan đến nhiều offer nếu có chứng từ thể hiện phạm vi đó. Nếu dựa vào sự vắng mặt của một sự kiện, cần biết kênh nào ghi nhận sự kiện và lịch sử của kênh có đầy đủ đến thời điểm cần xét hay không.

| Điền vào `verdict` | Căn cứ cần ghi vào `basis` |
|---|---|
| `ORDER_SATISFIED` | Đúng phạm vi, bằng chứng đủ xác nhận đánh giá diễn ra trước mỗi lần giao kết liên quan. Ghi định danh, thời điểm, nguồn và căn cứ về độ phủ của các lần giao kết. |
| `ORDER_ALERT` | Đúng phạm vi, có lần giao kết được xác nhận và lịch sử đủ đầy cho thấy chưa có đánh giá trước mốc đó. Dẫn chứng mốc giao kết, độ phủ của cả hai kênh và đánh giá muộn nếu có. |
| `REVIEW` | Ghi rõ phần cần đối chiếu tiếp, chẳng hạn chứng từ về thời điểm, quan hệ với offer, phạm vi áp dụng hoặc lịch sử kênh. Hai mốc cùng dấu thời gian mà chưa phân định được thứ tự cũng dùng nhãn này. |
| `OUT_OF_SCOPE` | Có căn cứ cụ thể để loại offer khỏi phạm vi của khoản. Ghi điều kiện và nguồn xác nhận. |

Một ô trống nghĩa là chưa duyệt. `REVIEW` là một nhãn đã duyệt và cần có lý do. Với một hồ sơ đã duyệt, luôn ghi kết luận ở mức **thứ tự**. Tính đầy đủ của thông tin mà chủ nợ dùng để đánh giá cần được thẩm định riêng. [Văn bản Điều 8(1)](https://eur-lex.europa.eu/eli/dir/2008/48/oj/eng)
