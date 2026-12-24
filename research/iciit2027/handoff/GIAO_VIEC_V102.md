# Phiếu công việc v10.2 · Từ văn bản luật đến quyết định hỗ trợ người duyệt

[Prompt và giới hạn thực hiện](CHOT_V102.md) · [Bảng điền kết quả](NGHIEM_THU_V102.md)

**Mục tiêu nghiệm thu** là chứng minh bằng mã chạy thật rằng hệ thống gắn đúng quy phạm với đúng bằng chứng, giải thích cho đúng người và giúp họ chọn việc tiếp theo khi căn cứ còn thiếu. Không đặt trước kết quả phải tốt hơn đối chứng. Tất cả 10 mục đều thuộc đợt chốt này. P0 làm trước, P1 cũng phải chuẩn bị trước khi bàn giao.

| STT | Ưu tiên | Đầu việc | Mã kiểm |
|---|---|---|---|
| 01 | P0 | [Hoàn thành Legal KG và nối vào giao diện hồ sơ](#viec-01) | K1, K2, K3, K4, K5, K6, K7, B1, B2, B3, B4, B5, B6, B7, C1, C2, C3, I1 |
| 02 | P0 | [Sửa 5 nhóm lỗi đã tái hiện](#viec-02) | H1, H2, H3, H4, H5 |
| 03 | P0 | [Thống nhất kiểm tra chất lượng bằng chứng](#viec-03) | D1, D2 |
| 04 | P0 | [Xử lý các cách diễn giải loại trừ nhau](#viec-04) | D3 |
| 05 | P0 | [Phân quyền theo từng thuộc tính](#viec-05) | PQ1, PQ2, I2 |
| 06 | P0 | [Chọn hành động tiếp theo và kiểm chứng lại](#viec-06) | HD1, HD2, HD3, HD4, HD5, I3 |
| 07 | P0 | [Đo lợi ích riêng của KG so với bảng quan hệ](#viec-07) | KG1, KG2 |
| 08 | P0 | [So sánh đầu cuối với Kiên Quang](#viec-08) | SS1, SS2, SS3 |
| 09 | P1 | [Nhận hồ sơ bên ngoài tập dev](#viec-09) | CLI1 |
| 10 | P1 | [Chuẩn bị thử nghiệm người duyệt thật](#viec-10) | ND1 |

## Luồng cần chứng minh

```text
Văn bản luật → Legal KG → Quy tắc đã duyệt ─────────┐
                                                   ├→ Liên kết luật với bằng chứng
Event Log → Kiểm tra đầu vào → Event KG / hồ sơ ───┘             │
                                                                 ↓
                       Xác định quyền, lọc dữ kiện theo mục đích
                                      ↓
                       Kiểm chứng symbolic trên phần được phép
                                      ↓
           Thiếu dữ kiện · Mâu thuẫn · Sai đối tượng · Ngoại lệ · Thiếu quyền
                                      ↓
                       Đánh giá căn cứ và độ tin cậy
                           ↙                        ↘
                   Đủ căn cứ                       Còn mở
                        ↓                              ↓
                 Kết luận có căn cứ       So lợi ích và chi phí của việc hợp lệ
                        │                  Hỏi chính sách / Xin hồ sơ / Chuyển quyền
                        │                              ↓
                        │                Có dữ kiện mới → Kiểm chứng lại từ bước liên kết
                        │                Hết việc hợp lệ → Giữ mở, ghi lý do
                        └──────────────────────────────┘
                                      ↓
                        Giải thích theo quyền người nhận
```

Đây là luồng chức năng cần kiểm. Kiểm quyền ngay từ khi nhận yêu cầu và lặp lại trước mỗi lần đọc, chuyển giao hoặc hiển thị. Chỉ rõ đoạn nào dùng Event KG, bảng, SQL hay bản ghi trực tiếp. Nếu một đường không đi qua KG thì ghi đúng đường thực thi. Không buộc chuyển mọi phép kiểm sang truy vấn đồ thị.

## Thứ tự thực hiện

Đọc phiếu và chạy đối chiếu ban đầu. Hoàn tất 01–06 trước khi đánh giá 07–08. Chuẩn bị 09–10, chạy lại các đường tích hợp I1–I3, rồi hoàn thành R1–R2. Nếu cần dữ liệu bên ngoài ở bất kỳ bước nào, ghi mục chờ riêng và tiếp tục phần độc lập. Mọi lần sửa sau khi đo đều phải đối chiếu lại phần bị ảnh hưởng.

## Chuẩn bị mốc so sánh

1. Đọc `AGENTS.md`, dùng CodeGraph trước khi tra mã nếu có `.codegraph/`. Kiểm tra `git status -sb`, HEAD, thay đổi chưa commit và tệp mới. Không dựa riêng vào HEAD. Ghi dấu mã v10 và mã lawkg, tệp nguồn, phiên bản công cụ vào biên bản mới.
2. Đọc [báo cáo ĐL02](bang-chung/kiem_kg_luat/README.md), [kết quả gốc](bang-chung/kiem_kg_luat/ket_qua.json), [ĐL01](bang-chung/KIEM_DOC_LAP.md) và [bảng nghiệm thu v10.1](NGHIEM_THU_V10.md). Dấu v10 khi ĐL02 đo là `8fe272c1f961`. Nếu mã đã đổi thì tái hiện trên bản mới, không mặc định lỗi còn tồn tại.
3. Chạy các lệnh ngoại tuyến ở cuối tài liệu trước khi sửa. Lưu đầu ra riêng. Khi có lỗi, tìm đến hàm gây lỗi và kiểm tra đường gọi thật.
4. Đọc [rà soát hồ sơ](bang-chung/kiem_ho_so/README.md). Ghi lại thay đổi chưa commit, dấu mã của cả tệp mới, phiên bản cấu hình, dữ liệu, mô hình và trạng thái duyệt. Khi mã đổi, đánh dấu mục phụ thuộc cần kiểm lại. Không tính lại mốc lịch sử bằng mã mới.
5. Với mỗi nhóm cho kết luận, giữ một ca đúng, một ca sai và một ca thiếu căn cứ khi có thể. Dùng các tệp kiểm độc lập làm mốc bất biến. Đưa các ca hồi quy tương đương vào bộ test sản phẩm. Không thay tiêu chí bằng việc chỉ đếm test.

<a id="viec-01"></a>

## 01 · Legal KG và tích hợp

- Giữ nguyên JSON chính sách cũ dùng chung, nhãn, ngưỡng, kết quả lịch sử và bằng chứng nghiệm thu v10.1. Tách đầu ra v10.2 theo nguồn và phiên bản. Chế độ nhập mới không được âm thầm lấy kết quả từ JSON cũ, tệp nháp cũ hoặc danh mục BPIC. Dữ liệu nghiệp vụ có thể nạp riêng ở bước ánh xạ.

### K1–K7 · Kiểm ngữ nghĩa và căn cứ

Các ca gốc ở [ca_nghiem_thu.py](bang-chung/kiem_kg_luat/ca_nghiem_thu.py). Giữ nguyên tệp làm mốc và đưa các ca hồi quy tương đương vào bộ test chính. Không chỉ sửa để khớp ví dụ.

| Mã | Việc cần làm | Điều kiện nghiệm thu |
|---|---|---|
| K1 | Thống nhất loại quy phạm được hỗ trợ giữa trích xuất, liên kết, `study.draft`, `refusal` và `compile_norm`. | Câu cấm X trước Y không gây `KeyError`, không thành nghĩa vụ làm X. Nếu toán tử chưa hỗ trợ, từ chối rõ lý do và giữ bản nháp để duyệt. Thử quy tắc đối lập chỉ đổi phủ định. |
| K2 | Gắn vị trí nguồn cho chủ thể, tình thái, hành động, đối tượng, điều kiện và thời hạn. | Art8(1) phải phát hiện chủ thể không có căn cứ và cụm danh từ bị gán làm hành động. Xử lý riêng chủ thể ẩn, bị động, đồng tham chiếu và nghĩa vụ của quốc gia. Không tự phê duyệt chỉ vì đúng mẫu JSON. |
| K3 | Đọc chính xác dải và danh sách điểm trước hoặc sau tên khoản. | Art2(3) dẫn 3 điểm của Art4(2). Art2(5) và Art2(6) dẫn lần lượt 9 và 11 điểm của Art10(2). Giữ dấu hiệu lựa chọn quốc gia và câu dẫn. Không mở rộng thành toàn khoản. |
| K4 | Dùng chung tập cạnh đã phân giải cho truy xuất, KG xuất và phiếu. Phân loại theo từng lần dẫn chiếu. | Art6(1) giữ quan hệ tới Art2(3), (5), (6). Câu cuối Art6(3) không làm mất quan hệ của câu đầu. Đối chiếu 12 cặp từng bị lệch và ghi lý do giữ, loại hoặc chờ duyệt. Không nhập dẫn chiếu văn bản ngoài thành dẫn chiếu nội bộ. |
| K5 | Chia đoạn theo cấu trúc, kèm câu dẫn và mã đoạn. Đối chiếu trích dẫn với chính đoạn LLM đã nhận. | Trích dẫn nằm ngoài đầu vào bị từ chối hoặc truy xuất bổ sung trước khi dùng. Có ca tìm trúng cuối Art5(1) và ca âm lấy từ đoạn chưa gửi. |
| K6 | Định danh theo văn bản, phiên bản, ngôn ngữ, điều, khoản, điểm, tiểu điểm và câu. | Art8(99) không biến thành Art8. Giữ nguyên Art2(2a) ở phiên bản có khoản đó. Phiên bản thiếu đích phải báo chưa phân giải. |
| K7 | Tách quyền có thời hạn, nghĩa vụ có thời hạn và điều cấm. Biểu diễn sự kiện kích hoạt, mốc tính, đơn vị lịch, ngoại lệ. | Phân biệt Art14(1) và nghĩa vụ hoàn trả Art14(3)(b). Thử trước, đúng và sau hạn, thiếu mốc, nhiều mốc. Có quy phạm trong KG không đồng nghĩa log có thể chứng minh nó. |

### B1–B7 · Hoàn thành module và đường gọi thật

- **B1 · Đầu vào.** Tận dụng [bản thử PDF](bang-chung/kiem_kg_luat/pdf_to_candidate.py) và [13 ca kiểm](bang-chung/kiem_kg_luat/kiem_ban_thu.py). Bản thử chỉ đọc một PDF có dấu đã biết. Đưa phần dùng chung vào mã sản phẩm. Tách bộ đọc PDF, HTML và FORMEX/XML, chuẩn hóa về cùng mô hình và kiểm bằng mẫu từng định dạng. Ưu tiên nguồn có cấu trúc. Nếu chưa hỗ trợ định dạng hoặc bố cục, báo rõ giới hạn. Không bỏ chốt kiểm phiên bản chỉ để nhận tệp khác.
- **B2 · Cấu trúc.** Có lệnh nhập tệp mới, xuất KG ứng viên và báo cáo phần chưa phân giải. Bảo toàn trang, khối hoặc đường dẫn XML/HTML, vị trí gốc, bảng ánh xạ sau chuẩn hóa và nội dung kế thừa. Trên bản gốc, đối chiếu 32 tiêu đề, 79 khoản, 3 phụ lục, 92 đơn vị có chữ và 127 vị trí điểm. Các số này chỉ là mốc hồi quy của một văn bản. Không dùng số nút hoặc cạnh làm mục tiêu tối ưu.
- **B3 · Tham chiếu.** Phân biệt dẫn chiếu thông thường, định nghĩa, giới hạn một phần, loại trừ, ngoại lệ của ngoại lệ và lựa chọn quốc gia. Thử [TULIT](https://github.com/AlessioNar/tulit) cho nguồn có cấu trúc và [LexRef](https://github.com/Lexparency/lexref) để đối chiếu. Xem tương thích Python, giấy phép và khả năng chạy offline trước khi thêm phụ thuộc. Báo rõ thư viện nào đã chạy, thư viện nào mới khảo sát. Không buộc thay thư viện nếu kết quả thực tế kém.
- **B4 · LLM và symbolic.** LLM chỉ đề xuất trường ngữ nghĩa kèm căn cứ. Kiểm tra cấu trúc, đích, vai trò, phủ định, điều kiện và thời gian bằng mã xác định. Giữ lý do từ chối, không tự tạo dữ kiện bị thiếu. Đổi văn bản, quy phạm, liên kết hoặc điều kiện phụ thuộc phải vô hiệu hóa đúng phê duyệt cũ. Chỉ nội dung đã qua kiểm tra và phê duyệt hợp lệ được kích hoạt.
- **B5 · Truy xuất.** Tách xếp hạng khoản chính khỏi lấy định nghĩa, ngoại lệ và điểm phụ thuộc. Không nối tất cả khoản con rồi tự động cộng điểm. So sánh BM25, KG hiện tại, mở rộng toàn bộ, phương án chọn lọc và bảng SQL cùng quan hệ, cùng ngân sách. Báo riêng chi phí gói căn cứ ngoài top 5. Tách lỗi trích xuất khỏi lợi ích của cách lưu đồ thị.
- **B6 · Tích hợp.** Cung cấp lệnh CLI có thể chạy trên thư mục đầu ra trống. Chứng minh tệp nguồn mới thực sự thay đổi đồ thị, phiếu và hành động trong ca nghiệp vụ phù hợp. Thử đổi đúng một điểm hoặc từ phủ định trong một tài liệu giả lập, giữ ca không liên quan ổn định. Làm ca tích hợp từ nhập văn bản tới R07, Art8(1) và một quy phạm chưa có trong danh mục cũ. Không sửa lõi BPIC để ép khớp.
- **B7 · Khả năng chuyển đổi.** Thử trên ít nhất một văn bản khác ngoài 2008/48/EC và một ca khác phiên bản. Ghi mã nguồn, ngôn ngữ, ngày, phạm vi, lỗi và các bước viết tay. Nếu chỉ có mẫu giả lập, ghi rõ kiểm thử kỹ thuật và giữ mục đánh giá văn bản thật mở.

### C1–C3 · Đo và ghi nhận giới hạn

- **C1.** Báo riêng cấu trúc, độ đúng đích dẫn chiếu tới điểm, loại quan hệ, chủ thể, tình thái, điều kiện, thời hạn, tỷ lệ đảo nghĩa lọt qua và số bản nháp cần duyệt. Ghi tử số, mẫu số, nguồn nhãn và ca chưa có đáp án. Chỉ tính F1 ngữ nghĩa khi có nhãn phù hợp.
- **C2.** Đo lại 32 câu có đáp án và cả 47 câu, gồm 15 câu khóa rỗng. Giữ chỉ số đủ đáp án, precision, recall, F1, số câu trả lời khi khóa rỗng và ngân sách. Mốc KG với tiêu đề và đoạn đầu là 21/32, F1 trên 32 câu là 0,534. Nối toàn bộ khoản con từng giảm xuống 0,502. Không chỉnh ngưỡng để làm đẹp kết quả.
- **C3.** Chuẩn bị giao thức gán nhãn độc lập khi còn thiếu gold. Không nhận 34/34 cặp nguồn–đích cũ làm bằng chứng đủ toàn bộ ngữ nghĩa. Không suy ra mức tăng độ phủ BPIC từ số liệu luật.
- **I1.** Chạy từ tệp nguồn mới đến KG ứng viên, phiếu, phê duyệt mô phỏng trong thư mục tạm, quy tắc kích hoạt, kiểm hồ sơ và thông báo người duyệt. Dùng R07, Art8(1) và một quy phạm ngoài danh mục cũ theo B6. Cho thấy thiếu duyệt hoặc bị bác thì quy tắc không hoạt động. Thay đúng một điểm hoặc từ phủ định, kiểm đường phụ thuộc thay đổi và ca không liên quan giữ nguyên. Không trỏ về nháp cũ.

<a id="viec-02"></a>

## 02 · Sửa năm nhóm lỗi hồ sơ

Dùng [14 ca bổ sung](bang-chung/kiem_ho_so/phan_vi_du.py) làm mốc. Lần rà soát trước có 10 ca trượt, 4 ca đạt. Mục tiêu là giữ đủ các đối chứng và giải quyết toàn bộ ca trượt. Không loại ca, đánh dấu bỏ qua, hạ yêu cầu, đổi câu thông báo để né kiểm tra hoặc luôn trả UNKNOWN.

| Mã | Vị trí cần kiểm tra | Điều kiện nghiệm thu |
|---|---|---|
| H1 | `v10/desk.py`, đầu vào `ask` và `work` | Chặn bằng chứng lẫn hồ sơ trước khi xét quyền và suy luận. Kiểm tra tính nhất quán nguồn và phiên bản nếu có. Hồ sơ hợp lệ vẫn chạy. Người không có quyền không phân biệt được hồ sơ hỏng, tồn tại hay không tồn tại qua thông báo. |
| H2 | `v10/rules.py`, `instances` | Khi `every=False`, xét toàn bộ kích hoạt sớm nhất cùng thời điểm. Nếu các thứ tự hợp lệ cho kết luận khác nhau, giữ UNKNOWN và chỉ ra điểm cần xác minh. Đảo hàng không đổi kết quả. Kiểm cả trường hợp đồng thuận và `every=True`. |
| H3 | `v10/scope.py`, `state` | Đối chiếu từng offer đã chấp nhận với đúng một bản ghi tạo hợp lệ, hoàn tất, đúng thời gian. Trùng A không thay cho thiếu B. Bằng chứng thiếu, bị che hoặc mâu thuẫn giữ OPEN. Kiểm hai biên số tiền và hai phía, giữ phân biệt ngoại lệ với kết luận cuối. |
| H4 | `v10/rules.py`, `_filled` và hàm đọc số tiền | Kiểm kiểu trước khi ép số. Loại boolean, NaN và vô cực kể cả dạng chuỗi. Phân biệt thiếu dữ liệu, số 0 và giá trị không đạt theo từng trường. Kiểm giá trị hợp lệ, không để hỏng hồ sơ khác. |
| H5 | `v10/actions.py`, `merged` và `v10/desk.py`, `say` | Mở cùng tài liệu một lần nếu phù hợp. Giữ đủ nội dung phải xem theo quy tắc và offer trong phạm vi quyền. Đảo thứ tự vẫn đủ nội dung. Xác nhận một mục không đóng các mục chưa kiểm. Kiểm qua cả lượt hỏi tiếp theo. |

<a id="viec-03"></a>

## 03 · Kiểm tra chất lượng bằng chứng trước và sau suy luận

- **D1.** Dùng chung điều kiện kiểm đầu vào cho CLI, đường gọi trực tiếp, người duyệt và xử lý theo lô. Kiểm mã hồ sơ, nguồn và phiên bản, EventID, OfferID, lifecycle, thời gian, kiểu số, liên kết treo và bản ghi trùng. Nếu không thể xác định hồ sơ, cách ly đầu vào. Nếu chỉ một bằng chứng có vấn đề, đánh dấu nghĩa vụ bị ảnh hưởng và giữ phép kiểm độc lập còn hợp lệ. Không tự tạo sự kiện. Kiểm cùng tình huống qua hai đường gọi và thử hai hồ sơ trùng OfferID.
- **D2.** Sau kiểm symbolic, tách trạng thái áp dụng, kết quả về thứ tự, mức đủ bằng chứng và độ tin cậy. Mỗi kết luận truy được phiên bản quy tắc, căn cứ, đối tượng và lý do. Nếu thiếu, mâu thuẫn, sai liên kết, còn ngoại lệ hoặc không đủ quyền, giữ rõ loại vướng mắc trong phần nội bộ. Đầu ra phải đúng quyền. Điểm cao không bù được điều kiện bắt buộc bị thiếu. Chỉ suy vi phạm từ sự vắng mặt khi có căn cứ về tính đầy đủ của nguồn và khoảng quan sát. Kiểm cả trường hợp chưa hết hạn, mất toàn bộ một sự kiện và kết luận trùng đáp án nhưng dùng nhầm bằng chứng.

<a id="viec-04"></a>

## 04 · Kiểm soát các cách hiểu loại trừ nhau

**D3.** Phân biệt các cách đọc thay thế, nghĩa vụ đồng thời và điều kiện áp dụng khác nhau. Gắn nhóm lựa chọn ở phiếu và kiểm lại khi kích hoạt. Nếu chưa chọn hoặc có hai quyết định trái nhau cùng phạm vi, chỉ giữ mở phần bị ảnh hưởng và hỏi một câu làm rõ. Không âm thầm chọn biến thể có điểm cao nhất. Thử không chọn, chọn một, chọn hai cách loại trừ, hai nghĩa vụ song song, thu hồi và thay đổi nguồn. Đếm nghĩa vụ độc lập, không nhân số việc theo số cách đọc. Không tự suy ra các cách đọc loại trừ chỉ vì cùng một điều luật.

<a id="viec-05"></a>

## 05 · Quyền theo thuộc tính và giải thích

- **PQ1.** Kế thừa quyết định quyền hiện tại. Bổ sung danh sách trường được phép theo vai trò, mục đích, quan hệ với hồ sơ và chính sách được duyệt trong v10. Tách quyền dùng dữ kiện để kiểm, quyền nhận kết luận và quyền xem giá trị gốc. Trường chưa có cấp quyền phải được che. Lập bảng kiểm ít nhất cho CreditScore, OfferedAmount, định danh và thời gian. Hành vi trong log chỉ gợi ý vai trò. Khi không đủ quyền, chỉ chuyển yêu cầu tối thiểu cho đích có thẩm quyền. Không tự nâng quyền.
- **PQ2.** Dùng hai hồ sơ chỉ khác dữ kiện bị che. Nếu người nhận không được phép biết cả kết quả suy ra, so tính tương đương của thông báo, lý do, thứ tự ưu tiên, số lượng, liên kết, tệp xuất, nhật ký họ được đọc và nội dung dành cho mô hình. Loại mã ngẫu nhiên khi đối chiếu. Nếu được xem kết luận, giữ kín giá trị và nguồn bị cấm. Thử đổi vai, mục đích, thu hồi giữa phiên và dùng lại cache. Thêm đối chứng cho người có quyền thấy dữ kiện cần thiết.
- **I2.** Kiểm qua giao diện người duyệt với đúng quyền, thiếu quyền, bị thu hồi và sai mục đích. Thay riêng dữ kiện bị che, so đầu ra mà người đó nhận được. Cần ngăn lộ dữ liệu qua lời giải thích, yêu cầu và chuyển người. Nếu thiếu `policy.json`, dùng chính sách giả lập trong thư mục tạm và nêu giới hạn vận hành. Không ghi phê duyệt giả vào cấu hình thật.

<a id="viec-06"></a>

## 06 · Chọn hành động tiếp theo và kiểm chứng lại

**Câu hỏi nghiên cứu.** Ở cùng quyền, thông tin và ngân sách, cách chọn việc có giúp giải quyết đúng nhiều nghĩa vụ hơn, với ít chi phí và ít kết luận thiếu căn cứ hơn không?

### HD1 · Tạo các hành động hợp lệ

Tận dụng [desk.py](../../../v10/desk.py), [actions.py](../../../v10/actions.py) và [store.py](../../../v10/store.py). Kiểm tra nơi chỉ giữ hành động đầu tiên của từng quy tắc. Để bộ chọn mới so được các phương án hợp lệ trước khi bỏ bớt ứng viên. Giữ được bộ chọn cũ để đối chiếu.

| Hành động | Khi nào được chọn | Điều kiện trước khi dùng kết quả |
|---|---|---|
| Hỏi chính sách | Cách hiểu, phạm vi hoặc ngoại lệ chưa rõ | Người có thẩm quyền xác nhận đúng phiên bản và phạm vi |
| Xin hồ sơ hoặc xác minh bản ghi | Chỉ ra dữ kiện thiếu, sai liên kết hoặc mâu thuẫn cần kiểm | Đúng nguồn, đối tượng, thời gian và nội dung cần chứng minh |
| Chuyển người có quyền | Người hiện tại không được dùng dữ kiện cần thiết | Người nhận có quyền phù hợp, kết quả trả về được phép tiết lộ |

Giữ các bước xác minh thời gian, liên kết và bản ghi hiện có. Các ràng buộc bắt buộc như quyền, điều kiện tiên quyết, hạn xử lý được xét trước khi chấm điểm. Không xếp hạng hành động sai quyền dù lợi ích giả định cao. Không để người dùng suy ra sự tồn tại của dữ liệu bị che.

### HD2 · Xếp hạng bằng lợi ích dự kiến và chi phí

Dùng quy tắc xác định, ghi cấu hình và lý do chọn theo quyền. Đây là cách ưu tiên từng bước, chưa có bằng chứng tối ưu trên toàn bộ chuỗi. Xét trên tập hồ sơ người nhận được phép xử lý. Một đơn vị là một nghĩa vụ đang mở theo hồ sơ, đối tượng và phiên bản áp dụng. Loại trùng trước khi đếm.

```text
lợi ích dự kiến(a) = tổng trên các nghĩa vụ còn mở i của [trọng số(i) × p(i được giải quyết đúng sau a)]
điểm(a) = lợi ích dự kiến(a) / chi phí tăng thêm(a)
```

- Mặc định dùng trọng số bằng nhau. Nếu chưa có ước lượng xác suất đáng tin, dùng số nghĩa vụ có thể khép lại nếu yêu cầu được đáp ứng đầy đủ, chia cho chi phí. Công bố đây là ước lượng theo điều kiện, tách khỏi số thực sự giải quyết. Không tạo xác suất giả. Với nghĩa vụ cần nhiều bước, ghi nhận hành động mở đường qua số điều kiện bắt buộc có thể làm rõ khi chưa có bước nào khép được nghĩa vụ.
- Chi phí dương, cùng đơn vị, tính một lần cho phần dùng chung, gồm công mở, kiểm từng nội dung và chuyển giao nếu có. Dùng kết quả đã duyệt còn hiệu lực trước khi tạo yêu cầu mới. Nếu chưa có chi phí đo được, dùng chi phí đơn vị và phân tích độ nhạy với các cấu hình giả định tách riêng. Không gọi đó là số phút tiết kiệm.
- Phá hòa theo quy tắc ổn định định trước. Không dùng nhãn thật, log sạch đầy đủ, sự kiện bị che, phản hồi tương lai hay đáp án mô phỏng để chọn việc. Lưu đầu vào hợp lệ, hành động đã xét, điểm, lý do chọn và kết quả sau kiểm trong bằng chứng có giới hạn quyền.

### HD3 · Gộp và tái sử dụng đúng phạm vi

Tách mở một chứng từ khỏi xác nhận từng nội dung. Khóa theo nguồn, phiên bản, hồ sơ, đối tượng và nội dung cần chứng minh. Chính sách chỉ dùng chung khi trùng văn bản, phiên bản, cách đọc, câu hỏi và phạm vi đã duyệt. Tận dụng cơ chế hỏi một lần. Khi chưa có trả lời, cho các hồ sơ cùng chờ một yêu cầu. Thu hồi hoặc đổi căn cứ phải vô hiệu hóa đúng kết quả phụ thuộc. Không chia sẻ dữ kiện riêng giữa hồ sơ.

### HD4 · Kiểm chứng lại sau từng phản hồi

Sau khi có câu trả lời, chứng từ hoặc kết quả chuyển giao, kiểm quyền và tính hợp lệ lần nữa, cập nhật bằng chứng, kiểm symbolic lại các nghĩa vụ phụ thuộc rồi tính lại hành động tiếp theo. Một lần mở tài liệu không tự biến thành kết luận đạt. Dừng khi hoàn tất, hết ngân sách, chờ người có quyền, không còn hành động hợp lệ hoặc không có tiến triển. Lưu lý do dừng và phần còn mở. Không hỏi lặp nếu không có thay đổi.

| Ca nghiệm thu bắt buộc | Kết quả cần quan sát |
|---|---|
| Một chứng từ liên quan 5 nghĩa vụ và một chứng từ liên quan 1 nghĩa vụ, cùng chi phí và điều kiện | Ưu tiên chứng từ phục vụ 5 nghĩa vụ. Nếu chỉ chứng minh 3 nội dung, chỉ cập nhật 3 nội dung đó và kiểm lại từng nghĩa vụ. |
| Lợi ích và chi phí giả định lần lượt là 5/10, 3/2 và 100/5 | Nếu cả ba hợp lệ, chọn 100/5. Khi loại phương án đó vì thiếu quyền, chọn 3/2. Đổi chi phí để thứ tự đổi theo, kiểm cả trường hợp hòa. |
| 119 hồ sơ giả lập có cùng một câu hỏi chính sách, đúng cùng phạm vi | Hỏi 1 lần, chỉ dùng sau khi được duyệt, tái kiểm riêng từng hồ sơ. Đổi phiên bản hoặc phạm vi phải tách câu hỏi. Trong đợt dev cũ, 119 hồ sơ gặp tổng cộng 6 câu khác nhau, không gộp cả 6 thành 1. |
| Yêu cầu bị từ chối, tài liệu sai offer, không có phản hồi, đã thu hồi quyền hoặc hết ngân sách | Không kết luận vượt căn cứ, không lặp vô hạn, có lý do chờ hoặc dừng an toàn. |

### HD5 · Đánh giá hiệu quả

Trên cùng hồ sơ, quyền, quy tắc, ngân sách, hạt giống và nguồn phản hồi, so mẫu cố định, bộ chọn hiện tại, ưu tiên nhiều nghĩa vụ nhất và bộ chọn có chi phí. Tách tác dụng của gộp trùng, dùng chung chính sách và xếp hạng bằng cách tắt lần lượt từng thành phần. Chỉ so với phương pháp cần toàn quyền trong điều kiện có cùng quyền hoặc ghi thành mốc riêng. Phân tách bước đầu và cả chuỗi. Giữ tiêu chí N1–N4 cũ cho đúng phép đo cũ.

Đo số nghĩa vụ giải quyết đúng ở cùng ngân sách, chi phí trên mỗi nghĩa vụ giải quyết đúng, số yêu cầu riêng và dùng chung, số lần chuyển, hồ sơ còn mở, kết luận vô căn cứ, báo sai và bỏ sót. Ghi mẫu số, dữ liệu thiếu và trường hợp không có đáp án. Mẫu số bằng 0 thì báo không xác định. Nếu thiếu nhãn cho kết quả đúng, chỉ báo tiến độ kỹ thuật. Tách chi phí giả lập khỏi thời gian người thật.
- **I3.** Đo trên cùng 125 hồ sơ dev nếu đủ đầu vào. Ghi số quy tắc đã duyệt, việc riêng từng hồ sơ, câu chính sách dùng chung, ghi chú và số hồ sơ còn mở. Ghi rõ quyền và giả định. Tách quy tắc thay thế khỏi nghĩa vụ đồng thời. Số 80 và 566 ở lần rà soát trước thuộc hai cấu hình khác nhau. Không dùng chúng làm ngưỡng đạt hoặc quy thành thời gian tiết kiệm.

<a id="viec-07"></a>

## 07 · Tách tác dụng của KG khỏi tác dụng của dữ liệu và thuật toán

- **KG1.** Dùng B5 và [đối chứng hiện có](../../../v10/kg_control.py). So truy xuất văn bản, KG và bảng SQL chứa cùng các quan hệ, có và không mở rộng liên kết. Giữ cùng nội dung, thuật toán xếp hạng và ngân sách. Báo riêng câu không cần tham chiếu, câu cần một hoặc nhiều bước, giới hạn tới điểm và ngoại lệ. Đo đích đúng, bộ căn cứ đầy đủ, chi phí và số câu đổi kết quả.
- **KG2.** Trên hồ sơ, giữ cùng trường, quan hệ, quyền, quy tắc, bộ suy luận và điều kiện lỗi. Đối chiếu đường Event KG thực sự với bảng quan hệ tương đương, kiểm đủ căn cứ và đúng offer, thời gian, bộ nhớ và chi phí lấy bằng chứng. Ghi vết đường gọi cho ít nhất R07 và một ca nhiều offer. Nếu thiếu đường KG thực, dùng bộ chuyển đổi đối chứng trong công cụ nghiên cứu và ghi rõ đó là thí nghiệm riêng. Không gọi hai lần chạy cùng một hàm là hai phương pháp. Nếu bằng nhau, báo bằng nhau.

<a id="viec-08"></a>

## 08 · So sánh với Kiên Quang từ văn bản đến kết luận

**SS1.** Dùng [đối chứng trong repo](../../compare_github/README.md) và [mốc 1310a41](https://github.com/kienquang/neuron_symbolic_MDE/tree/1310a415d62762b0df2e1bc46ebd0692ad97dd23). Ghi đúng phiên bản hai bên. Chuẩn bị bộ chuyển đổi, danh sách ánh xạ nghĩa vụ, quy ước vòng đời R12, quy tắc không tương thích, trường thiếu và lý do loại. Giữ cả phép đo nguyên trạng và căn chỉnh. Dùng cùng hồ sơ, nhãn, quyền, nguồn luật, ngân sách và dữ liệu quan sát được trong từng phép so. Không âm thầm bù trường cho một bên.

**SS2.** Tạo ba chế độ và lệnh tái hiện riêng.

| Chế độ | Đầu vào | Giá trị có thể đánh giá |
|---|---|---|
| Cùng quy tắc được cấp | Quy tắc đã biết và cùng log | Chất lượng bộ kiểm |
| Cùng đoạn luật được cấp | Cùng đoạn, ngữ cảnh và log | Sinh quy tắc, ánh xạ và kết luận |
| Từ văn bản đầy đủ | Cùng văn bản, câu hỏi nghiệp vụ và log, không cấp mã khoản đáp án | Tự truy xuất, kiểm quy tắc, bằng chứng và kết luận đầu cuối |

Nếu repo kia cần đoạn có sẵn, ghi rõ giới hạn của đường gốc. Có thể thử thêm một bộ truy xuất chung gắn cho hai bên và ghi rõ bản tích hợp. Nếu một chế độ không chạy được, để trống số liệu của chế độ đó và nêu lý do. Chạy thử kết nối ngoại tuyến. Tách lần chạy thật cần API hoặc dữ liệu giữ riêng sang phần chủ dự án.

**SS3.** Giữ cùng mẫu số từ đầu đến cuối, kể cả lỗi tìm khoản và từ chối. Ghi lượt kiểm, số hồ sơ, quy tắc, sự kiện, độ phủ, tỷ lệ sai trong kết luận, sai trên mọi lượt, precision/recall/F1 vi phạm, căn cứ đúng kèm kết luận, lượt bỏ ngỏ, thời gian và chi phí. Nêu nguồn nhãn và thiên lệch nếu dùng SQL log sạch. Tách dữ liệu gốc với lỗi cài thêm. Khi ước lượng độ bất định, lấy mẫu theo hồ sơ gốc. So thêm cùng mức sai hoặc cùng độ phủ khi có thể, giữ nguyên điểm vận hành chính. Không dùng số liệu cũ của lõi v9.0 như kết quả v10.2.

<a id="viec-09"></a>

## 09 · Giao diện hồ sơ ngoài dev

**CLI1.** Bổ sung lựa chọn nguồn hồ sơ cho giao diện hiện tại, giữ chế độ dev cũ. Công bố lược đồ, trường bắt buộc, cách ánh xạ, nguồn chính sách, phiên bản mô hình, lệnh nhập, chọn hồ sơ hoặc lô, thư mục đầu ra và thông báo lỗi. Dùng mẫu tổng hợp ngoài dev ở đường dẫn mới. Thử hai bộ dữ liệu trùng mã hồ sơ, tệp thiếu trường, sai schema, chính sách thiếu và mã không tồn tại. Đảm bảo không đọc ngầm `facts.dev().base.clean` làm dữ liệu yêu cầu, không dùng lại cache hoặc phê duyệt sai nguồn, không tự học lại từ tập đánh giá. Thử lại trên thư mục trống. Không mở tập thật dành cho chủ dự án.

<a id="viec-10"></a>

## 10 · Gói thực nghiệm với người duyệt thật

**ND1.** Theo [quy trình đã có](bang-chung/QUY_TRINH_NGUOI_DUYET.md) và [công cụ tạo phiếu](../../../v10/usertest.py), chuẩn bị hai nhóm X/Y, tối thiểu 6 người theo giao thức hiện tại, 12 việc mỗi người. Kiểm điều kiện có và không có gợi ý, phân bổ cân bằng, hướng dẫn, mã ẩn danh, bảng trả lời trống, đáp án riêng và lệnh chấm. Đảm bảo gợi ý đến từ đúng phiên bản bộ chọn v10.2. Diễn tập trong thư mục tạm, thử phiếu thiếu, trùng và sai trường. Ghi rõ bản mô phỏng. Không phát phiếu, không điền thay, không chia sẻ đáp án cho người làm.

**E10H do chủ dự án tổ chức.** Cung cấp hướng dẫn đồng thuận, quyền dừng, thu phiếu, bảo quản dữ liệu và chấm theo giao thức đã chốt. Đo thời gian, yêu cầu thừa, chuyển người, bỏ sót, kết luận vượt căn cứ và số người bỏ dở. Chỉ báo dữ liệu tổng hợp ẩn danh. Chưa có người thật thì chưa được kết luận tiết kiệm thời gian.

## Chạy lại và bàn giao

Các lệnh dưới đây là mốc kiểm ngoại tuyến đã có. Chạy từ gốc repo trong môi trường dự án, ghi riêng mã thoát từng lệnh. Trước khi chạy, kiểm tra phạm vi đầu vào và nơi ghi của phiên bản hiện tại. Không chạy lệnh có thể mở dữ liệu giữ riêng, gọi ra ngoài hoặc ghi vào kết quả cũ. Nếu thiếu PDF trong lịch sử Git, xem tùy chọn `--pdf` của công cụ kiểm.

```powershell
git status -sb
git log -1 --oneline
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONHASHSEED = '0'
$dir = 'research/iciit2027/handoff/bang-chung'
$k = "$dir/kiem_kg_luat"
& $py -B -X utf8 "$k/audit_kg.py"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider "$k/kiem_ban_thu.py"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider "$k/ca_nghiem_thu.py"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider v10/tests/test_references.py lawkg/tests/test_verify.py v10/tests/test_find.py v10/tests/test_study.py
& $py -B -X utf8 -m pytest -q -p no:cacheprovider --tb=short -rs "$dir/kiem_ho_so/phan_vi_du.py"
& $py -B -X utf8 -m pytest -q -p no:cacheprovider --tb=short -rs v90 v10 openlaw "$dir/kiem_doc_lap.py"
& $py -B -X utf8 "$dir/kiem_ho_so/do_dev.py"
git diff --check
```

Tệp `ca_nghiem_thu.py` chủ động kiểm các ca khó từng trượt ở ĐL02. Ghi lại từng ca và tiếp tục xử lý. Bài kiểm thử gốc gắn với mã v10.1. Nếu chuyển sang API mới, tạo thêm bài kiểm qua API mới và nêu rõ đường dẫn thay thế. Không tính ca chưa chạy là đạt.

- **R1 · Hồi quy.** Chạy thêm các ca mới của 10 mục, toàn bộ bộ test ngoại tuyến an toàn theo cấu hình dự án và CLI thật trong thư mục trống. Đối chiếu lệnh cũ với bản trước. Ghi tổng thu thập, đạt, trượt, lỗi thiết lập, bỏ qua và lý do. Dấu mã trước và sau đo phải khớp. Nếu thay đổi trong lúc chạy, kiểm lại phần bị ảnh hưởng.
- **R2 · Bàn giao.** Cập nhật [bảng nghiệm thu](NGHIEM_THU_V102.md). Lưu bằng chứng theo từng lần trong `bang-chung/v102/`, gồm lệnh, cấu hình, mẫu thử được phép chia sẻ, đầu ra, phản ví dụ, sai khác, giới hạn và dấu mã. Dùng lệnh đã chạy thật cho CLI mới, đối chứng và diễn tập. Chuẩn bị riêng hướng dẫn các lượt do chủ dự án chạy, gồm kiểm tra đầu vào, điều kiện phê duyệt, chi phí nếu biết, đầu ra riêng, cách xác nhận thành công và rủi ro chạy lại. Không ghi khóa hoặc dữ liệu cá nhân vào repo. Không dùng `check_v10.py` của bảng cũ làm chứng nhận v10.2.

### Phân định kết quả

Phần kỹ thuật có thể bàn giao độc lập với phép đo thật còn chờ. Ghi riêng E08 cho mô hình thật, E2E cho đối chiếu đầu cuối thật, EBPIC cho tập BPIC chính do chủ dự án chọn và E10H cho người duyệt. Không dùng dữ liệu đã xem làm tập chưa từng thấy. Nêu rõ nếu chỉ đủ điều kiện chạy một phần. Không báo đã chứng minh lợi ích khi mới chạy mô phỏng.
