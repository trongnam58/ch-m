# So sánh v6.2 và v6.1 trên BPIC2017

[Phương pháp](../../../V6.2.md) · [Bảng so sánh](comparison.csv) · [Bộ câu hỏi](questions.csv) · [Điểm QA](qa_metrics.csv) · [Chi tiết](qa_predictions.csv)

Dấu phẩy phân nhóm hàng nghìn. Khoảng 95% dùng 2.000 mẫu bootstrap theo hồ sơ, giữ nguyên quyền mô phỏng. Hai kịch bản v6.2 có giả định khác nhau và được chấm riêng.

## external · 30,645 hồ sơ, 1,168,710 sự kiện

Khớp 674,190 quyết định với v6.1. Kiểm tra quyền trên cùng một P2. Mỗi lượt là một cặp hồ sơ và quy tắc có nhãn SATISFIED.

| Quy tắc | Đạt | Trực tiếp v6.1 | Trực tiếp v6.2 giữ quyền | Thêm xác nhận ký | Trực tiếp hoặc ký | Chưa đủ |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 198 | 61 | 61 | 137 | 198 | 0 |
| R15 | 1,472 | 780 | 780 | 692 | 1,472 | 0 |
| R17 | 10,192 | 5,030 | 5,030 | 5,162 | 10,192 | 0 |
| R20 | 27,655 | 27,655 | 27,655 | 0 | 27,655 | 0 |
| R21 | 30,645 | 12,959 | 12,959 | 4,701 | 17,660 | 12,985 |
| all | 70,162 | 46,485 | 46,485 | 10,692 | 57,177 | 12,985 |

Trích dẫn trực tiếp giữ nguyên 66.25%. Nếu người xem được nhận xác nhận có chữ ký, mức bao phủ kết hợp là 81.49% (+15.239 [15.003, 15.472] điểm %). Trong phần tăng, 4,797 lượt đã có mảnh bằng chứng, còn 5,895 lượt có mốc kích hoạt làm điểm kiểm tra. Chữ ký chứng thực phát biểu của bên phát hành. Người xem vẫn phải tin bên đó đã kiểm tra đúng lịch sử bị ẩn.

Đã từ chối 766,125 yêu cầu sai quyền mô phỏng và 21,384 lần kiểm tra với chữ ký hỏng hoặc người nhận khác.

### Cùng người xem, thay lựa chọn trước khi phát hành

Chỉ dùng khi có danh sách sự kiện được phê duyệt riêng. Giữ nguyên số vị trí cho nhóm offer và nhóm cuộc gọi trong từng hồ sơ. Cột 25–100% là xác suất mô phỏng cho phép chọn mỗi nhánh từng bị ẩn. Cột ưu tiên loại và cột 50% dùng chung danh sách ứng viên.

| Quy tắc | Gốc | 25% | Ưu tiên loại ở 50% | Tối ưu 50% | 75% | 100% |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 61 | 71 | 78 | 79 | 91 | 99 |
| R15 | 780 | 790 | 796 | 798 | 812 | 823 |
| R17 | 5,030 | 5,030 | 5,030 | 5,030 | 5,030 | 5,030 |
| R20 | 27,655 | 27,655 | 27,655 | 27,655 | 27,655 | 27,655 |
| R21 | 12,959 | 13,950 | 15,087 | 15,087 | 16,262 | 17,627 |
| all | 46,485 | 47,496 | 48,646 | 48,649 | 49,850 | 51,234 |

Ở mức 50%, thay 2,383 vị trí trên 2,147 hồ sơ. Độ phủ trực tiếp đạt 69.34%, tăng +3.084 [2.962, 3.216] điểm % so với gốc. Đối chứng ưu tiên loại đạt 69.33%. Chênh lệch với đối chứng này là +0.004 [0.000, 0.010] điểm %. Không cộng các xác nhận có chữ ký vào phép đo này.

## dev · 125 hồ sơ, 4,800 sự kiện

Khớp 2,750 quyết định với v6.1. Kiểm tra quyền trên cùng một P2. Mỗi lượt là một cặp hồ sơ và quy tắc có nhãn SATISFIED.

| Quy tắc | Đạt | Trực tiếp v6.1 | Trực tiếp v6.2 giữ quyền | Thêm xác nhận ký | Trực tiếp hoặc ký | Chưa đủ |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 6 | 2 | 2 | 4 | 6 | 0 |
| R15 | 7 | 4 | 4 | 3 | 7 | 0 |
| R17 | 36 | 15 | 15 | 21 | 36 | 0 |
| R20 | 105 | 105 | 105 | 0 | 105 | 0 |
| R21 | 125 | 49 | 49 | 17 | 66 | 59 |
| all | 279 | 175 | 175 | 45 | 220 | 59 |

Trích dẫn trực tiếp giữ nguyên 62.72%. Nếu người xem được nhận xác nhận có chữ ký, mức bao phủ kết hợp là 78.85% (+16.129 [12.544, 19.930] điểm %). Trong phần tăng, 21 lượt đã có mảnh bằng chứng, còn 24 lượt có mốc kích hoạt làm điểm kiểm tra. Chữ ký chứng thực phát biểu của bên phát hành. Người xem vẫn phải tin bên đó đã kiểm tra đúng lịch sử bị ẩn.

Đã từ chối 3,125 yêu cầu sai quyền mô phỏng và 90 lần kiểm tra với chữ ký hỏng hoặc người nhận khác.

### Cùng người xem, thay lựa chọn trước khi phát hành

Chỉ dùng khi có danh sách sự kiện được phê duyệt riêng. Giữ nguyên số vị trí cho nhóm offer và nhóm cuộc gọi trong từng hồ sơ. Cột 25–100% là xác suất mô phỏng cho phép chọn mỗi nhánh từng bị ẩn. Cột ưu tiên loại và cột 50% dùng chung danh sách ứng viên.

| Quy tắc | Gốc | 25% | Ưu tiên loại ở 50% | Tối ưu 50% | 75% | 100% |
|---|---:|---:|---:|---:|---:|---:|
| R12 | 2 | 2 | 2 | 2 | 3 | 3 |
| R15 | 4 | 4 | 4 | 4 | 4 | 4 |
| R17 | 15 | 15 | 15 | 15 | 15 | 15 |
| R20 | 105 | 105 | 105 | 105 | 105 | 105 |
| R21 | 49 | 51 | 57 | 57 | 62 | 66 |
| all | 175 | 177 | 183 | 183 | 189 | 193 |

Ở mức 50%, thay 8 vị trí trên 8 hồ sơ. Độ phủ trực tiếp đạt 65.59%, tăng +2.867 [1.099, 4.947] điểm % so với gốc. Đối chứng ưu tiên loại đạt 65.59%. Chênh lệch với đối chứng này là +0.000 [0.000, 0.000] điểm %. Không cộng các xác nhận có chữ ký vào phép đo này.

## 48 câu hỏi công khai · gpt-oss-120b

Các nhánh dùng cùng câu hỏi, thứ tự lựa chọn, mô hình, giới hạn bốn dòng và khuôn JSON. Cột đồng thời đòi hỏi đáp án đúng và đúng toàn bộ tập dòng nguồn, trước bất kỳ dự phòng nào. Cột bộ đọc ký hiệu là đối chứng chạy độc lập trên cùng bốn dòng.

| Phương pháp | Đủ nguồn | Đúng đáp án | Đúng tập nguồn | Đồng thời | Từ chối đúng khi thiếu | Trả lời dù thiếu | Bộ đọc ký hiệu | Token vào + ra |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Lookup + BM25 | 10 | 8 | 5 | 4 | 24 | 10 | 10 | 10801 + 6236 |
| Mở rộng một bước | 18 | 5 | 3 | 3 | 30 | 0 | 18 | 10937 + 4402 |
| GraphRAG | 48 | 26 | 23 | 20 | 0 | 0 | 48 | 10734 + 9727 |

### Đúng đồng thời theo nhóm

| Nhóm | Số câu | Lookup + BM25 | Mở rộng một bước | GraphRAG |
|---|---:|---:|---:|---:|
| all | 48 | 4 | 3 | 20 |
| multi_hop | 40 | 0 | 1 | 15 |
| direct | 8 | 4 | 2 | 5 |
| reference | 8 | 0 | 1 | 5 |
| sibling | 8 | 0 | 0 | 3 |
| branch | 8 | 0 | 0 | 4 |
| intersection | 8 | 0 | 0 | 2 |
| deep | 8 | 0 | 0 | 1 |

Bộ câu hỏi dựa trên ảnh chụp đồ thị chính sách công khai. Câu hỏi đã có kế hoạch duyệt cạnh có kiểu. Thử nghiệm đo khả năng lấy đủ tài liệu và suy luận trên dữ liệu có cấu trúc. Các câu dùng chung điều khoản và khuôn truy vấn, nên số lượt không phải số mẫu độc lập. Không so điểm trực tiếp với bộ 20 mẫu v6.1. Các câu này không chứa sự kiện BPIC2017.
