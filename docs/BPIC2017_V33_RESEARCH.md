# BPIC2017 · Đề xuất nghiên cứu v3.3 sau kiểm thử v3.2

**Quyết định đề xuất** — Giữ nguyên v3.2 để đối chứng. Ưu tiên thống nhất cách chứng minh và chấm câu trả lời trước khi tối ưu thứ tự tra tài liệu. Chưa nên dùng bản hiện tại để kết luận neural tốt hơn quy tắc đơn giản hoặc người duyệt làm việc tốt hơn nhờ hệ thống.

**Câu hỏi nghiên cứu** — Với cùng ngân sách, hệ thống có thể giúp người duyệt xác minh thêm bao nhiêu hồ sơ, phát hiện thêm bao nhiêu mâu thuẫn và tránh bao nhiêu khẳng định thiếu căn cứ khi nguồn dữ liệu không đầy đủ?

Phân tích nối tiếp [21 ca kiểm tra sau khóa](BPIC2017_V32_POSTLOCK_QA.md). 13 tiêu chí chưa đạt gồm cả lỗi triển khai và giới hạn thực nghiệm. [Chương trình kiểm chứng](../qa/probe_loan_v33_research.py) chạy ngoài bản khóa. Các số mới sử dụng mẫu giả lập hoặc 64 truy vấn phát triển. Chưa mở tập dành cho thực nghiệm chính thức, chưa thu phản hồi của người thật. Dấu điểm tín dụng và quan hệ giữa các sự kiện chỉ mô tả bằng chứng nghiệp vụ quan sát được. Chúng không xác định một tổ chức đã tuân thủ hay vi phạm toàn bộ nghĩa vụ pháp lý.

## 1. Phương án xử lý đủ 13 tiêu chí

Các số bên dưới dùng để theo dõi việc sửa. Cột cuối là tiêu chí nghiệm thu cho bản tiếp theo, kể cả khi nguyên mẫu đã cho kết quả thuận lợi.

| Số | Phát hiện | Việc cần làm và điều kiện nghiệm thu |
|---|---|---|
| 1 | Bản sao khuyết OfferID làm gold từ chối câu trả lời có căn cứ | Chỉ nối bản sao theo khóa nguồn đã xác minh và chủ duy nhất. Thêm bản sao tương thích phải giữ nguyên kết quả chấm cho trích dẫn đầy đủ ban đầu. |
| 2 | Hai EventID cùng offer, hai điểm khác nhau, gold cho phép trích một phía | Khóa định nghĩa lần đánh giá có hiệu lực. Bắt buộc dẫn cả hai bản ghi và mốc khi báo xung đột hoặc mơ hồ do cặp này. Bác bài chỉ dẫn một phía. |
| 3 | Mất nguồn và phiên bản qua Parquet | Bảo toàn trường nguồn đến hàng đợi, kiểm tra kiểu, giá trị rỗng và số dòng. Nếu không hỗ trợ nhiều nguồn thì dừng nhập rõ lý do. |
| 4 | Bộ kiểm phiếu nối theo EventID trần | Cả hai bộ kiểm dùng chung đặc tả khóa. Kiểm thử thay riêng nguồn và phiên bản, hai bản ghi khác phạm vi không được tự nhập làm một. |
| 5 | Phiếu theo mốc che dòng thiếu giờ có thể đảo kết luận | Giữ hai phạm vi tách biệt. Điều phối viên nhận cờ riêng khi kết luận nhạy với thời gian. Phiếu mù không lộ cờ, số dòng ẩn hay thông tin tương lai. |
| 6 | KG và SQL dẫn khác tập dòng | Chấm kết luận, căn cứ đủ, độ tối giản và danh sách vấn đề phụ riêng. Kiểm tra xóa dòng thiết yếu và thêm phản chứng. |
| 7 | Dừng khi chưa tra hết nhánh có thể chứng minh xung đột | Nếu bắt buộc kiểm tra chéo, dành lượt cho cả hai đường liên kết. Đảo bên nào chỉ x hoặc y vẫn phải phát hiện mâu thuẫn trong 3 lượt. |
| 8 | Ước lượng thừa chi phí khi mốc chưa rõ | Tách bước xác lập mốc. Tính lại tập dòng sau mỗi lần mở. Ca có dòng sau mốc giải được trong 1 lượt, ca còn thiếu điểm trước mốc phải treo. |
| 9 | Đổi tên làm đổi kết quả khử trùng | So đồ thị quan sát đã che. Hoán vị dòng đồng thời và đổi tên nhất quán giữ nguyên nhóm, đổi quan hệ thực phải tách nhóm. |
| 10 | Đối chứng biết loại nguồn bị nhầm với mặc định | Báo riêng v3.2, checklist và điều kiện biết loại nguồn. Các phương pháp so trực tiếp phải có cùng thông tin. |
| 11 | Thứ tự tra nhạy với phân bố tài liệu | Khóa mục tiêu, nguồn và chi phí trước khi chạy. So với chính sách khả thi tốt nhất trong từng mô hình và thử cả trường hợp các nguồn phụ thuộc nhau. |
| 12 | API chấm khi thiếu bảng xếp hạng | Tách xem nhanh khỏi xuất điểm. Thiếu bảng, sai phiên bản hoặc sửa dự đoán phải chặn xuất kết quả chính thức. CLI v3.2 đã có kiểm tra chặt hơn API gọi trực tiếp. |
| 13 | Năm đối chứng không trả ứng viên | Báo độ phủ, tỷ lệ thành công trên toàn bộ và độ chính xác có điều kiện. Đối chứng chính phải thực sự hoạt động khi che thông tin. |

## 2. Chứng minh trên KG và chấm gold độc lập

### Phân biệt bản ghi, lần đánh giá và bản sửa

Ở [bộ kiểm đồ thị](../src/loan_v32/evidence.py), [SQL](../src/loan_v32/sql.py), [hàng đợi](../src/loan_v3/queue.py) và [phiếu tham chiếu](../src/loan_v32/study.py), dùng cùng quy ước sau.

- Mỗi dòng có ID nguồn bất biến. Khóa bản ghi gồm hồ sơ, không gian định danh nguồn, phiên bản bản ghi và EventID. Nếu thiếu khóa cần thiết, giữ riêng các dòng chưa xác định. OfferID có quy ước phạm vi riêng. Chỉ liên kết liên nguồn khi có bảng ánh xạ được duyệt.
- Cùng khóa chỉ là điều kiện để xét bản sao. Cần kiểm tra hoạt động, vòng đời, thời gian và các trường cùng có giá trị. Giữ bằng chứng ban đầu và ghi rõ cạnh suy ra khi bổ sung trường bị thiếu. Cấm dùng giá trị điền để tự chứng minh chính nó.
- Phiên bản dữ liệu và lần đánh giá nghiệp vụ là hai khái niệm khác nhau. Dùng quan hệ sửa đổi và thời hiệu có nguồn gốc để xác định bản thay thế. Nếu 700 và 0 mô tả cùng một thuộc tính đơn trị đang có hiệu lực, kết quả là `CONFLICT`. Nếu chúng có thể là hai lần đánh giá hợp lệ và chưa biết chọn lần nào, chuyển duyệt vì chưa xác định được lần áp dụng. Không lấy dòng cuối chỉ dựa trên thứ tự lưu.

[W3C PROV-DM](https://www.w3.org/TR/prov-dm/) cung cấp cách biểu diễn nguồn và quan hệ sửa đổi. [SHACL](https://www.w3.org/TR/shacl/) gợi ý cách lưu đối tượng, ràng buộc và đường dẫn gây lỗi cho mỗi kết quả kiểm tra. Có thể áp dụng ý tưởng này trực tiếp vào kiểu dữ liệu Python hiện tại. Quy ước nhận diện nghiệp vụ vẫn phải do nghiên cứu định nghĩa và kiểm chứng.

**Đối chứng đã chạy.** Trong 5 ca qua Parquet trong bộ nhớ, sau chuẩn hóa giá trị thiếu, cả hai bộ kiểm giữ kết quả dự kiến khi bảo toàn nguồn và phiên bản. Hai ca tái sử dụng ID ở nguồn hoặc phiên bản khác cho `POSITIVE`. Bỏ hai trường khiến KG đổi sang `CONFLICT`. Đây là thử nghiệm đường truyền độc lập. Cần kiểm tra lại xuyên suốt hàng đợi, phiếu, phân xử và khóa gold sau khi sửa mã chính.

### Tách đủ căn cứ khỏi tối giản

Một câu trả lời cần đúng trạng thái, đúng đối tượng, đúng phạm vi và chứa **ít nhất một nhóm căn cứ đầy đủ** đã được thẩm định. Có thể có nhiều nhóm hợp lệ. Kiểm tra mọi dòng trích thêm có thuộc phạm vi, liên quan và phù hợp không. Luôn quét toàn bộ phần dữ liệu được phép thấy để phát hiện phản chứng, kể cả khi người trả lời bỏ qua. Việc trích dư dòng liên quan được tính riêng về độ ngắn gọn. Một nhóm tối giản theo quan hệ bao hàm có thể dài hơn nhóm khác.

Cách làm dựa trên [minimal witness của Buneman và cộng sự](https://www.pure.ed.ac.uk/ws/files/16509989/Why_and_Where_A_Characterization_of_Data_Provenance.pdf), [FEVER](https://aclanthology.org/N18-1074/) và [hàm chấm công khai của FEVER](https://github.com/sheffieldnlp/fever-scorer/blob/master/src/fever/scorer.py). FEVER cho phép khớp trọn một nhóm và miễn kiểm căn cứ cho lớp thiếu thông tin. Ở đây cần bổ sung lý do treo, trường còn thiếu hoặc cặp phản chứng. Thiếu tài liệu cũng có thể được chứng minh bằng biên bản yêu cầu và kết quả tra. Người gán nhãn và người phân xử không xem dự đoán KG. Hai bộ kiểm độc lập thực hiện cùng đặc tả, không dùng đầu ra bên này làm nhãn phía kia.

**Phát hiện mới trong 3.330 cấu hình một nguồn.** KG và SQL khớp toàn bộ trạng thái. Có 269 ca khác tập lý do, đều là `CONFLICT` và đều có lý do xung đột chung. SQL liệt kê thêm 123 lần thiếu định danh, 168 lần thiếu điểm, 45 lần điểm mâu thuẫn và 27 lần thiếu căn cứ tạo offer. Một ca có thể đóng góp nhiều lần. Cần phân biệt lỗi chặn kết luận với cảnh báo phụ, đặc biệt khi điểm chưa gắn chắc với đúng chủ. Không tự động cộng gộp mọi lý do thành kết luận về một người.

Trong 27 ca khác tập dòng, 23 ca cũng khác lý do. Cả 27 cùng có mốc nhận x và dòng tạo mang mã x nhưng chỉ chủ y. Với quy ước định danh của mẫu này, hai dòng đó đủ chứng minh va chạm. Loại dòng bản sao khuyết chủ vẫn giữ xung đột trên cả hai bộ kiểm. Loại dòng chỉ y thì cả hai hết xung đột. KG trích đúng hai dòng, SQL kèm thêm một dòng. Kết quả này chỉ xác nhận căn cứ cho **xung đột định danh** ở nhóm đã xét. Nó chưa thẩm định mọi lý do phụ.

### Khi thiếu giờ hoặc thiếu cả nguồn

Tạo phiếu mù theo đúng mốc đã khóa. Điều phối viên xét riêng các vị trí còn khả thi của dòng thiếu giờ, gồm trước, cùng và sau mốc. Nếu kết luận đổi theo vị trí, yêu cầu dữ liệu thời gian hoặc chuyển duyệt. Nguyên mẫu cho tập kết quả `{POSITIVE, CONFLICT}` ở ví dụ có bản sao điểm 0. Nếu bản ghi cùng khóa bắt buộc cùng giờ theo quy ước nguồn, phải loại các vị trí không thể xảy ra trước khi tính tập kết quả.

Cách phân tích này vận dụng ý tưởng từ [Basin và cộng sự về dòng sự kiện đến sai thứ tự](https://arxiv.org/abs/1909.11593) và [Pegoraro và cộng sự về log bất định](https://arxiv.org/abs/2009.14452). Các bài này không chứng minh quy tắc nghiệp vụ của dự án. Với thông tin nằm ngoài giai đoạn thu thập, ví dụ sự kiện sau khi log đã kết thúc, chỉ ghi yêu cầu nguồn bổ sung. Báo số ca ngoài phạm vi trên tổng số và độ chính xác trên phần có thể kiểm, tránh làm đẹp số liệu bằng cách loại im lặng.

## 3. Chọn chứng từ tiếp theo dưới giới hạn chi phí

[Tổng quan IJCAI 2026](https://ijcai.org/proceedings/2026/860) hệ thống hóa cách chọn thông tin theo từng bước với chi phí thu thập. [Javdani và cộng sự](https://proceedings.mlr.press/v33/javdani14.html) hướng việc chọn phép thử đến quyết định khả thi. [Golovin và cộng sự](https://arxiv.org/abs/1010.3091) nghiên cứu chọn phép thử phân tách các lớp giả thuyết. Với dự án này, phải có chứng từ quan sát được trước khi xác nhận. Xác suất chỉ giúp chọn lượt tra.

### Quy tắc dừng nên sửa trước

Trong [bộ điều phối](../src/loan_v32/acquisition.py), biểu diễn riêng các đường đủ để xác nhận chủ và điểm, các đường đủ để chứng minh mâu thuẫn và yêu cầu kiểm tra chéo bắt buộc. Khi chưa chắc mốc, chỉ dùng phần chi phí chắc chắn phải trả trong mọi cách hoàn tất hợp lệ làm cận dưới. Có thể dùng 0 nếu chưa chứng minh được cận chặt hơn. Sau mỗi phản hồi, tính lại phần dữ liệu được phép dùng và những đường còn khả thi. Không lộ tài liệu chỉ xuất hiện trong tương lai qua danh sách đề xuất.

| Ca giả lập | Mặc định v3.2 | Phát lại chuỗi tra đề xuất bằng bộ kiểm hiện có |
|---|---|---|
| Chưa rõ mốc, bản thiếu điểm thực tế sau mốc | Dừng, 0 lượt | Tra biên nhận, giải được trong 1 lượt |
| Chưa rõ mốc, bản thiếu điểm trước mốc | Dừng, 0 lượt | Vẫn chưa đủ sau 1 lượt |
| Biên nhận chỉ y, bản ký chỉ x, yêu cầu kiểm tra chéo | Chuyển duyệt sau 1 lượt | Phát hiện mâu thuẫn sau 3 lượt |
| Đảo x và y | Mâu thuẫn sau 3 lượt | Mâu thuẫn sau 3 lượt |
| Cả hai chỉ y, thiếu dòng tạo y | Chuyển duyệt sau 1 lượt | Chuyển duyệt sau 3 lượt |

Cần tính chi phí của cả ca không thành công. Hai chuỗi tra đầu tiên có ích trong một số hoàn cảnh. Các đối chứng cho thấy chúng cũng có thể tốn thêm lượt. Đây là phát lại có kiểm soát, chưa phải bộ lập kế hoạch tự động mới.

### Thử nghiệm định lượng và điều kiện chọn chính sách

Quy ước R là biên nhận, B là bản nối giao dịch, S là tài liệu ký, C là bản ghi tạo của đúng offer. Mỗi lượt kể cả tra hụt tốn 1, tối đa 3. Có 2 chủ khả dĩ và 8 tổ hợp có hoặc thiếu R, B, S. Hai bản C luôn sẵn, các nguồn nhất quán, không bắt buộc xác minh chéo. Cần R hoặc cặp B và S để chứng minh chủ, rồi C để xác minh điểm. Mọi chính sách chỉ biết kết quả đã mở. Chương trình phát lại các lượt bằng v3.2 và kiểm tra đúng chủ, dấu điểm, chi phí.

- Đi R trước thì nếu có R, mở C đúng chủ. Nếu thiếu R, hai lượt còn lại không đủ cho B, S và C.
- Đi B trước thì nếu thiếu B, hỏi R. Nếu có B, hỏi S. Chỉ mở C khi đã chứng minh chủ. Đổi vai B và S cho chính sách thứ ba.
- Với bất kỳ phân bố đồng thời nào trên 16 cấu hình, tỷ lệ giải của ba cách lần lượt là `qR = P(R)`, `qB = P(thiếu B và có R) + P(B và S)`, `qS = P(thiếu S và có R) + P(B và S)`. Chi phí trung bình tương ứng là `1 + qR`, `2 + qB`, `2 + qS`. Chọn B thay R theo số ca giải được khi `P(B và S) > P(B và R)`. Nếu có chi phí khác nhau, cần tính lại theo từng lượt.

**Ảnh hưởng của phân bố.** Với xác suất có mỗi tài liệu độc lập lấy một trong 25%, 50%, 75%, có 27 kịch bản. Trong từng kịch bản, nhân trọng số 16 cấu hình thành tổng 128 để tính chính xác. Đây không phải 128 hồ sơ độc lập. Mỗi ô dưới ghi số ca giải được / lượt tra theo trọng số.

| Xác suất R, B, S | v3.2 và R trước | B trước | S trước | Tối ưu khi biết phân bố |
|---|---:|---:|---:|---:|
| 25%, 75%, 75% | 32 / 160 | 80 / 336 | 80 / 336 | 80 / 336 |
| 50%, 50%, 50% | 64 / 192 | 64 / 320 | 64 / 320 | 64 / 192 |
| 75%, 25%, 25% | 96 / 224 | 80 / 336 | 80 / 336 | 96 / 224 |
| 75%, 75%, 25% | 96 / 224 | 48 / 304 | 96 / 352 | 96 / 224 |
| 75%, 25%, 75% | 96 / 224 | 96 / 352 | 48 / 304 | 96 / 224 |

V3.2 giải ít hơn mức tối ưu ở 13/27 kịch bản. Ở hàng đầu, chọn B mua thêm 48 kết quả với 176 lượt, khoảng **3,67 lượt tăng thêm cho mỗi ca giải thêm**. Nếu một lần chuyển duyệt tốn ít hơn mức đó theo cùng đơn vị và chỉ quan tâm hai chi phí này, R vẫn kinh tế hơn. Ở hàng thứ hai, R tiết kiệm 128 lượt mà vẫn giải cùng số ca.

**Hai nguồn cùng xuất hiện quan trọng đến đâu?** Cho mỗi tài liệu có xác suất 50%. Nếu hồ sơ hoặc có B và S, hoặc chỉ có R, chọn B giải 4/4 cấu hình cân bằng. Nếu hồ sơ hoặc có R và B, hoặc chỉ có S, chọn B giải 0/4. R giải 2/4 trong cả hai. Do đó cần thu các tổ hợp sẵn có. Không ước lượng hiệu quả của B từ nhật ký chỉ hỏi R.

### Khi chưa biết phân bố

Lấy tỷ lệ giải của cây quyết định tốt nhất biết phân bố trừ tỷ lệ của chính sách đang xét. Cả hai cùng bị giới hạn 3 lượt và không biết trước câu trả lời. Chọn chính sách sao cho chênh lệch kỳ vọng lớn nhất qua các kịch bản nhỏ nhất. Đây là ứng dụng của [minimax regret](https://arxiv.org/abs/2012.04626) và [chiến lược hỗn hợp](https://arxiv.org/abs/1401.7043). Các con số và chứng minh dưới đây là phép tính riêng cho mô hình hữu hạn của dự án.

| Phạm vi phân bố | Hụt tối đa của R | Tỷ trọng thử R, B, S | Hụt kỳ vọng tối đa của phương án phối hợp |
|---|---:|---:|---:|
| 9 kịch bản, xác suất B và S bằng nhau, các nguồn độc lập | 48/128 | 1, 3, 0 | 12/128 |
| 27 kịch bản độc lập | 48/128 | 1, 1, 1 | 16/128 |
| Bất kỳ phân bố nào trên đúng 16 cấu hình | 1 | 1, 1, 1 | 1/3 |

**Cách kiểm tra tính tối ưu.** [HiGHS qua SciPy](https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs.html) tìm tỷ trọng trong ba cách. Nguyên mẫu kiểm tra lại nghiệm bằng số nguyên và dùng [quy hoạch động hiện có](../src/loan_v32/limits.py) để chặn mọi cây quyết định chỉ dựa trên thông tin đã mở.

1. Trộn đều ba kịch bản có bộ xác suất tính theo phần tư là (1,3,3), (3,3,1), (3,1,3). Biết tên kịch bản cho tổng tối ưu 272/384. Khi ẩn tên, cây tối ưu trên tập gộp đạt 224/384. Chênh lệch trung bình 48/384 là cận dưới của chênh lệch lớn nhất cho mọi chính sách, kể cả ngẫu nhiên. Phối hợp đều đạt đúng cận 16/128 trên cả lưới. Với lưới đối xứng, trộn (1,3,3) và (3,1,1) theo tỷ lệ 1 và 3 cho cận (368−320)/512.
2. Khi bỏ điều kiện độc lập, mỗi cấu hình có thể chứng minh đều được ít nhất hai trong ba cách giải. Chọn đều hụt nhiều nhất 1/3. Với ba nhóm mỗi nhóm thiếu đúng một trong R, B, S và hai chủ cân bằng, biết nhóm giải được 6/6, ẩn nhóm chỉ đạt 4/6 bằng quy hoạch động. Cận dưới cũng là 1/3. R riêng lẻ có thể hụt toàn bộ khi chỉ có B và S cùng hai bản C.

Đây là kết quả cho **một quyết định trên một hồ sơ, mục tiêu tối đa hóa xác suất giải dưới trần 3 lượt**. Không áp dụng trực tiếp khi C có thể mất, chứng từ mâu thuẫn, có chi phí khác nhau, học qua nhiều hồ sơ hoặc có thuộc tính nguồn công khai. Việc phối hợp chỉ chọn thứ tự tra, kết luận vẫn phải qua bộ kiểm symbolic. Không triển khai ngẫu nhiên trên hồ sơ thật dựa vào kết quả này.

**Khuyến nghị vận hành.** Trên 8 ca có thông tin loại nguồn, checklist biết loại nguồn đạt 8/8 với 24 lượt, v3.2 đạt 4/8 với 12 lượt. Cần lưu riêng kết quả và chi phí của từng phương pháp. Thu dữ liệu thí điểm độc lập về các tổ hợp nguồn, lượt thất bại, thời gian và xác suất chọn từng hành động ở mỗi bước. Nếu chính sách cũ chưa từng thử một nhánh thì cần đo trực tiếp trên mẫu được phép. [Nghiên cứu về đánh giá từ nhật ký lựa chọn](https://proceedings.mlr.press/v37/swaminathan15.html) giải thích vai trò của xác suất chọn và phương sai. Việc áp dụng cho nhiều bước cần kiểm tra độ phủ từng lịch sử. Chỉ chuyển sang chính sách mới khi có lợi ở mức chi phí và mức an toàn đã khóa trước.

## 4. Xếp hạng, chống rò nhãn và thử nghiệm với người duyệt

Dùng [kiểm tra đẳng cấu theo thuộc tính bằng VF2 của NetworkX](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.isomorphism.is_isomorphic.html) để so hai đồ thị quan sát. Tạo một nút mỗi lần xuất hiện sự kiện, giữ hoạt động, giờ, vòng đời. ID chỉ biểu diễn quan hệ bằng nhau, có nút trung gian phân biệt vai trò EventID và OfferID. Che điểm và chủ ở mốc trước khi so. Sàng lọc bằng thống kê thuộc tính rồi kiểm đẳng cấu chính xác. Mẫu một nguồn đã vượt qua đổi tên kèm đảo dòng cùng giờ, đổi điểm ẩn, thay đổi liên kết và thêm dòng. Trong 64 truy vấn dev đã chọn không thấy cặp đẳng cấu. Cần áp dụng trên toàn bộ phần được phép trước lấy mẫu và giữa các tập, kể cả khi tạo biến thể. Mẫu quy trình tương tự nhưng khác giờ cần đánh giá riêng, chưa được loại bằng phép kiểm này.

**Tái lập dev với bảng xếp hạng đã lưu** bằng [bộ chấm](../src/loan_v32/benchmark.py). Lớp bao thử nghiệm chặn cả khi thiếu bảng và khi sửa B2 với bảng gốc. Chưa tái tạo trọng số encoder trong lần chạy này. Khi xuất kết quả chính thức phải xác nhận cả nguồn sinh bảng và phiên bản, không chỉ so hai tệp do cùng một bên cung cấp.

| Cách xếp hạng | Đề xuất / 64 | Đúng trên tất cả | Đúng khi có đề xuất |
|---|---:|---:|---:|
| B1, latest | 64 | 60/64 | 60/64 |
| B5, B6, last_return | 64 | 64/64 | 64/64 |
| one_returned | 59 | 59/64 | 59/59 |
| B2, B3, B4, exact_name, sql_guard | 0 | 0/64 | Không xác định |

Mỗi phương pháp trong một dòng có cùng số liệu. Giữ quy tắc không tính hòa đầu bảng là đúng. Tư duy tách độ phủ và sai số có điều kiện tham khảo [SelectiveNet](https://proceedings.mlr.press/v97/geifman19a.html). Không có bằng chứng B6 cải thiện top-1 so với B5 hoặc lần trả cuối. Để kiểm tra giá trị neural, so cùng dữ liệu đã che, cùng bộ kiểm symbolic và cùng ngân sách. Khóa trước đối chứng đơn giản mạnh nhất, báo cặp thắng/thua theo hồ sơ. Tách mẫu tự nhiên khỏi mẫu thử thách có nhiều offer, thứ tự xen kẽ, thời gian trùng và lần trả cuối gây nhầm. Không chọn mẫu chính dựa trên phương pháp nào từng thắng.

### Đo tác dụng hỗ trợ con người

1. Hai người gán nhãn riêng và phân xử độc lập, khóa căn cứ trước khi phân nhóm. Tách đúng về nghiệp vụ, chuyển duyệt đúng và khẳng định thiếu căn cứ. Xác nhận bất đồng do dữ liệu khác phạm vi trước khi quy lỗi người đọc.
2. Phân ngẫu nhiên có cân bằng theo độ khó và người đọc. Mỗi người chỉ xem một phiên bản của mỗi hồ sơ. Ghi quyết định ban đầu trước khi hiện gợi ý. Nhóm đối chứng có lượt xem lại với cùng tổng thời gian. [Buçinca và cộng sự](https://arxiv.org/pdf/2102.09692) đã thử cơ chế quyết định trước rồi cập nhật. Cần đo cả thời gian và gánh nặng thao tác.
3. Trên mẫu tự nhiên đo **số hồ sơ đúng và đủ căn cứ trên mỗi giờ người duyệt**, kèm tỷ lệ khẳng định thiếu căn cứ trên toàn bộ phiếu được giao, tỷ lệ chuyển duyệt đúng và số phiếu chưa xong. Khóa trước ngưỡng an toàn và phương pháp ước lượng bất định theo cả người đọc và hồ sơ. Chọn cỡ mẫu từ thí điểm độc lập.
4. Trên mẫu thử thách có gợi ý sai được xác định trước, đo tỷ lệ giữ quyết định đúng ban đầu trước lời khuyên sai và tỷ lệ sửa câu trả lời sai khi được gợi ý đúng. Theo [Schemmer và cộng sự](https://arxiv.org/abs/2302.02187), hai chiều này có ý nghĩa khác nhau. Nếu không có cơ hội quan sát hành vi thì báo mẫu số 0 và giá trị chưa xác định. Không trộn tỷ lệ gợi ý sai nhân tạo với tần suất tự nhiên.

## 5. Điều kiện để chuyển sang thực nghiệm chính thức

- **P0** — Chốt và kiểm thử các mục 1–8 cùng 12 trên bản mới. Cập nhật kiểm thử cũ đang đòi hai tập dòng giống hệt thành kiểm thử đầy đủ căn cứ, kiểm cả trường hợp loại sai. Không hạ tiêu chí an toàn để đạt màu xanh.
- **P1** — Hoàn tất 9–11 và 13 trước lấy mẫu. Khóa các nhóm chống rò nhãn, phạm vi thông tin từng đối chứng, chi phí, dữ liệu thí điểm và thước đo chính. Đánh giá riêng khả năng chứng minh, phát hiện mâu thuẫn và chi phí. Để neural chỉ đề xuất thứ tự, giữ nguyên kết luận khi thay bảng xếp hạng mà bằng chứng quan sát như nhau.
- **Trước phát hành** — Tái chạy toàn bộ kiểm thử cũ và chẩn đoán mới, thẩm định độc lập các bất đồng, kiểm bản tái lập từ gói sạch và khóa mã, dữ liệu, cấu hình. Người nghiên cứu tự chạy thực nghiệm chính thức theo kế hoạch.

**Mức tin cậy cao** đối với phản ví dụ và phép tính hữu hạn đã tái lập. **Chưa xác định** đối với hiệu quả ngoài các cấu hình này, lợi ích của neural và ảnh hưởng lên người duyệt. Hướng có thể đóng góp cho nghiên cứu là kết hợp chứng cứ tối thiểu có phản chứng với lựa chọn chứng từ chịu được sai lệch phân bố. Cần kiểm tra thêm tính mới và khả năng khái quát trước khi tuyên bố đóng góp độc lập.

### Tái hiện nguyên mẫu

Dùng môi trường hiện có với NumPy, SciPy, pandas, PyArrow và NetworkX. Lệnh đầu chỉ chạy phần giả lập và kiểm khóa. Lệnh sau chạy thêm phần dev. Chương trình in JSON, không ghi đè kết quả.

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -m qa.probe_loan_v33_research
& $py -X utf8 -m qa.probe_loan_v33_research --dev
```

Mã khóa v3.2 được kiểm tra ngoài chương trình phát hành là `7cca07ed47650a9d856dfac0b0c23d57fe92a011b5ac6df2ea18271234faf612`. Tài liệu và mã thử nghiệm này nằm ngoài gói đã khóa.
