# v10.2: từ câu hỏi về luật đến việc cần làm tiếp

v9.0 cho biết kết luận được gì từ nhật ký. v10 đứng bên cạnh, làm hai việc v9.0 không làm: soạn ứng viên
quy tắc từ văn bản luật, và chọn việc tiếp theo khi một kiểm tra chưa ngã ngũ. Nó không sửa v9.0, `openlaw`,
`lawkg` hay văn bản luật, và không tự duyệt điều gì.

## Sáu phần

| Phần | Làm gì | Đã đo gì |
|---|---|---|
| [find.py](find.py) | Tìm điều khoản cho một câu hỏi, kèm ngoại lệ và chỗ được dẫn tới | Có đáp án từ bên ngoài, xem dưới. Phần có LLM chưa đo |
| [assume.py](assume.py) | Liệt kê cách hiểu khác của một quy tắc, mỗi cách kèm hồ sơ ngắn nhất cho thấy nó khác | Phần LLM chọn cách hiểu chưa đo |
| [rules.py](rules.py) | Biên dịch quy phạm đã soạn thành quy tắc chạy được; thử bằng ví dụ trước khi đưa cho người duyệt | So với SQL của v9.0 ở 7 quy tắc, và với một bảng ca trả lời tay |
| [proofs.py](proofs.py) | Nối sự kiện trong luật với hoạt động, theo từng điều cần chứng minh: đủ, một phần, chưa rõ, không thấy được | Chấm lại câu trả lời LLM cũ. Mẫu hỏi mới chưa chạy |
| [references.py](references.py), [scope.py](scope.py) | Đọc tham chiếu chéo, tách từng ngoại lệ; thử giới hạn số tiền trên hồ sơ | Đối chiếu ngoại lệ của 6 khoản với bản đọc tay |
| [actions.py](actions.py), [lawcheck.py](lawcheck.py), [absence.py](absence.py) | Chọn việc tiếp theo: hỏi chính sách, chuyển người có quyền, tìm bản ghi, xác minh, xem tài liệu, báo ngoài phạm vi | Trên hồ sơ bị làm hỏng, và cả luồng với quyết định duyệt giả lập |

[study.py](study.py) nối các phần: câu hỏi, điều khoản, quy phạm, quy tắc, cách hiểu, ngoại lệ. [store.py](store.py) giữ điều con người đã
quyết. Mọi thứ máy đề xuất là ứng viên, và phiếu có ba trạng thái:

- **có**: quy tắc trở thành một kiểm tra trên hồ sơ. Một cách hiểu được duyệt thành câu hỏi cho người phụ trách chính
  sách, hỏi một lần cho mọi hồ sơ, và chỉ ở hồ sơ mà nó làm đổi kết quả.
- **không**: bỏ hẳn, không hỏi nữa.
- **để trống**: chưa có tác dụng. Việc vẫn tiếp tục theo quy tắc đã duyệt, kèm lời nhắc rằng phiếu còn thiếu quyết định.

Một quyết định mất hiệu lực khi câu chữ trên phiếu bị sửa, văn bản luật đổi, phiên bản v10 đổi, hoặc quy tắc mà nó
thuộc về không còn được duyệt. Câu trả lời của người phụ trách mất hiệu lực cùng với cách hiểu của nó, và không sống lại
khi cách hiểu được duyệt lại. Sáu câu hỏi viết tay thì khác: câu trả lời của chúng luôn có tác dụng, và nếu trái với phiếu thì màn hình nêu mâu thuẫn. Tệp này chứng minh điều gì đã được duyệt, không chứng minh ai duyệt.

Một thứ tự đúng không kết thúc công việc: chứng từ cho phần nhật ký không thấy được vẫn được yêu cầu. Mức bằng chứng được xét theo từng hoạt động và từng offer, nên một kênh đủ bằng chứng không che được kênh khác. Khi chưa có quy tắc
đã duyệt nào nói cần chứng từ gì, màn hình nói rõ điều đó thay vì báo đã xong.

## Thêm ở v10.2

| Tệp | Làm gì |
|---|---|
| [intake.py](intake.py) | Kiểm hồ sơ trước khi suy luận, dùng chung cho mọi đường gọi |
| [fields.py](fields.py) | Quyền theo từng trường: dùng để kiểm, nghe kết luận, xem giá trị |
| [explain.py](explain.py) | Tách trạng thái áp dụng, thứ tự, chỗ còn vướng và điểm |
| [choose.py](choose.py), [plan.py](plan.py) | Mọi việc hợp lệ, xếp theo số nghĩa vụ có thể khép chia chi phí giả định |
| [session.py](session.py) | Hỏi, kiểm lại quyền và bằng chứng, chọn tiếp, dừng có lý do |
| [dataset.py](dataset.py) | Nhập hồ sơ ngoài dev từ CSV hoặc JSONL, mỗi nguồn một thư mục |
| [passages.py](passages.py), [evidence.py](evidence.py), [importing.py](importing.py) | Trích dẫn đúng đoạn đã gửi, gói căn cứ, văn bản luật nhập từ tệp |

Lệnh, giới hạn và kết quả đo: [ho_so](../research/iciit2027/handoff/bang-chung/v102/ho_so/README.md),
[legal_kg](../research/iciit2027/handoff/bang-chung/v102/legal_kg/README.md),
[hd5](../research/iciit2027/handoff/bang-chung/v102/hd5/README.md),
[kg](../research/iciit2027/handoff/bang-chung/v102/kg/README.md),
[so với Kiên Quang](../research/iciit2027/handoff/bang-chung/v102/ss/README.md). Các số ở những mục dưới đây là của v10.0 và v10.1, trừ khi ghi khác.

## Bắt đầu từ đầu

Cần có trên máy: dữ liệu dev, kết quả dev còn nguyên của v9.0 (`results/loan/workflow_v90/dev`), và một bản nháp
(`results/loan/v10/draft.json`, hoặc `results/loan/lawkg/draft.json` của `lawkg`). Thiếu thứ nào thì lệnh `next` dừng và
nói thiếu gì.

1. `python -m v90 policy` đề xuất vai trò từ log dev. Người quản trị đọc và sửa `policy.json`, thêm người kiểm toán nếu cần.
2. `python -m v90 approve` ghi lại việc phê duyệt đúng nội dung đó. Chưa có bước này thì không ai xem được gì.
3. `python -m v10 law` lập phiếu `results/loan/v10/review.json`. Người duyệt ghi tên, rồi "có" hoặc "không" cho từng mục.
4. `python -m v10 next --person User_x --case Application_y` cho biết việc tiếp theo.

## Lệnh

Đặt `$env:OPENBLAS_NUM_THREADS=1`, `$py = "$env:USERPROFILE\.venvs\nsai-compliance\Scripts\python.exe"`, chạy từ thư mục gốc.

| Lệnh | Việc |
|---|---|
| `& $py -X utf8 -B -m v10 find "obligation to assess creditworthiness"` | Tìm điều khoản, không gọi API; chỉ hiểu tiếng Anh |
| `& $py -X utf8 -B -m v10 law` | Lập phiếu duyệt và đồ thị từ bản nháp đã có |
| `& $py -X utf8 -B -m v10 next --person User_x --case Application_y [--rule R07] [--have R07]` | Việc tiếp theo của một người với một hồ sơ dev. `--have R07`: đã xem tài liệu của kiểm tra đó; nếu có hai tài liệu thì ghi mã quy tắc mà màn hình nêu. `--have "W_Validate application"`: đã tìm bản ghi đó mà không thấy. `--scope "Art2(2)(c)=trong"` hoặc `=ngoài`: đã xem ngoại lệ đó, hồ sơ nằm trong hay ngoài khoản luật |
| `& $py -X utf8 -B -m v10 questions`, `answer Q1 --say có --person "..."` | Câu hỏi chính sách đang chờ; ghi câu trả lời |
| `& $py -X utf8 -B -m v10 dev` | Đo việc chọn bản ghi trên 125 hồ sơ dev, khoảng hai phút |
| `& $py -X utf8 -B -m v10 chain` | Chạy cả sáu phần trên dev với quyết định duyệt giả lập |
| `& $py -X utf8 -B -m v10.kg_control` | Đồ thị so với bảng cùng quan hệ và tìm chữ |
| `& $py -X utf8 -B -m v10.bench try` | Diễn tập phép so có và không có LLM, bằng câu trả lời giả |
| `& $py -X utf8 -B -m v10.usertest try`, `make`, `score X.csv Y.csv` | Phiếu ẩn danh cho người duyệt: diễn tập, tạo, chấm |
| `& $py -X utf8 -B -m v10.correlation measure`, `-m v10.proofs score` | Đo phần tìm luật và phần nối sự kiện, không gọi API |

### Giảm số lần gọi mô hình khi soạn quy tắc

Với `study`, dùng `--replay-cache THƯ_MỤC_CACHE` thay cho `--confirm-external` để phát lại đúng các yêu cầu
đã lưu. Cần `--law` trỏ tới một thư mục riêng có `law.json`, chưa có bản nháp hay phiếu duyệt. Thiếu phản hồi
thì dừng. Không dùng kèm `--data`. Có thể thêm `--symbolic-readings` để giữ mọi cách hiểu mà bộ kiểm tạo
được và bỏ qua bước hỏi mô hình chọn cách hiểu. Tùy chọn này có thể làm phiếu dài hơn. Khi dùng một mình
với `--confirm-external`, nó vẫn cho phép gọi mô hình ở các bước khác.

Xem [cách phát lại và đối chiếu chi phí](../research/iciit2027/handoff/SUA_LOI_LEGAL_KG_OFFLINE.md).

Năm lệnh sau gửi văn bản luật công khai và tên hoạt động ra ngoài bằng khóa của bạn. Không gửi hồ sơ nào. Câu đã nhận
được giữ lại, nên dừng giữa chừng thì chạy lại lệnh đó.

| Lệnh | Tối đa |
|---|---|
| `& $py -X utf8 -B -m v10 study --confirm-external` | 200 lượt. Soạn mọi khoản mà quy tắc của v9.0 dẫn tới |
| `& $py -X utf8 -B -m v10 study "Ngân hàng phải làm gì trước khi ký?" --confirm-external` | 200 lượt. Bắt đầu từ một câu hỏi, chưa biết điều khoản |
| `& $py -X utf8 -B -m v10.correlation measure --confirm-external` | 300 lượt |
| `& $py -X utf8 -B -m v10.proofs ask --confirm-external` | 80 lượt |
| `& $py -X utf8 -B -m v10.bench run --confirm-external` | 188 lượt nếu không có câu nào phải hỏi lại, khoảng 40 phút. So có và không có LLM |

## Tìm điều khoản

Đáp án không do ta soạn: bảng tương ứng chính thức trong Chỉ thị (EU) 2023/2225 cho biết điều nào của luật mới ứng với
điều nào của luật 2008. Tiêu đề của điều luật mới là câu hỏi. Có 32 câu có đáp án và 15 câu không có.

Trong 5 kết quả đầu, trên 32 câu có đáp án:

| Câu hỏi gồm | Cách tìm | Có ít nhất một đáp án | Đủ mọi đáp án | Số đúng chia tổng đáp án | Chia cho min(5, tổng đáp án) |
|---|---|---|---|---|---|
| Tiêu đề | Từ khóa (BM25) | 31/32 | 24/32 | 87,96% | 89,27% |
| Tiêu đề | Từ khóa và đồ thị luật | 30/32 | 24/32 | 86,40% | 87,71% |
| Tiêu đề và đoạn đầu | Từ khóa (BM25) | 32/32 | 18/32 | 76,79% | 77,81% |
| Tiêu đề và đoạn đầu | Từ khóa và đồ thị luật | 32/32 | 21/32 | 84,52% | 85,73% |

Bản v10.0 gọi nhầm cột cuối là "đủ đáp án". Tìm theo từ khóa luôn đưa ra 5 khoản, nên ở cả 15 câu không có đáp án nó đều
nêu căn cứ sai. Phép so với LLM tính các khoản nêu sai này vào precision.

Đồ thị không giúp khi câu hỏi chỉ có tiêu đề, và giúp khi câu hỏi dài hơn. Nhưng một bảng quan hệ thường, cùng các cặp
khoản, cho kết quả y hệt ở mọi nhóm câu ([kg_control.py](kg_control.py)). Phần hơn thuộc về các quan hệ, không thuộc về dạng đồ thị.
Tiêu đề luật mới thường lặp lại tiêu đề cũ, nên bài này dễ hơn câu hỏi của người thật.

## Tham chiếu và ngoại lệ

Bộ đọc tham chiếu thấy bốn cạnh sai trong đồ thị luật: Art25(2) tới Art5 và Art8, Art5(2) tới Art3, Art2(2) tới Phụ
lục I. Cả bốn thật ra dẫn sang văn bản khác. Một câu liệt kê nhiều trường hợp, như Art2(2) từ (a) đến (l), được tách
thành từng ngoại lệ để duyệt riêng. Với 6 khoản đã soạn, nó tìm đủ 34/34 chỗ loại trừ so với bản đọc tay
[exceptions.json](exceptions.json); tìm chữ được 12/34. Người đọc tay là Claude và đã từng thấy kết quả của máy, nên đây không phải nhãn
độc lập.

Trên hồ sơ, chỉ một loại ngoại lệ kiểm được: giới hạn số tiền ở Art2(2)(c). Nó cho ba kết quả: áp dụng thì hệ thống báo
hồ sơ có thể nằm ngoài phạm vi thay cho yêu cầu cũ; không áp dụng thì im lặng; chưa rõ thì nhắc xem trước. Cảnh báo còn cho tới khi có người ghi quyết định bằng `--scope`; đã xem tài liệu không làm nó mất đi. Không hồ sơ dev nào
nằm ngoài giới hạn này, nên tác dụng của nó mới được thử trên hồ sơ tổng hợp. Ngoại lệ khác, như thế chấp bất động sản, luôn là lời nhắc.

## Hai kiểu bằng chứng

- **Thứ tự hoạt động**, R07 và Art5(1): máy soạn từ văn bản luật.
- **Giá trị trên bản ghi**, Art8(1): điểm tín dụng của offer được ký phải được ghi. Máy soạn thứ tự và mốc ký; liên kết tới trường
  `CreditScore` do người viết trong [fields.json](fields.json), dựa trên trường mà R17 của v9.0 cũng đọc. Phiếu ghi rõ mục nào nối bằng tay.
  Quy tắc này không được tính vào số quy tắc máy tự sinh.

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

## Chọn bản ghi cần xin

Phép đo này chỉ xem bộ chọn có đòi đúng bản ghi để khôi phục kết quả kỹ thuật không. Nó không đo việc xin chứng từ, cách hiểu
đã duyệt, ngoại lệ hay lợi ích của LLM.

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

Bản v10.1 cho đúng các con số này: phần được đo không đổi so với v10.0 (commit `7eeaa3a`).

[protocol.py](protocol.py) đặt trước bốn phát biểu. Lượt 3.000 hồ sơ ngoài dev, External và D4 đã chạy đúng một lần, với mã của `7eeaa3a`:

| Tình huống | Chưa hỏi gì đã đúng | Chọn theo lý do | Mẫu cố định | Thói quen học từ dev |
|---|---|---|---|---|
| Lỗi lẻ, xem đủ | 41,8% | 63,0% · 1,60 | 59,9% · 1,85 | 60,9% · 2,40 |
| Lỗi lẻ, bị giới hạn quyền | 80,1% | 85,9% · 5,57 | 86,1% · 7,03 | 86,3% · 9,70 |
| Mất cụm, xem đủ | 47,4% | 75,6% · 2,22 | 65,9% · 2,65 | 70,0% · 3,57 |
| Mất cụm, bị giới hạn quyền | 79,5% | 90,1% · 6,05 | 86,6% · 7,09 | 88,0% · 9,81 |

- **N1 không đạt**: chọn theo lý do không hơn mẫu cố định khi lỗi lẻ và người xem bị giới hạn quyền.
- **N2 đạt**: không kém thói quen quá một điểm. **N3 đạt**: cần ít yêu cầu hơn thói quen.
- **N4 không đạt**: cận dưới của tỉ lệ báo vi phạm đúng là 0,88, dưới ngưỡng 0,90 đã đặt.

Ngưỡng giữ nguyên. Lượt này không chạy lại, kể cả với v10.1. Các hồ sơ đó từng có mặt trong vài phép đo gộp trước đây, nên không gọi là
bằng chứng độc lập hoàn toàn.

## Cả luồng trên dev

`python -m v10 chain` dùng bản nháp sáu khoản và **quyết định duyệt giả lập**. Nó cho biết tri thức đã duyệt có tới được hồ sơ
không, không cho biết quy tắc đúng luật.

- Từ 32 câu hỏi có đáp án: 31 câu tìm được điều khoản đúng, 2 câu có bản nháp, 1 câu thành quy tắc chạy được, 0 câu khớp một kiểm
  tra có sẵn. Chỗ hẹp nhất là số khoản đã soạn.
- R07: mọi hồ sơ đúng thứ tự đều được yêu cầu chứng từ, 64/64 nếu gửi online được tính và 54/54 nếu không, theo SQL của v9.0.
  Ở v10.0, 10 hồ sơ bị bỏ sót.
- Duyệt bừa có hại: ba trong bốn quy tắc máy soạn từ Art8(1) báo thiếu ở gần như mọi hồ sơ được kiểm.

## Không được viết

- "Tự động đọc luật thành quy tắc dùng được": mới có một quy tắc máy soạn từ sáu khoản khớp với kiểm tra có sẵn, là R07.
- "Giảm thời gian duyệt": chưa có người nào dùng thử. Phép đo đếm số yêu cầu.
- "Đồ thị tri thức giúp tìm tốt hơn": bảng cùng quan hệ cho kết quả y hệt.
- "LLM giúp tìm tốt hơn": chưa chạy phép so thật.
- "Độc lập", "chuyên gia xác nhận", hay "phát hiện vi phạm luật".
- Tỉ lệ giải quyết của cách chọn theo lý do mà không kèm cột "chưa hỏi gì đã đúng" và cột "thói quen".
