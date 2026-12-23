# Các phép kiểm của lawkg có đúng với nghĩa vụ do chuyên gia đánh dấu không?

`lawkg/verify.py` từ chối bản nháp quy phạm khi nó chép sai luật. Phép thử này hỏi hai điều trên dữ liệu do người khác gán nhãn: phép kiểm có **từ chối nhầm** quy phạm đúng không, và có **thấy lỗi** được cài vào không.

Dữ liệu là OblEx26 (Moore và Bandi, NLLP 2026): văn bản chống rửa tiền của Mỹ, Singapore, Nam Phi và Ả Rập Xê Út, chuyên gia đánh dấu từng chữ là người phải làm, điều kiện, từ chỉ nghĩa vụ. Chỉ có phần test được công bố, không kèm giấy phép, nên **dữ liệu không nằm trong repo**. Tải `oblex26-test-data.zip` từ https://github.com/pjm56/oblex26 (commit `0a3e8452`), giải nén ra ngoài repo. Script kiểm sha256 của file.

```powershell
& $py -X utf8 -B -m research.oblex.score "D:/noi-giai-nen/test.jsonl"                # nửa thiết kế
& $py -X utf8 -B -m research.oblex.score "D:/noi-giai-nen/test.jsonl" --half locked  # nửa khóa
```

## Cách làm

16 văn bản được xếp theo mã băm của tên. Tám văn bản ở vị trí chẵn dùng để thiết kế phép kiểm, tám văn bản còn lại khóa đến khi phép kiểm đã cố định. Ghi trước khi mở: một phép kiểm được giữ quyền từ chối nếu từ chối nhầm không quá 20%.

Trước khi chia nửa, dự án đã xem số đếm chung của cả tập (ví dụ bao nhiêu điều kiện mở đầu bằng từ như "if"). Nửa khóa vì vậy không hoàn toàn mù.

## Kết quả, 23-12-2026

| | Nửa thiết kế (74) | **Nửa khóa, lần mở đầu tiên (368)** | Nửa khóa, sau khi sửa lỗi |
|---|---:|---:|---:|
| Từ chối nhầm, mọi phép kiểm | 5 (6,8%) | **38 (10,3%)** | 33 (9,0%) |
| – điều kiện | 5 (6,8%) | **12 (3,3%)** | 5 (1,4%) |
| – người phải làm | 0/57 | **1/314 (0,3%)** | 0/314 |
| – loại câu | 0 | **29 (7,9%)** | 31 (8,4%) |
| Bỏ mất điều kiện: từ chối | 11/22 | **6/153 (3,9%)** | 43/153 (28,1%) |
| Bỏ mất điều kiện: từ chối hoặc nhắc người duyệt | 16/22 | **79/153 (51,6%)** | 89/153 (58,2%) |
| Cắt điều kiện khỏi cả câu trích: từ chối | 11/14 | **6/112 (5,4%)** | 42/112 (37,5%) |
| Ghi nhầm người phải làm | 13/28 | **42/69 (60,9%)** | 42/69 (60,9%) |
| Biến nghĩa vụ thành quyền | 45/54 | **264/317 (83,3%)** | 264/317 (83,3%) |

Một lỗi cài vào chỉ tính là bắt được khi phép kiểm **chưa** báo trên bản đúng. Lần tính đầu tiên quên điều này và cho số cao hơn (10/153, 8/112, 286/317); cách đếm được sửa sau khi soát mã, còn phép kiểm đã khóa giữ nguyên.

- **Các số trong bảng thuộc về bản mã trước `lawkg` 0.3.** Cột in đậm là bản đã khóa (commit `685117a`), cột cuối là bản ở commit `9369b77`. Bản 0.3 sửa phép kiểm người phải làm; trên nửa thiết kế nó thấy 24/28 lỗi, trước đó 13/28, và từ chối nhầm không đổi (6/74). Nửa khóa không được chấm lại bằng bản 0.3.
- Tiêu chí 20% đạt, nên các phép kiểm giữ quyền từ chối.
- **Phép kiểm điều kiện gần như không bắt được lỗi trên nửa khóa.** Nó không nhận ra đầu câu khi có số đoạn như "3.10" đứng trước, và thiếu cụm "in the event". Lỗi được sửa sau khi đã xem nửa khóa, nên cột cuối **không phải phép thử mù**. Khi trích dẫn, dùng cột in đậm.
- Ngay cả sau khi sửa, khoảng bốn trên mười điều kiện bị mất không sinh ra lời báo hay lời nhắc nào mới. Người duyệt phải đọc cả khoản luật, không chỉ đọc bản nháp.

## Giới hạn

- OblEx26 không đánh dấu thứ tự hai sự kiện hay thời hạn, nên phép kiểm chiều "before" và thời hạn chưa được đo ở đây.
- Dữ liệu chỉ ghi từ chỉ nghĩa vụ. Phân biệt nghĩa vụ, điều cấm và quyền là do `data.py` suy từ các chữ đó.
- Lỗi được cài bằng mã, không phải lỗi thật của LLM. 228 trong 368 quy phạm của nửa khóa đến từ một văn bản.
