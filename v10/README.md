# v10.0: từ câu hỏi về luật đến việc cần làm tiếp

v9.0 cho biết kết luận được gì từ nhật ký. v10.0 đứng bên cạnh, làm hai việc v9.0 không làm: soạn ứng viên
quy tắc từ văn bản luật, và chọn việc tiếp theo khi một kiểm tra chưa ngã ngũ. Nó không sửa v9.0, `openlaw`,
`lawkg` hay văn bản luật, và không tự duyệt điều gì.

## Sáu phần

| Phần | Làm gì | Đã đo gì |
|---|---|---|
| [find.py](find.py) | Tìm điều khoản cho một câu hỏi, kèm ngoại lệ và chỗ được dẫn tới | Có đáp án từ bên ngoài, xem dưới. Phần có LLM chưa đo |
| [assume.py](assume.py) | Liệt kê cách hiểu khác của một quy tắc, mỗi cách kèm hồ sơ ngắn nhất cho thấy nó khác | Số hồ sơ dev đổi kết quả. Phần LLM chọn cách hiểu chưa đo |
| [rules.py](rules.py) | Biên dịch quy phạm đã soạn thành quy tắc chạy được; thử bằng ví dụ trước khi đưa cho người duyệt | Trùng SQL của v9.0 ở 7 quy tắc, hơn 3.000 lần so |
| [proofs.py](proofs.py) | Nối sự kiện trong luật với hoạt động, theo từng điều cần chứng minh: đủ, một phần, chưa rõ, không thấy được | Chấm lại câu trả lời LLM cũ. Mẫu hỏi mới chưa chạy |
| [references.py](references.py) | Đọc tham chiếu chéo, tìm chỗ có thể loại trừ | 4 cạnh sai trong đồ thị luật; ngoại lệ không có cạnh |
| [actions.py](actions.py), [absence.py](absence.py) | Chọn việc tiếp theo: hỏi chính sách, chuyển người có quyền, tìm bản ghi, xác minh liên kết hoặc thời điểm, xem tài liệu | Trên hồ sơ bị làm hỏng, không có người tham gia |

[study.py](study.py) nối các phần: câu hỏi, điều khoản, quy phạm, quy tắc, cách hiểu, ngoại lệ. [store.py](store.py) giữ
điều con người đã quyết. Mọi thứ máy đề xuất là ứng viên. Chỉ mục được một người có tên ghi "có" mới vào phần đã
duyệt, và chỉ khi câu chữ không đổi. Một câu hỏi về chính sách được hỏi một lần cho mọi hồ sơ. Câu trả lời hết
hiệu lực khi câu hỏi hoặc văn bản luật đổi. Tệp này chứng minh điều gì đã được duyệt, không chứng minh ai duyệt.

## Lệnh

Đặt `$env:OPENBLAS_NUM_THREADS=1`, `$py = "$env:USERPROFILE\.venvs\nsai-compliance\Scripts\python.exe"`, chạy từ thư mục gốc.

| Lệnh | Việc |
|---|---|
| `& $py -X utf8 -B -m v10 find "obligation to assess creditworthiness"` | Tìm điều khoản, không gọi API; chỉ hiểu tiếng Anh |
| `& $py -X utf8 -B -m v10 law` | Lập phiếu duyệt và đồ thị từ bản nháp đã có |
| `& $py -X utf8 -B -m v10 next --person User_x --case Application_y [--rule R07] [--have R07]` | Việc tiếp theo của một người với một hồ sơ dev; `--have` là tài liệu đã có |
| `& $py -X utf8 -B -m v10 questions`, `answer Q1 --say có --person "..."` | Câu hỏi chính sách đang chờ; ghi câu trả lời |
| `& $py -X utf8 -B -m v10 dev` | Đo trên 125 hồ sơ dev, dưới một phút |
| `& $py -X utf8 -B -m v10.correlation measure`, `-m v10.proofs score` | Đo phần tìm luật và phần nối sự kiện, không gọi API |

Bốn lệnh sau gửi văn bản luật công khai và tên hoạt động ra ngoài bằng khóa của bạn. Không gửi hồ sơ nào. Câu đã nhận
được giữ lại, nên dừng giữa chừng thì chạy lại lệnh đó.

| Lệnh | Tối đa |
|---|---|
| `& $py -X utf8 -B -m v10 study --confirm-external` | 200 lượt. Soạn mọi khoản mà quy tắc của v9.0 dẫn tới |
| `& $py -X utf8 -B -m v10 study "Ngân hàng phải làm gì trước khi ký?" --confirm-external` | 200 lượt. Bắt đầu từ một câu hỏi, chưa biết điều khoản |
| `& $py -X utf8 -B -m v10.correlation measure --confirm-external` | 300 lượt |
| `& $py -X utf8 -B -m v10.proofs ask --confirm-external` | 80 lượt |

## Tìm điều khoản

Đáp án không do ta soạn: bảng tương ứng chính thức trong Chỉ thị (EU) 2023/2225 cho biết điều nào của luật mới ứng với
điều nào của luật 2008. Tiêu đề của điều luật mới là câu hỏi. Có 32 câu có đáp án và 15 câu không có.

| Cách tìm | Đúng ngay kết quả đầu | Có trong 5 kết quả đầu | Đủ đáp án trong 5 kết quả |
|---|---|---|---|
| Từ khóa (BM25) | 26/32 | 31/32 | 89,3% |
| Từ khóa và đồ thị luật | 26/32 | 30/32 | 87,7% |

Đồ thị luật gần như không giúp việc tìm. Tiêu đề mới thường lặp lại tiêu đề cũ, nên bài này dễ hơn câu hỏi của người
thật. Đồ thị có ích ở bước sau: mang ngoại lệ đi kèm điều khoản tìm được.

## Tham chiếu và ngoại lệ

Bộ đọc tham chiếu thấy bốn cạnh sai trong đồ thị luật: Art25(2) tới Art5 và Art8, Art5(2) tới Art3, Art2(2) tới Phụ
lục I. Cả bốn thật ra dẫn sang văn bản khác. Với Art5(1), nó tìm được tám chỗ có thể loại trừ, sáu chỗ không có cạnh
nào trong đồ thị, ví dụ Art2(3) chỉ liệt kê các điều được áp dụng. Đây là ứng viên cho người đọc, chưa phải kết luận
rằng ngoại lệ áp dụng cho một hồ sơ.

## Nối sự kiện với nhật ký

Đáp án là [bản chốt do AI soạn](../research/linking/README.md), không phải của người gán nhãn. Mẫu hỏi cũ chỉ xin bằng chứng đủ,
trong khi đáp án có cả dấu vết một phần. Tách hai mức ra thì F1 của câu trả lời cũ là 53,3% ở các sự kiện không thuộc
loại một phần, so với 46,2% ở tất cả. Với câu hỏi dễ hơn, sự kiện nào có dấu vết, F1 là 82,4%.

## Khi một bước không có bản ghi

Không có bản ghi không có nghĩa là chưa làm. Trên dev, với mọi kiểu mất dữ liệu đã mô phỏng:

| Hệ thống nói | Số lần | Bước đó thật ra có diễn ra |
|---|---|---|
| Có thể mất bản ghi | 550 | 43,5% |
| Nhiều khả năng không diễn ra | 874 | 7,6% |
| Dấu vết đi kèm cũng không có | 1.244 | 31,0% |
| Không nói được | 377 | 89,4% |

Chỉ câu thứ hai đủ tin để gọi là dấu hiệu. Câu thứ nhất chỉ dùng để xếp thứ tự tìm. Nhật ký không tự chứng minh được
một việc đã không xảy ra.

## Chọn việc tiếp theo

Mỗi hồ sơ sạch bị làm hỏng ngẫu nhiên. Với mỗi kiểm tra còn mở, từng cách đưa ra yêu cầu; yêu cầu được đáp ứng bằng
đúng loại bản ghi đó trong log sạch; rồi SQL thuần chấm lại. Mọi cách dùng chung một bộ chấm. Mở một loại bản ghi
của một hồ sơ, hoặc chuyển cho một vai trò, là một yêu cầu.

Trên 125 hồ sơ dev, nơi bộ chọn được dựng:

| Tình huống | Chưa hỏi gì đã đúng | Chọn theo lý do | Mẫu cố định | Thói quen học từ dev |
|---|---|---|---|---|
| Lỗi lẻ, xem đủ | 47,9% | 67,3% · 1,68 | 63,5% · 1,92 | 66,2% · 2,46 |
| Lỗi lẻ, bị giới hạn quyền | 80,9% | 87,5% · 5,73 | 86,7% · 5,98 | 87,5% · 8,25 |
| Mất cụm, xem đủ | 52,5% | 77,7% · 2,58 | 68,5% · 3,07 | 73,1% · 4,08 |
| Mất cụm, bị giới hạn quyền | 77,1% | 88,7% · 6,41 | 84,9% · 6,30 | 86,8% · 8,77 |

Mỗi ô: tỉ lệ kiểm tra còn mở được giải quyết · số yêu cầu mỗi hồ sơ. "Thói quen" là một loại bản ghi cho mỗi quy tắc,
loại giải quyết được nhiều nhất trên dev. Xin tất cả giải quyết 100% theo cách đo, với 4,3 đến 11,5 yêu cầu. Ba cách
sau không xét người hỏi có quyền xem hay không, còn cách của ta phải trả thêm lần chuyển người.

[protocol.py](protocol.py) đặt trước bốn phát biểu cho 3.000 hồ sơ ngoài dev, External và D4. Trên dev, N1 và N2 không đạt. Chúng
được giữ nguyên. `python -m v10 new` chạy đúng một lần, và chỉ chạy với mã đã thử trên dev.

## Không được viết

- "Tự động đọc luật thành quy tắc dùng được": mới có một quy tắc nối được từ bản nháp sáu khoản, là R07.
- "Giảm thời gian duyệt": chưa có người nào dùng thử. Phép đo đếm số yêu cầu.
- "Độc lập", "chuyên gia xác nhận", hay "phát hiện vi phạm luật".
- Tỉ lệ giải quyết của cách chọn theo lý do mà không kèm cột "chưa hỏi gì đã đúng" và cột "thói quen".
