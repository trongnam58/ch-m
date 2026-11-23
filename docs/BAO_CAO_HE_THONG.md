# Hệ thống NSAI + Graph-RAG: hình thức hoá văn bản luật thành ràng buộc kiểm được trên nhật ký quy trình, dùng Knowledge Graph thay UML

*Tài liệu giới thiệu hệ thống để báo cáo. Số liệu tại ngày 2026-11-23; lần chạy chính thức đang tiến hành.*

---

## Tóm tắt

Hệ thống nhận đầu vào là **văn bản luật** (4 Quy định Chính sách Nông nghiệp Chung (CAP) của EU) và **nhật ký sự
kiện** (log BPIC2018: chi trả trực tiếp cho nông dân Đức, 43 809 hồ sơ, 2,5 triệu sự kiện). Với mỗi khoản luật, hệ
thống quyết định:

- khoản đó có nghĩa vụ **kiểm được trên log** không; nếu có,
- viết nghĩa vụ đó thành một **ràng buộc DECLARE** (logic thời gian trên chuỗi sự kiện) chạy được trên log.

Một mô hình ngôn ngữ lớn (LLM, gpt-oss-120b) đề xuất ràng buộc. Mọi đề xuất phải qua một chuỗi **kiểm tra ký hiệu
(symbolic)** trước khi được chấp nhận.

Điểm mới trung tâm là **dùng Knowledge Graph (KG) làm mô hình miền thay cho sơ đồ lớp UML** trong cách tiếp cận
Model-Driven Engineering (MDE). Luật, quy trình, ánh xạ khái niệm và các ràng buộc đã kiểm nằm chung trong một đồ thị.
Đồ thị này có metamodel đóng, được dựng tự động từ dữ liệu, và mọi kiểm tra đều chiếu từ đồ thị ra.

![Quy trình hoạt động của hệ thống](img/quy_trinh_he_thong.png)

---

## 1. Bài toán

| | |
|---|---|
| **Đầu vào** | Một khoản luật, ví dụ R1307 Điều 32(1), cùng các khoản mà nó dẫn chiếu |
| **Đầu ra** | Hoặc một ràng buộc DECLARE, ví dụ `Precedence[A, B]` nghĩa là "B chỉ được xảy ra khi trước đó đã có A"; hoặc kết luận **BASELESS**, tức khoản không có nghĩa vụ kiểm được trên từng hồ sơ |
| **Khó ở đâu** | Phần lớn khoản luật nói về việc của Nhà nước, nội dung hồ sơ, cách tính tiền hay định nghĩa, không phải thứ tự các bước xử lý hồ sơ. LLM có xu hướng "cố" sinh ra một ràng buộc trông hợp lý nhưng sai |

Dữ liệu đánh giá gồm 218 khoản lấy mẫu từ 964 khoản. Trong đó 210 khoản được chấm: **3 khoản có ràng buộc
(positive)** và **207 khoản bẫy** (gold là BASELESS). 8 khoản "không chắc" không chấm. Một tập thứ hai bằng tiếng Đức
(InVeKoSV, DirektZahlDurchfV; 255 khoản, phiên bản theo từng năm) đang gán nhãn.

---

## 2. Xuất phát điểm: cách tiếp cận UML + OCL (OVAS) và những gì thay đổi

Hệ thống kế thừa ý tưởng của **OVAS** (bài OCL2026): LLM sinh ràng buộc dưới dạng **cây cú pháp trừu tượng (AST)**,
rồi một "phòng thủ ba tầng" kiểm tra AST đó dựa trên mô hình UML.

| | OVAS (UML + OCL) | Hệ thống này (KG + DECLARE) |
|---|---|---|
| Mô hình miền (M1) | Sơ đồ lớp UML do người thiết kế | **KG dựng tự động** từ văn bản luật, log và ontology đã duyệt |
| Metamodel (M2) | Metamodel UML chuẩn của OMG | **Metamodel KG viết tay, thế giới đóng**: 9 lớp node, các loại cạnh được phép, thuộc tính bắt buộc, nguồn gốc của cạnh |
| Ngôn ngữ ràng buộc | **OCL**: bất biến trên trạng thái đối tượng | **DECLARE** (mẫu logic thời gian LTLf): thứ tự, sự xuất hiện, thời hạn của các bước trên chuỗi sự kiện |
| LLM sinh ra | AST của biểu thức OCL | **AST của ràng buộc DECLARE**: 17 mẫu, danh mục đóng |
| Môi trường kiểu Γ | Lấy từ sơ đồ lớp UML (lớp, thuộc tính, kiểu) | **Chiếu từ tầng Tiến trình của KG**: 170 activity, 60 thuộc tính hồ sơ, 3 thuộc tính sự kiện, kèm miền giá trị quan sát được |
| Thực thi / ngữ nghĩa | Trình đánh giá OCL trên mô hình đối tượng | **Engine DECLARE trên log (M0)**, và **truy vấn Cypher trên Neo4j** cho cùng kết quả từng hồ sơ |
| Truy vết | Liên kết thiết kế ↔ ràng buộc | **Cạnh trong KG**: `GROUNDED_IN` (ràng buộc ↔ khoản luật), `ON` (ràng buộc ↔ activity), `FORMALIZED_AS` (chuẩn tắc ↔ ràng buộc), `CONFLICTS_WITH` / `IMPLIES` / `DUPLICATE_OF` |

### "Với UML thì dịch thành AST và dùng OCL, còn KG thì dùng gì?"

Thay OCL bằng KG đòi hỏi bốn thứ tương ứng:

1. **Vẫn dùng AST, nhưng là AST của DECLARE.**
   - OCL nói về trạng thái tĩnh của đối tượng ("mọi đơn có diện tích > 0"). Tuân thủ quy trình lại nói về **thứ tự theo
     thời gian** ("phải kiểm tra trước khi trả tiền", "trả trong 30 ngày"). Vì vậy ngôn ngữ ràng buộc là DECLARE.
   - AST (`DeclareConstraintAST`) có danh mục mẫu đóng (17 mẫu) và quy tắc cấu trúc. Ví dụ: mẫu một ngôi không có
     activity đích; `time_max` chỉ được dùng với 9 mẫu có ngữ nghĩa thời hạn.
2. **Kiểm kiểu bằng Γ chiếu từ KG**, thay cho Γ lấy từ sơ đồ lớp. Phép tra δ(Activity, a) và δ(C, p) giữ đúng cách của
   OVAS. Khác biệt là bảng tra được **sinh ra từ KG**, và chỉ sinh **sau khi** KG đã qua kiểm metamodel. Một kiểm tra
   tự động xác nhận Γ trên đĩa đúng là phép chiếu của KG hiện tại.
3. **Kiểm mô hình M1 theo metamodel M2 bằng phép kiểm thế giới đóng.** Phép kiểm này đóng vai các quy tắc
   well-formedness mà OCL làm trên UML: node đúng lớp, cạnh đúng loại và đúng chiều, thuộc tính đúng kiểu, không cạnh
   treo. Trong thế giới RDF, chuẩn tương ứng là SHACL. Hệ thống viết phép kiểm bằng Python cho gọn và đóng; chuyển sang
   SHACL là một hướng làm tiếp.
4. **Ngữ nghĩa thực thi có hai cài đặt độc lập phải cho cùng kết quả.**
   - Engine DECLARE chạy trên log.
   - Trình biên dịch AST → **Cypher** chạy trên đồ thị sự kiện trong Neo4j.
   - Hai cài đặt cho cùng phán quyết **từng hồ sơ**: 123/123 luật giả lập (gồm các ca biên về thời gian: cuối tuần,
     cuối tháng, năm nhuận, đổi giờ) và 247/247 luật thật.

Ngoài ra còn một thứ OCL không có sẵn: **kiểm cả tập ràng buộc**. Mỗi mẫu DECLARE được dựng thành một automat (DFA).
Tích hai automat cho biết chính xác, với mọi độ dài vết, khi nào hai ràng buộc **mâu thuẫn**, **kéo theo** nhau hay
**trùng** nhau. Kết quả được ghi lại thành cạnh trong KG.

---

## 3. Những gì là mới trong hệ thống này

1. **KG thay UML làm mô hình miền trong MDE.**
   - Một KG có metamodel đóng chứa 5 tầng: **Pháp lý, Tiến trình, Cầu nối, Chuẩn tắc, Ràng buộc**.
   - Mọi kiểm tra tĩnh (Γ, miền giá trị, MAPS_TO) đều chiếu từ KG ra, không viết tay.
2. **Hợp nhất luật và quy trình trong cùng một mô hình, có truy vết hai chiều.**
   - Từ một ràng buộc: biết nó dựa trên khoản luật nào và nói về activity nào.
   - Từ một khoản luật: biết nó đã được hình thức hoá thành ràng buộc nào, và ràng buộc đó mâu thuẫn hay kéo theo ràng
     buộc nào khác.
3. **Tầng Cầu nối (MAPS_TO).** Thuật ngữ trong khoản luật được nối với **loại giấy tờ** trong log thông qua ontology đã
   được người duyệt. Tầng này dùng để gợi ý cho LLM, để kiểm "activity có liên quan tới khoản luật không" (N4), và làm
   một tín hiệu cảnh báo.
4. **Cho phép và kiểm việc LLM "từ chối".**
   - LLM phải phân tích ai mang nghĩa vụ và nghĩa vụ đó có quan sát được trên log không (kiểm D), rồi mới được viết ràng
     buộc. LLM được phép trả "không có ràng buộc".
   - Một **khung chuẩn tắc với danh mục đóng** (cấu hình N) phân loại khoản luật thành thứ tự, thời hạn, cấm, nội dung,
     tính toán, tổ chức, chế tài hoặc định nghĩa. Các loại không diễn đạt được bằng DECLARE được **code** kết luận
     BASELESS, không để LLM tự quyết.
5. **Kiểm dựa trên chính log.** Ràng buộc được chạy thử trên 43 809 hồ sơ thật:
   - **rỗng**: không hồ sơ nào kích hoạt ràng buộc;
   - **vi phạm hàng loạt**: hơn 20% số hồ sơ được kích hoạt bị vi phạm; một cơ quan hoạt động bình thường hiếm khi vi
     phạm luật ở quy mô đó, nên thường là ràng buộc bị viết sai.

   Kết quả được gửi ngược cho LLM kèm phản ví dụ.
6. **Giải thích và cảnh báo cho người duyệt.**
   - **Proof trace**: mỗi luật kèm khoản gốc, dẫn chứng LLM trích (có kiểm trích đúng nguyên văn), các vòng kiểm đã qua,
     số hồ sơ kích hoạt và vi phạm, và mâu thuẫn với luật khác.
   - **Nhãn REVIEW**: 5 tín hiệu cảnh báo cố định, cùng bảng "giữ lại – rủi ro".
7. **Đánh giá nghiêm ngặt và tái lập được.**
   - Đăng ký trước quy tắc đánh giá; có khoản bẫy, có mức chuẩn tầm thường ("luôn BASELESS").
   - Kiểm định McNemar chính xác; ablation tắt từng thành phần; phân tích độ nhạy.
   - Mỗi kết quả ghi dấu SHA-256 của dữ liệu và của code.
   - Ba phép kiểm thường trực: dữ liệu phái sinh = dựng lại từ nguồn; bất biến trên mọi đầu ra; phát lại câu trả lời LLM
     bằng code hiện tại.

> Không coi là mới: bản thân vòng "LLM → DECLARE → kiểm cú pháp / activity → hỏi lại" đã có trong công trình trước
> (arXiv 2408.17316). Đóng góp nằm ở KG làm mô hình miền, ở các kiểm dựa trên log và khung chuẩn tắc, và ở cách đánh giá.

---

## 4. Kiến trúc ba mức MDE (M2 / M1 / M0): để làm gì, hoạt động ra sao

```
 M2  METAMODEL (viết tay, đóng)      "cái gì được phép tồn tại"
     9 lớp node · các loại cạnh được phép, đúng chiều · thuộc tính bắt buộc, đúng kiểu
     · danh mục 8 loại chuẩn tắc · 17 mẫu DECLARE trong AST
          │ kiểm: mọi đồ thị M1 phải tuân thủ (sai → pipeline dừng)
          ▼
 M1  MÔ HÌNH = KNOWLEDGE GRAPH       "thế giới cụ thể này trông ra sao"
     Pháp lý · Tiến trình · Cầu nối · Chuẩn tắc · Ràng buộc   →  chiếu ra Γ (môi trường kiểu)
          │ ràng buộc được thực thi trên
          ▼
 M0  DỮ LIỆU = LOG BPIC2018          "chuyện gì đã thực sự xảy ra"
     43 809 hồ sơ · 2,5 triệu sự kiện · 170 activity
```

**Để làm gì.** Mỗi mức trả lời một câu hỏi khác nhau, và **lỗi ở mức trên chặn được lỗi ở mức dưới trước khi tốn
công**:

- **M2 → M1:** một KG dựng sai (ví dụ cạnh `MAPS_TO` trỏ từ khoản luật vào một activity thay vì vào loại giấy tờ) bị
  phát hiện ngay. Γ sinh từ KG sai đó sẽ không bao giờ được dùng.
- **M1 → ràng buộc:** ràng buộc dùng một activity không có trong KG, một thuộc tính sai kiểu, hay một giá trị không thể
  xuất hiện (ví dụ năm 2018 trong log 2015–2017) bị chặn **trước khi** chạy trên log.
- **Ràng buộc → M0:** chỉ ràng buộc qua được mọi kiểm tĩnh mới được chạy trên 2,5 triệu sự kiện để kiểm rỗng, kiểm vi
  phạm hàng loạt và đối chiếu từng hồ sơ.

**Hoạt động ra sao.** `run_pipeline pre` chạy các cổng theo thứ tự: KG tuân thủ metamodel → Γ trên đĩa đúng là phép
chiếu của KG → tầng Cầu nối khớp ontology đã duyệt → dữ liệu phái sinh đúng là kết quả dựng lại từ nguồn. Bước nào sai
thì dừng, không chạy LLM.

### Năm tầng của KG (M1), số liệu thật

| Tầng | Node | Cạnh | Dựng từ |
|---|---|---|---|
| **Pháp lý** | 560 Điều, 867 khoản, 28 Phụ lục, 60 thuật ngữ định nghĩa | 2 415 dẫn chiếu (`REFERS_TO`), 276 `USES_TERM` | Văn bản 4 Quy định (tách khoản, nhận diện dẫn chiếu tự động) |
| **Tiến trình** | 170 activity, 62 thuộc tính | 3 639 `DIRECTLY_FOLLOWS`, 340 `HAS_ATTRIBUTE` | Log BPIC2018 (tất định, không dùng LLM) |
| **Cầu nối** | 8 loại giấy tờ | 623 `MAPS_TO` (khoản → loại giấy tờ), 170 `OF_DOCTYPE` | Ontology do người duyệt |
| **Chuẩn tắc** | Norm (khung chuẩn tắc của cấu hình N) | `FORMALIZED_AS` → ràng buộc | Phân tích của LLM đã qua kiểm |
| **Ràng buộc** | VerifiedConstraint (ví dụ 29 luật của cấu hình Y) | `GROUNDED_IN`, `ON`, `CONFLICTS_WITH`, `IMPLIES`, `DUPLICATE_OF` | Ràng buộc đã qua mọi lớp kiểm |

KG đầy đủ của một cấu hình được nạp vào **Neo4j** để xem và truy vấn.

---

## 5. Ba tầng kiểm chứng và vòng sinh–kiểm: để làm gì, hoạt động ra sao

**Ý tưởng:** không tin LLM, mà **kiểm từ rẻ đến đắt**. Mỗi lần kiểm thất bại trả về một **chẩn đoán cụ thể** cho LLM
sửa ở vòng sau, tối đa 5 vòng.

```
LLM trả JSON (phân tích nghĩa vụ + ràng buộc)
 ├─ D    Phân tích nghĩa vụ hợp lệ? LLM nói "không có nghĩa vụ quan sát được" → BASELESS
 ├─ N1–N2 (cấu hình N) Khung chuẩn tắc đúng, trích dẫn là nguyên văn? Loại không diễn đạt được → BASELESS
 ├─ TẦNG 1  Cú pháp: đúng cấu trúc AST, mẫu thuộc danh mục đóng, thời hạn chỉ ở mẫu có thời hạn
 ├─ TẦNG 2  Kiểu (Γ từ KG): activity có trong KG? thuộc tính đúng kiểu, đúng mức (hồ sơ / sự kiện)?
 │          giá trị có thể xuất hiện trên log (miền giá trị)?
 ├─ D    Nhất quán: đã nói "nghĩa vụ của Nhà nước" mà vẫn trả ràng buộc trên hồ sơ? → hỏi lại
 ├─ N3–N5 Thời hạn đã trích có trong ràng buộc? Mẫu hợp loại chuẩn tắc? Activity có được KG (MAPS_TO) hỗ trợ?
 ├─ B    Chạy trên log: có hồ sơ nào kích hoạt không (không rỗng)?
 ├─ v2   (cấu hình Z) Vi phạm hàng loạt trên log? → trả phản ví dụ cụ thể
 └─ TẦNG 3  Ngữ nghĩa: con số, ngày tháng có trong văn bản luật không; một LLM giám khảo đọc bản DỊCH NGƯỢC tất định
            của ràng buộc và so với khoản luật → TƯƠNG ĐƯƠNG / ĐẢO CHIỀU / SAI NGƯỠNG / KHÔNG CÓ CĂN CỨ
```

**Vì sao cần cả ba tầng.** Mỗi tầng bắt một loại lỗi mà tầng khác không thấy:

- **Tầng 1–2** bắt lỗi **hình thức**: activity bịa, thuộc tính sai, giá trị không thể có. Các lỗi này rẻ và chắc chắn,
  không cần log hay LLM.
- **Các kiểm trên log (B, v2)** bắt lỗi **"đúng hình thức nhưng vô nghĩa trên dữ liệu"**: ràng buộc không bao giờ được
  kích hoạt, hoặc vi phạm ở quy mô bất thường.
- **Tầng 3** bắt lỗi **ngữ nghĩa**: ràng buộc hợp lệ, chạy được, nhưng nói khác điều khoản luật nói (đảo chiều, sai
  ngưỡng, bịa căn cứ).

**Bằng chứng tác dụng.** Trên lần chạy thử v1.2, so cặp trên 210 khoản: tắt Tầng 3, tắt vòng tự sửa, hoặc tắt kiểm
nghĩa vụ D đều làm kết quả **kém đi có ý nghĩa thống kê** (p < 0,0001). Tắt Tầng 1–2 cũng kém đi có ý nghĩa
(p = 0,013).

**Ví dụ.** Khoản R1306 Điều 70(2) quy định Nhà nước thành viên phải lập một hệ thống. Bản đầu tiên của hệ thống sinh ra
`Precedence[…] | năm == 2018`, trong khi log chỉ có các năm 2015–2017. Hệ thống hiện tại có hai lớp bảo vệ cho trường
hợp này:

- **Phân tích nghĩa vụ (D):** LLM phải xác định ai mang nghĩa vụ trước khi viết ràng buộc. Ở cả lần chạy thử v1.2 lẫn
  lần chạy chính thức, LLM nhận ra đây là nghĩa vụ của Nhà nước và **tự kết luận BASELESS ngay ở vòng 1**, đúng với
  gold.
- **Nếu LLM vẫn viết ràng buộc như bản cũ:** Tầng 2 (miền giá trị) chặn "năm 2018 không thể xuất hiện trên log", và kiểm
  nhất quán D chặn "nghĩa vụ của Nhà nước nhưng lại ràng buộc trên từng hồ sơ".

---

## 6. KG thay UML: ưu điểm

| Ưu điểm | Cụ thể trong hệ thống |
|---|---|
| **Dựng tự động từ dữ liệu**, không cần người vẽ mô hình | Tầng Tiến trình sinh tất định từ log; tầng Pháp lý sinh từ văn bản luật. Kiểm thường trực: dựng lại từ nguồn phải ra đúng file đang dùng |
| **Một mô hình cho nhiều loại tri thức** | Luật, quy trình, ánh xạ khái niệm, chuẩn tắc, ràng buộc và quan hệ giữa các ràng buộc cùng nằm trong một đồ thị. UML khó biểu diễn văn bản luật và dẫn chiếu |
| **Truy xuất theo cấu trúc (Graph-RAG)** | Ngữ cảnh cho LLM là các khoản được dẫn chiếu thật (`REFERS_TO`), định nghĩa (`DEFINES` / `USES_TERM`) và loại giấy tờ (`MAPS_TO`), thay vì đoạn văn "giống" theo từ khoá |
| **Truy vết và giải thích** | Mỗi ràng buộc là một node có cạnh tới khoản luật và activity, nên proof trace và nhãn REVIEW được dựng thẳng từ đồ thị |
| **Thực thi được** | Ràng buộc biên dịch thành truy vấn Cypher và chạy ngay trên đồ thị sự kiện trong Neo4j |
| **Tiến hoá theo dữ liệu** | Phiên bản luật theo năm (tập Đức), ontology mới hay log mới đều thêm vào thành tầng hoặc node, không phải vẽ lại sơ đồ |
| **Dữ liệu thật về miền giá trị** | Γ biết các giá trị thực sự quan sát được (miền giá trị), nên chặn được điều kiện "không bao giờ đúng". Sơ đồ lớp UML chỉ có kiểu, không có phân bố dữ liệu |

## 7. KG thay UML: nhược điểm và hạn chế cố hữu

| Hạn chế | Vì sao là cố hữu | Hệ thống xử lý thế nào |
|---|---|---|
| **Không có ngữ nghĩa hình thức chuẩn** như UML + OCL (đặc tả OMG) | KG là cấu trúc dữ liệu linh hoạt; ý nghĩa của node và cạnh do người dựng quy định | Viết **metamodel đóng** và kiểm nó như một cổng bắt buộc; ghi rõ ngữ nghĩa của từng loại cạnh |
| **Mô hình mô tả "đã xảy ra", không phải "phải xảy ra"** | Tầng Tiến trình rút từ log nên phản ánh hành vi thực tế, kể cả sai sót; UML do người thiết kế thể hiện ý định | Không dùng tầng Tiến trình làm chân lý: chỉ dùng để kiểm "có thể xảy ra" (activity, miền giá trị), còn đúng sai so với luật vẫn do văn bản luật và gold quyết định |
| **Hệ kiểu yếu hơn UML** | Không có kế thừa, bội số (multiplicity) hay kiểu phức hợp như sơ đồ lớp | Γ chỉ dùng kiểu cơ bản (Boolean, số, chuỗi, ngày) và miền giá trị; đủ cho DECLARE |
| **Ánh xạ khái niệm cần người duyệt** | Nối "thuật ngữ luật" với "loại giấy tờ trong log" là việc diễn giải, không suy ra được hoàn toàn từ dữ liệu | Ontology có trạng thái duyệt; tầng Cầu nối chỉ được dựng từ ontology đã duyệt và được kiểm khớp |
| **Chất lượng KG phụ thuộc bộ tách văn bản và log** | Lỗi tách khoản, lỗi nhận diện dẫn chiếu hay log ẩn danh đều đi thẳng vào KG | Kiểm thường trực và nhiều lượt rà soát dữ liệu (ví dụ đã sửa khoản bị tách sai, dẫn chiếu sai văn bản) |
| **Công cụ kém trưởng thành hơn** | UML / OCL có trình soạn thảo, trình kiểm và trình sinh mã chuẩn; quanh KG phải tự viết nhiều phần | Tự viết các phần đó và kiểm chéo: engine ↔ Cypher, DFA ↔ engine, dựng lại ↔ đĩa |
| **Ngôn ngữ ràng buộc hẹp hơn OCL** | DECLARE không có phép tính số học giữa các thuộc tính và không nói được về nội dung giấy tờ | Khung chuẩn tắc đưa các loại này về BASELESS, không ép thành luật sai (xem mục 9) |
| **Truy xuất đồ thị chưa chứng minh được lợi ích** | Ngữ cảnh 1 bước dẫn chiếu có thể thêm nhiễu nhiều hơn thông tin | Trung thực trong đánh giá: so Y (đồ thị) với X (chỉ khoản luật) và R (BM25); hiện **chưa** thấy Y tốt hơn X một cách vững (mục 8) |

---

## 8. Đánh giá: thiết kế và kết quả hiện có

**Thiết kế.**
- **Gold và đăng ký trước:** gold do người duyệt, quy tắc đánh giá được đăng ký trước. Mọi thay đổi sau đó đều được ghi
  lại kèm thời điểm và lý do.
- **Cấu hình so sánh:** X (chỉ khoản luật), **Y** (Graph-RAG, cấu hình chính), 6 ablation của Y, R (RAG BM25 cùng ngân
  sách ký tự), N (khung chuẩn tắc), Z cùng 5 ablation của Z (KG giàu hơn).
- **Phương pháp so sánh:** McNemar chính xác trên cùng các khoản, và mức chuẩn "luôn trả BASELESS".
- **Đối chiếu từng hồ sơ (TN7):** chạy luật hệ thống sinh và luật gold trên toàn bộ log, so phán quyết từng hồ sơ.

**Kết quả (CAP, 210 khoản được chấm).**

| | X | Y (Graph-RAG) | Luôn BASELESS |
|---|---|---|---|
| v1.2 (chạy thử) | 190 | 192 | 207 |
| Lần chạy chính thức (ngày 1) | **194** | **184** | 207 |
| Luật sai trên khoản bẫy (chính thức) | 12/207 | 23/207 | 0 |
| Khoản positive đúng | 0/3 | 0/3 | 0/3 |

**Đọc kết quả một cách trung thực.**
- **Ổn định qua mọi lần chạy:**
  - **0/3 khoản positive đúng.** Theo chấm thành phần, hệ thống nhận ra có nghĩa vụ ở 1–2 khoản, nhưng chọn sai mẫu
    DECLARE ở cả 3.
  - **Y thua mức chuẩn "luôn BASELESS"** (p < 0,0001).
  - **TN7 cho κ ≈ 0:** luật sinh ra không phân loại hồ sơ giống luật gold.
- **Không ổn định giữa các lần chạy:** với cùng code, dữ liệu và prompt, chỉ khoảng **20%** câu trả lời đầu tiên của
  LLM giống hệt nhau giữa hai lần chạy. Nhà cung cấp (Cerebras) không cho kết quả tất định, kể cả ở temperature 0. Hệ
  quả là **10–18 khoản đổi giữa đúng và sai**.
  - Chính vì vậy, so X với Y đảo chiều giữa v1.2 (p = 0,79) và lần chính thức (p = 0,013).
  - **Đã quyết định thêm 2 lần chạy lặp X và Y** để báo trung bình, khoảng dao động và số khoản ổn định. Một kết luận
    X vs Y chỉ được nêu khi cùng chiều ở cả 3 lần.
- **Điều đo được chắc chắn:** các lớp kiểm ký hiệu **có tác dụng** (ablation có ý nghĩa), và **mọi luật sai lọt qua đều
  là sai ngữ nghĩa**: chúng đã qua mọi lớp kiểm, không có luật nào lọt vì lỗi code.

**Trạng thái.** Lần chạy chính thức gồm 16 cấu hình và 4 lượt lặp, chạy liên tục bằng hàng đợi trên 2 key, dự kiến
khoảng 9 ngày. Tập Đức (tập positive chính cho N và R) chờ hoàn tất gán nhãn.

---

## 9. Hạn chế bản chất (không sửa được bằng code)

1. **DECLARE không diễn đạt được nghĩa vụ về nội dung hay tính toán; log không chứa nội dung giấy tờ.** Vì vậy 207/210
   khoản là bẫy, và mức chuẩn "luôn BASELESS" rất cao.
2. **Rất ít khoản positive:** 3 trên CAP; tập Đức (theo AI gán nhãn thứ nhất) khoảng 6/255. Với 0/3, khoảng tin cậy 95%
   là [0%, 56%], nên chưa kết luận được về khả năng hình thức hoá đúng.
3. **Đếm ngày làm việc không trừ ngày lễ:** log ẩn danh, không biết hồ sơ thuộc bang nào. Gold không có thời hạn nên
   không ảnh hưởng số liệu hiện tại.
4. **CAP dùng bản gốc của luật**, trong khi luật được sửa đổi trong giai đoạn 2015–2017. 18 khoản có sửa đổi, đều là
   bẫy. Bỏ 18 khoản này rồi chấm lại cho cùng kết luận. Tập Đức dùng phiên bản theo từng năm.

Ngoài ra:
- **Giám khảo Tầng 3 mặc định cùng model với bộ sinh**, nên có rủi ro tự chấm. Hệ thống có tuỳ chọn dùng giám khảo khác
  model.
- **Truy xuất lúc sinh luật đọc KG dạng JSON**; Neo4j dùng để trình bày và để kiểm bằng Cypher.

---

## 10. Hướng tiếp theo

- **Hoàn tất lần chạy chính thức và các lần lặp**; báo cáo kèm độ dao động giữa các lần chạy.
- **Tập Đức:** hoàn tất gold (AI thứ hai cùng bước phân xử), chạy đánh giá chính cho N và R.
- **Mở rộng dữ liệu positive** bằng cặp luật × log khác, đây là giới hạn lớn nhất hiện nay.
- **Chuẩn hoá metamodel KG sang SHACL**; thêm lịch ngày lễ khi biết vùng của hồ sơ.
- **Giám khảo khác model**, và đánh giá chất lượng giải thích (proof trace).

---

## Phụ lục: bản đồ mã nguồn

| Thành phần | File |
|---|---|
| Metamodel M2 | `src/kg/metamodel.py`, `src/mde/constraint_ast.py` (AST DECLARE) |
| Dựng KG (M1) | `src/kg/legal_graph_builder.py`, `legal_enrichment.py`, `process_graph_builder.py`, `mapping_graph_builder.py`, `constraint_export.py` |
| Γ chiếu từ KG | `src/mde/schema_from_kg.py`, `src/mde/typing_environment.py` (Tầng 1–2) |
| Truy xuất | `src/neural/graph_context.py` (Graph-RAG; BM25 cho cấu hình R) |
| Vòng sinh–kiểm | `src/evaluation/real_llm_client.py`, `src/symbolic/domain_profiles.py` (prompt) |
| Các kiểm | `obligation_gate.py` (D), `norm_frame.py` (N1–N5), `log_grounding.py` (B), `process_checks.py` (v2), `verbalizer_roundtrip.py` (Tầng 3) |
| Ngữ nghĩa thực thi | `src/symbolic/declare4py_verifier.py` (engine trên log), `src/kg/cypher_compiler.py` (Cypher / Neo4j), `src/symbolic/constraint_set_checks.py` (DFA) |
| Giải thích, đánh giá | `proof_trace.py`, `review_flags.py`, `verification_funnel.py`, `cap_scoring.py`, `cap_conformance.py` |
| Chạy và kiểm | `scripts/run_pipeline.py` (`pre` / `post` / `replay`), `scripts/run_cap_generation.py`, `scripts/run_queue.ps1` |

Tài liệu chi tiết: `docs/KIEN_TRUC.md` (kiến trúc kỹ thuật), `docs/V2_DANG_KY_TRUOC.md` (đăng ký trước và mọi thay
đổi), `docs/HUONG_DAN_THUC_NGHIEM.md` (cách chạy).
