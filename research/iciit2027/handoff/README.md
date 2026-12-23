# Bàn giao LawKG trước hạn 10/01

**Cho agent nhận việc.** Hãy đọc phần A, kiểm tra bản vá trên cây mã của bạn, tích hợp hai sửa đổi và đưa ca nghiệm thu vào bộ test thường xuyên. Chạy phần B để hiểu ý tưởng. Dừng ở đó trước hạn nộp. Phần C mô tả thực nghiệm tiếp theo khi có dữ liệu và người đánh giá phù hợp.

**Cập nhật 23-12-2026.** Phần A đã tích hợp vào `lawkg/` 0.3: không áp lại bản vá. Phần C đã được xây ở [v10/](../../../v10/README.md). Phần dưới giữ nguyên như lúc bàn giao.

Bản vá mẫu chưa áp dụng vào mã làm việc. Nó được tạo trên nhánh `development/law-module`, HEAD `46fee51` **có thay đổi cục bộ**, bao gồm `lawkg/join.py` và `lawkg/tests/test_join.py` chưa được Git theo dõi. Nếu chỉ có bản clone tại commit này, cần đồng bộ phần LawKG đang làm trước. Giữ nguyên thay đổi của người khác. Không reset hoặc ghi đè tệp để ép bản vá khớp.

## A. Hai việc cần tích hợp

### A1. Sửa cạnh sai trong phạm vi LawKG

**Tái hiện.** Trong bản policy hiện tại, `Art25(2)` được nối nội bộ với `Art5` và `Art8`. Đoạn nguồn chứa `Article 5a(1) to (4)`, `Decision 1999/468/EC` và `Article 8 thereof`. Kiểm tra lại Điều 25(2) ở [văn bản EUR-Lex](https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=celex%3A32008L0048) khi duyệt sửa đổi. Đây là hiệu chỉnh hai tham chiếu đã biết, chưa phải bộ phân giải tham chiếu tổng quát.

1. [source.py](../../../lawkg/source.py) thêm `law_view()`. Giữ nguyên `policy()` có cache. Trả một bản nhìn với danh sách cạnh mới và danh sách cạnh đã tách kèm lý do, nguồn, đích và văn bản đích. Chỉ tách hai cặp nói trên khi đúng loại `REFERS_TO` và đúng dấu hiệu trong đoạn nguồn. Không tự tạo đích pháp lý mới.
2. Dùng **cùng bản nhìn** trong `source.clause()` và [graph.build()](../../../lawkg/graph.py). Lọc riêng chỗ thứ nhất vẫn để cạnh sai trong KG. Lọc riêng chỗ thứ hai vẫn sinh `MAY_LIMIT` sai qua `cited_by`. Hiển thị mục đã tách trong [review.markdown()](../../../lawkg/review.py).
3. Kỳ vọng trên tệp hiện tại có 189 tham chiếu gốc, 187 tham chiếu hoạt động. So cả tập cạnh và số lần xuất hiện, giữ `Art7 → Art5`, `Art7 → Art6`, `Art11(2) → Art11(1)`. Kiểm tra riêng việc không có văn bản trực tiếp cho thấy 64 cạnh gốc trỏ tới 20 nút cha, cả 20 đều có khoản con có văn bản. Không dùng điều kiện thiếu văn bản để xóa cạnh. Không suy từ `MAY_LIMIT` rằng ngoại lệ chắc chắn áp dụng.

### A2. Tách quan sát trên log khỏi kết luận pháp lý

**Tái hiện.** Dùng hai sự kiện hoàn tất, gửi A rồi chấp nhận A. Gắn `gaps=("chưa rõ nội dung",)`. Kết quả cho người đọc phải là “đúng thứ tự, thiếu bằng chứng”. Bỏ cả hai ID thì kết quả phải là “chưa xác định offer”. Đổi lần gửi sang B thì “không thấy bước trước” cho A. Cả ba trường hợp đều chưa đủ căn cứ kết luận tuân thủ hoặc vi phạm.

- [readings.py](../../../lawkg/readings.py) chuẩn hóa ID bằng `identifier` có sẵn. Khi cách đọc yêu cầu cùng offer, không ghép hai ID trống. Nếu một mốc trước không rõ ID có thể giải thích bước thiếu thì trả trạng thái chưa rõ. Giữ thứ tự nghiêm ngặt, lifecycle hoàn tất và cách tính hạn cũ. Một quyền sử dụng ngoài hạn không tự biến thành vi phạm.
- Tạo `Observation(result, gaps, conditions)`. Hai cách đọc cùng thứ tự với khoảng trống khác nhau vẫn đồng ý về thứ tự. Hợp các phần còn thiếu, giữ điều kiện. Nếu cùng dữ liệu xác định mà hai cách đọc khác kết quả thì báo “tùy cách hiểu”. Không so chuỗi đã thêm cảnh báo. Không tự suy rằng danh sách `gaps` rỗng là đủ chứng cứ. Khi ghép hai lựa chọn trùng cấu trúc, bảo toàn các khoảng trống.
- [review.tally()](../../../lawkg/review.py) tổng hợp từng hồ sơ trước rồi mới định dạng. [__main__.check()](../../../lawkg/__main__.py) nêu rõ quan sát, điều kiện và phần chưa chứng minh. `check` hiển thị chi tiết theo cách đọc, chưa phải phiếu riêng cho từng hồ sơ.
- **Tương thích.** Bản vá giữ tên `MET`, `BROKEN` và `UNUSED` nhưng đổi giá trị hiển thị của chúng. Rà nơi khác so sánh chuỗi cũ, nhất là mã ngoài repo. Nếu có bên tiêu thụ phụ thuộc chuỗi cũ, giữ mã kỹ thuật và đổi riêng bộ định dạng. Cập nhật hai đoạn tương ứng trong [README LawKG](../../../lawkg/README.md). Bản vá không thay phần kiểm tra chữ ký. Thay mã LawKG sẽ đổi `review.code_digest()`, vì vậy người duyệt cần duyệt lại trước khi sử dụng bản mới. Không tự ký lại.

### Lệnh bàn giao

Chạy tại thư mục gốc với Python của dự án. Trên máy hiện tại dùng `$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"`. [Bản vá](lawkg.patch) chỉ chạm năm tệp Python trong `lawkg/`. [20 ca nghiệm thu](acceptance.py) chạy tường minh, có kiểm tra cả câu chữ tiếng Việt.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$dir = "research/iciit2027/handoff"
git status --short
git apply --stat "$dir/lawkg.patch"
git apply --check "$dir/lawkg.patch"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider lawkg/tests
& $py -B -X utf8 -m pytest -q -p no:cacheprovider "$dir/acceptance.py"
```

Trước khi tích hợp, đọc diff. Chỉ dùng khối sau **một lần** nếu tác vụ tích hợp đã được giao và cây mã khớp. Nếu `--check` thất bại, so với A1 và A2 rồi ghép tay phần còn thiếu. Không áp lại phần đã được người khác sửa.

```powershell
git apply --check "$dir/lawkg.patch"
if ($LASTEXITCODE -ne 0) { throw "Cần so sánh với thay đổi cục bộ" }
git apply "$dir/lawkg.patch"
if ($LASTEXITCODE -ne 0) { throw "Dừng và kiểm tra diff" }
& $py -B -X utf8 -m pytest -q -rs -p no:cacheprovider lawkg/tests "$dir/acceptance.py"
git diff --check -- lawkg
```

| Môi trường đã kiểm tra | Kết quả |
|---|---|
| Cây làm việc trước bản vá | 94 kiểm thử cũ đạt. Bộ nghiệm thu mới có 3 đạt, 17 chưa đạt, bao gồm 5 biến thể ID thiếu |
| Bản sao tạm đã áp dụng bản vá, có bản nháp cục bộ | 114/114 đạt. Không thay 94 kiểm thử cũ |
| Máy thiếu `results/loan/lawkg/draft.json` | Kiểm thử đối chiếu bản nháp có sẵn sẽ bị bỏ qua. Ghi rõ điều này, không gọi API để bù |

**Điểm dừng.** Khi tích hợp, chuyển các ca nghiệm thu vào bộ test thông thường, ví dụ `lawkg/tests/test_observations.py`, tránh duy trì hai bản. Bộ nghiệm thu đã gồm cấu trúc trùng nhưng khác `gaps`, ID thiếu một phía, ID thiếu không liên quan, báo cáo và CLI chạy trong thư mục tạm. Nếu có lỗi thì sửa nguồn hoặc rà lại yêu cầu, không làm yếu kiểm thử để lấy số đẹp. Ghi rõ phạm vi còn hở như nguồn tạo trùng, nhóm trộn sự kiện cấp hồ sơ với cấp offer và dữ liệu thời gian chưa xác định.

Không sửa `v90/`, `openlaw/`, policy gốc, cấu hình hay kết quả cũ. Không chạy D4, `draft`, `show`, `approve` hoặc `check` trên dữ liệu nghiên cứu trong đợt sửa này. Các kiểm thử hiện tại xác minh cơ chế phần mềm, không đo độ chính xác pháp lý hoặc mức giảm việc.

## B. Một ví dụ chạy được để hiểu hướng nghiên cứu

Chạy [r07_demo.py](r07_demo.py) từ thư mục gốc. Bản minh họa chạy được cả trước khi áp dụng bản vá. Lệnh đầu dùng câu trả lời mẫu. Lệnh sau đọc lại bản nháp có sẵn nếu máy có tệp. Cả hai dùng cùng chín tình huống giả lập.

```powershell
& $py -B -X utf8 -m research.iciit2027.handoff.r07_demo
& $py -B -X utf8 -m research.iciit2027.handoff.r07_demo --draft
```

**Điểm cần hiểu.** Khi người kiểm duyệt thấy “thiếu căn cứ”, gợi ý tiếp theo phải chỉ ra thứ đang thiếu. Có thể đó là cách hiểu chính sách, có thể là chứng từ riêng của hồ sơ. So sánh hai cách đọc trên cùng một hồ sơ để phân biệt.

1. [join.questions_for](../../../lawkg/join.py) so khớp bản nháp với quy tắc đã có. Trong R07, cách đọc thứ hai chấp nhận thêm `O_Sent (online only)`. Lấy phép biến đổi từ câu hỏi vừa sinh. Chỉ dùng Q1 viết tay để kiểm tra kết quả tương đương. Ví dụ này **đã biết điều khoản và R07**, chưa kiểm tra năng lực tự tìm luật.
2. Nếu người nhận không có quyền, ví dụ trả một thông điệp chung trước khi gọi bộ kiểm. Nếu có quyền, gọi [sql](../../../v90/core/sql.py) hai lần với cùng cách kiểm đúng đối tượng. Lần thứ hai dùng [read_as](../../../openlaw/questions.py) áp dụng thay đổi vừa đề xuất. Hai nhãn SQL sau đây chỉ mô tả phép kiểm kỹ thuật.
3. Chọn một hành động đầu tiên theo bảng. Khi đã làm rõ chính sách, vẫn phải xem xét tài liệu của từng hồ sơ.

| Tình huống | Mặc định / đọc thêm online | Hành động |
|---|---|---|
| Gửi A online, nhận A. Thay kênh của B cũng vậy | VIOLATION / SATISFIED | Hỏi người phụ trách chính sách có tính kênh online cho mục đích này hay không |
| Gửi A bằng kênh có thư, nhận A | SATISFIED / SATISFIED | Xin nội dung A nếu còn thiếu. Nếu đã có, chuyển sang xem nội dung |
| Chỉ thấy B được gửi, nhận A | VIOLATION / VIOLATION | Đối chiếu tính đầy đủ lịch sử A. Không mượn bằng chứng B |
| Thiếu mã đối tượng | UNKNOWN / UNKNOWN | Xác minh nguồn và liên kết trước |
| Chưa có mốc nhận | INACTIVE / INACTIVE | Ghi nhận chưa thấy mốc kích hoạt |
| Hai lịch sử khác nhau, người nhận không có quyền | Không đưa ra nhãn | Cùng một thông báo chuyển người có quyền |

Đã chạy khớp 9/9 ca với từng nguồn đầu vào. Hai lần chạy này dùng lại chín ca, không cộng thành 18 mẫu. `ASK_POLICY_ONCE` chỉ là đề xuất hành động. Chưa có kho lưu quyết định để chống hỏi lặp. `allowed` và `content_present` là cờ mô phỏng. Chưa đo quyền truy cập thực, rò rỉ thông tin, độ chính xác pháp lý, thời gian tiết kiệm hoặc đóng góp riêng của LLM.

## C. Sau hạn nộp, triển khai từng bước với R07 trước

Sáu chức năng dùng chung một chuỗi dữ liệu. Tách giai đoạn LLM soạn đề xuất khỏi giai đoạn xử lý hồ sơ. Bắt đầu bằng địa chỉ điều khoản đã cho để kiểm tra các bước sau. Chỉ sau đó mới thay đầu vào bằng truy xuất tự động và báo riêng hai chế độ. Tên tệp dưới đây là **đầu ra đề xuất**, chưa được tạo.

| Bước | Đầu vào → đầu ra tối thiểu | Kiểm tra để giữ hoặc dừng |
|---|---|---|
| 1. Tự tìm điều khoản | Câu hỏi nghiệp vụ không chứa số điều → `candidates.jsonl` gồm ID, đoạn gốc, hạng và vai trò dự kiến | Quét 92 đơn vị có nội dung và xếp hạng từ khóa làm đối chứng. Chỉ so LLM khi có bộ câu hỏi độc lập, gồm cả ca không có điều phù hợp. Không lấy quan hệ R07–Art5 đã biết làm đáp án cho chính bước sinh |
| 2. Đề xuất cách đọc | Đoạn gốc và định nghĩa → `readings.jsonl` ghi hai cách đọc khác nhau đúng một giả định, kèm câu trích | Giữ biến thể có ca làm kết quả thay đổi khi dữ kiện cố định. Nếu chưa phân biệt được thì ghi rõ. Không coi hai cách diễn đạt đồng nghĩa là hai phát hiện |
| 3. Đề xuất quy tắc | Chủ thể, nghĩa vụ/quyền, điều kiện, trước, sau, hạn, câu trích → bản nháp theo `lawkg.extract` | Tái dùng `verify` và `readings`. Chỉ nhận toán tử đã hỗ trợ. Từ chối câu trích sai, đảo trước/sau, đổi quyền thành nghĩa vụ hoặc làm mất điều kiện. Không chạy mã do mô hình sinh |
| 4. Nối luật với log | Từng mệnh đề và từ điển hoạt động → `links.jsonl` với mệnh đề, hoạt động, phạm vi đối tượng, lifecycle, mức hỗ trợ và phần thiếu | Gửi A có thể chứng minh có dấu vết gửi A. Nội dung tài liệu vẫn cần nguồn khác. Chấm riêng trực tiếp, một phần và không quan sát được. Không ép mọi mệnh đề phải có ánh xạ |
| 5. Xét tham chiếu và ngoại lệ | Điều gốc và các cạnh → `dependencies.jsonl` gồm văn bản, điều đích, quan hệ, điều kiện, trạng thái duyệt | Đối chiếu với văn bản, giữ cấp cha có con, xử lý chu trình. Nếu chưa rõ điều kiện thì giữ câu hỏi mở. So truy xuất toàn văn và tra bảng cùng bộ cạnh đã duyệt trước khi quy lợi ích cho KG |
| 6. Chọn việc cần làm tiếp | Kết quả các cách đọc, bằng chứng đã có và quyền người nhận → `actions.jsonl` gồm hành động, lý do, tài liệu còn thiếu, vai trò nhận | Bắt đầu bằng bảng B. Với cùng phần dữ kiện được xem, thay dữ kiện ẩn phải giữ nguyên phản hồi cho người nhận. Không xin lại tài liệu đã có. Chỉ gộp câu hỏi chính sách khi cùng phiên bản luật, phạm vi, giả định và chính sách quyền |

**Thứ tự làm thực tế.** Bắt đầu bằng B và bước 6 trên bản nháp đã có. Tiếp theo kiểm tra 2–5 bằng các đầu vào kiểm soát được. Làm bước 1 sau khi có câu hỏi và căn cứ độc lập. Chỉ thử R17 sau khi có ca đối chứng cho R07. Nếu nhiều quy tắc chỉ có một câu hỏi luật, đo việc chọn giữa hỏi chính sách, xin tài liệu và chuyển quyền. Đếm số câu hỏi bị lặp cũng hữu ích hơn xếp hạng một lựa chọn duy nhất.

**Tiêu chí khoa học.** Với việc nối sự kiện, F1 hiện có 46,15% trên tập đầy đủ. Loại bốn mục hỗ trợ một phần thì F1 còn 53,33% trên tập khác. Chênh lệch chưa giải thích được nguyên nhân lỗi. Với quyết định tiếp theo, so ba cách trên cùng hồ sơ và ngân sách gồm danh sách cố định, bộ chọn theo bảng B, và bộ chọn có đề xuất của LLM. Đếm yêu cầu thừa, hồ sơ làm rõ được, lần bỏ qua bằng chứng cần thiết và kết luận vượt căn cứ. Đo thời gian bằng người thật nếu có. Giữ D4 làm kết quả lịch sử vì đã xem. Muốn xác nhận độc lập, chốt phương pháp và đánh giá trên tình huống mới chưa dùng để thiết kế, có người gán nhãn độc lập.

**Đoạn có thể dùng cho hướng tiếp theo của bài.** Chúng tôi sẽ nghiên cứu liệu việc so sánh các cách diễn giải trên cùng hồ sơ có giúp xác định lúc nào cần hỏi về chính sách, lúc nào cần bổ sung chứng từ và lúc nào cần chuyển cho người có thẩm quyền. Đánh giá dự kiến so sánh với danh sách yêu cầu cố định, xét số yêu cầu không cần thiết, lỗi bỏ sót và thông tin có thể suy ra từ lời giải thích. Xem các công trình về [truy xuất căn cứ](https://aclanthology.org/2023.eacl-main.203/), [đối chiếu cách hình thức hóa](https://aclanthology.org/2026.emnlp-main.2011/) và [hỏi bổ sung khi thiếu dữ kiện](https://aclanthology.org/D18-1233/).

[Xem biên bản phản biện ban đầu](../PHAN_BIEN_LLM_VA_KG.md).
