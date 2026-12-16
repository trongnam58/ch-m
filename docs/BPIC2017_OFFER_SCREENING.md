# BPIC2017 · Rà bằng chứng điểm tín dụng theo từng offer

Khi chạy `check` cho Điều 8(1), trường `credit_screening` lưu sự kiện tạo offer, điểm xuất hiện trên dòng gốc, căn cứ ghép và mốc so sánh. Khi cần rà soát, tệp `review.csv` có thêm câu hỏi gắn với sự kiện chấp nhận. Kết luận thứ tự theo Điều 8(1) vẫn đi qua bộ kiểm ngữ nghĩa, phạm vi và độ phủ bằng chứng. Nếu đọc KG xuất từ bản cũ, `available=false` cho biết cần dựng lại KG bằng `context` để truy xuất điểm.

| Phép rà soát | Đơn vị và ý nghĩa |
|---|---|
| Theo ý tưởng R17 | Tại mỗi `A_Pending/complete`, tìm các dòng `O_Create Offer/complete` trước đó trong application và đọc điểm trên chính dòng tạo. |
| So sánh ở cùng mốc | Tại mỗi `O_Accepted/complete` có mã offer gốc, thực hiện hai truy vấn. Một truy vấn lấy các dòng tạo trong application, truy vấn còn lại yêu cầu đúng offer. Cặp kết quả này cho phép đo riêng tác dụng của điều kiện ghép. |
| Nối định danh | Dùng `OfferID` gốc hoặc, khi trường đó trống trên dòng tạo, nối `EventID` với một `OfferID` đã quan sát trong cùng application. Hai định danh chỉ tới hai offer khác nhau khiến dòng tạo được giữ ở cấp application. Cả hai phép rà đều dùng dấu thời gian sớm hơn nghiêm ngặt. |
| Mô tả bằng chứng | Phân biệt có điểm dương, chỉ thấy điểm 0, thiếu dòng tạo trước mốc, giá trị khác/chưa xác định và thứ tự chưa xác định. Mỗi kết quả lưu các dòng chứng minh, kể cả những dòng có thời điểm bằng mốc hoặc chưa rõ. Một điểm dương trên dòng tạo cần chứng từ riêng để xác lập thời điểm đánh giá tín dụng. |

Cách đếm theo hồ sơ kế thừa ý tưởng R17. Cách ghép theo offer và câu hỏi rà soát được xây dựng cho KG hiện tại. Các ca phản thực tế đổi điểm giữa hai offer, đổi thứ tự, thêm mốc trùng nhau, điểm thiếu, hai mã xung đột hoặc hai lần chấp nhận. Chương trình replay đối chiếu các sự kiện được trích dẫn với bản ghi trong gói nguyên liệu và tính lại mẫu điểm độc lập với truy vấn KG. Danh mục pháp lý và cấu hình xét duyệt có căn cứ riêng với danh mục tín hiệu quan sát. [Quy tắc của repo tham khảo](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/data/processed/benchmark_rules_30.json) · [Ca phản thực tế của repo](https://github.com/kienquang/neuron_symbolic_MDE/blob/1310a415d62762b0df2e1bc46ebd0692ad97dd23/src/symbolic/counterfactual_prober.py)

## Kết quả kiểm tra kỹ thuật trên pilot

Trong 30 application có 42 offer. Có 13 offer gắn với một lần chấp nhận, gồm 9 offer thuộc hồ sơ một offer và 4 thuộc hồ sơ nhiều offer. Cả 13 nối được với bản ghi tạo đúng offer có timestamp trước đó. Trong mỗi phép rà tại mốc chấp nhận, 12 offer có điểm dương, 1 chỉ có điểm 0. Với cả 13 sự kiện, hai cách ghép cho cùng kết quả về sự xuất hiện của điểm dương. Tại mốc `A_Pending`, 12/13 hồ sơ có dòng tạo ghi điểm dương trước đó.

Bộ kiểm chính trả `REVIEW` cho 42/42 offer. Trong đó 13 có sự kiện kích hoạt ứng viên đã gắn offer và 29 chưa quan sát thấy mốc này. Manifest của `check` đếm riêng số đơn vị có và thiếu mốc cho từng quy tắc thứ tự. Replay kiểm 13 lần chấp nhận và 49 lượt tham chiếu dòng tạo từ ba phép rà. Một dòng có thể được trích ở nhiều phép rà. Pilot chưa có đánh giá độc lập về cảnh báo nhầm hoặc thời gian duyệt.

## Thực hiện nghiên cứu người duyệt

Phát [hướng dẫn riêng cho người duyệt](BPIC2017_SCORE_REVIEWER.md) cùng phiếu được phân công và gói sự kiện nguồn. Tài liệu thiết kế có số liệu pilot dành cho người quản lý nghiên cứu.

**Câu hỏi giao cho người duyệt** là “trước lần chấp nhận này, bản ghi tạo của chính offer đang xét có điểm tín dụng dương cần đối chiếu hay cần gắn cờ rà soát?”. Dùng `positive` khi có dòng trước mốc, ghép đúng offer và điểm dương. Dùng `flag` khi xác nhận các dòng tạo trước mốc của đúng offer chỉ ghi 0. Dùng `uncertain` khi thiếu mốc, liên kết, số điểm, hoặc chứng cứ mâu thuẫn khiến chưa đủ căn cứ cho hai đáp án trên. Ghi mã dòng và căn cứ. Bài tập này đo khả năng đọc tín hiệu nghiệp vụ. Việc gán nhãn pháp lý sử dụng phiếu và tiêu chí riêng.

Mỗi người nhận riêng phiếu `reviewer_1.csv` hoặc `reviewer_2.csv`, cùng quyền đọc cùng gói bằng chứng nguồn. Hai người quyết định độc lập, dùng cùng hướng dẫn và cùng cách tra cứu. Bắt đầu bấm giờ khi mở dòng được giao, dừng khi đã ghi quyết định và căn cứ, nhập thời gian theo giây. Mỗi người chỉ thấy một cách trình bày cho mỗi application. Cách trình bày đổi giữa các application trong từng nhóm một/nhiều offer. Người quản lý giữ bảng phân công. Một người thẩm định độc lập điền `reference.csv` từ hồ sơ gốc, được cung cấp ba cột định danh và hướng dẫn, trước khi xem câu trả lời hay bảng so sánh. Không dùng phiếu nghiên cứu giao diện để tạo nhãn Điều 8(1).

`summarize` yêu cầu đủ hai câu trả lời, thời gian dương và căn cứ tham chiếu. Báo cáo nêu ma trận số đếm, cờ rà nhầm (`positive → flag`), bỏ sót cờ (`flag → positive`), số tham chiếu chưa rõ và trung vị chênh lệch thời gian ghép theo cùng sự kiện. Báo riêng toàn bộ và nhóm nhiều offer. Nếu một lớp hiếm hoặc không có sự khác biệt giữa hai cách ghép, ghi rõ giới hạn. Khi diễn giải thời gian cần xét cả khác biệt tốc độ giữa người duyệt.

```powershell
$pilot = 'results/loan/art8_pilot_v1'
python scripts/audit_loan_art8_pilot.py --packet "$pilot/packet" --out "$pilot/credit_audit"
python scripts/verify_loan_credit_audit.py --packet "$pilot/packet" --audit "$pilot/credit_audit"
python scripts/study_loan_offer_review.py prepare --audit "$pilot/credit_audit" --out "$pilot/reviewer_study"
python scripts/study_loan_offer_review.py summarize --study "$pilot/reviewer_study"
```

Các bước tạo audit và phiếu dùng thư mục đích mới. Để kiểm tra lại pilot đã tạo, chạy trực tiếp lệnh `verify_loan_credit_audit.py`. Chỉ chạy `summarize` sau khi có dữ liệu người duyệt. Tập holdout có thể dùng cùng quy trình sau khi chốt điều kiện thí nghiệm. [Bảng pilot theo offer](../results/loan/art8_pilot_v1/credit_audit/credit_screening.csv) · [Phiếu phân công pilot](../results/loan/art8_pilot_v1/reviewer_study/design.json)
