# openlaw: chỗ luật còn để ngỏ, đặt cạnh kết luận của v9.0

v9.0 kiểm mỗi quy tắc theo một cách hiểu luật. Có sáu chỗ cách hiểu đó chưa chắc. Gói này cho biết từng kết luận **có đổi không nếu luật được hiểu khác đi**, và nếu có thì cần hỏi câu nào.

**Đọc như một phát hiện về quy tắc, không như một phương pháp.** Cả sáu câu hỏi chỉ có thể nới quy tắc, không thể siết. Vì vậy trên log sạch, kết luận "đạt" luôn là `HOLDS`, và chỉ cần nhìn kết luận của v9.0 cũng đoán đúng nhãn: 671/671 trên dev, 5.482/5.483 trên External, 2.814/2.814 trên D4. Ở lỗi F1–F9 trên dev, trong 29.366 cặp mà lớp này trả lời, cách đoán đơn giản đúng 29.244, lớp này đúng 29.013. Điều đáng báo cáo là bao nhiêu vi phạm còn đứng vững ở mọi cách hiểu: 14/251, 73/1.636 và 44/858. v9.0 chỉ kết luận được 0, 1 và 0 trong số đó.

Nó không sửa kết luận nào. Không gọi gói này thì v9.0 chạy y như cũ: `v90/` không biết tới nó và dấu mã không đổi.

| Nhãn | Nghĩa |
|---|---|
| `HOLDS` | Không cách hiểu nào làm kết luận thành vi phạm |
| `DEPENDS` | Tùy cách hiểu; kèm câu cần hỏi người am hiểu luật |
| `UNSEEN` | Cách hiểu khác cần loại sự kiện mà người hỏi không được xem |
| `LOG_ONLY` | Vi phạm ở mọi cách hiểu **trên nhật ký này**; kèm chứng từ cần đối chiếu |

`LOG_ONLY` không phải lời khẳng định vi phạm. Vi phạm ở mọi cách hiểu nghĩa là không thấy bản ghi nào, và một bản ghi bị mất trông giống hệt như vậy.

## Cách làm

1. [questions.json](questions.json) ghi sáu câu hỏi: quy tắc bị ảnh hưởng, câu hỏi, chứng từ cần có, câu trả lời mà v9.0 đang giả định (`now`), và câu trả lời ngược lại làm đổi nhật ký thế nào (`change`). Chỉ có bốn kiểu đổi được phép; sai mẫu là bị từ chối.
2. Với mỗi nhật ký có thể có (do phần phục hồi của v9.0 đưa ra) và mỗi cách hiểu, chạy **đúng bộ kiểm SQL của v9.0**. Không có bộ luật thứ hai.
3. So các kết quả rồi gắn nhãn. Phần tính chỉ dùng những gì người hỏi được xem.
4. [graph.py](graph.py) đưa câu hỏi vào đồ thị luật: khoản luật → quy tắc → câu hỏi → chứng từ.

Sáu câu hỏi do nhóm viết tay, chưa có chuyên gia xác nhận. Từ `lawkg` có thể sinh câu hỏi theo cùng mẫu, xem [lawkg](../lawkg/README.md); các số dưới đây chỉ dùng sáu câu viết tay.

## Chạy

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"
& $py -X utf8 -B -m openlaw graph --rule R15     # đồ thị, và những gì còn để ngỏ quanh R15
& $py -X utf8 -B -m openlaw dev                  # 125 hồ sơ dev, offline
& $py -X utf8 -B -m openlaw external --events "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet"
& $py -X utf8 -B -m openlaw ask --person User_118 --case Application_1000158214 --question "R07 đạt không?"
```

`external` chỉ chạy một lần, sau khi `dev` đã chạy xong với đúng mã này, và cần kết quả External của v9.0 còn nguyên trong `results/loan/workflow_v90/external/`. Chạy trong thư mục có các kết quả đó: Git không chép `results/` sang nhánh hay thư mục khác. Cả `dev` và `external` dừng, không ghi gì, nếu kết luận của v9.0 lệch khỏi số đã công bố.

Hai giới hạn đã biết, giữ nguyên vì mã đã khóa:

- **Câu Q4 khi thiếu mã offer:** một lần nhận và một lần hủy cùng thiếu mã thì được coi là cùng một offer; chỉ lần nhận thiếu mã thì được coi là offer khác. Trên dev, coi trường hợp đầu là "chưa rõ" không làm đổi nhãn nào. External và D4 chưa đo.
- **Đồ thị luật vẫn còn hai liên kết sai** từ Điều 25(2) tới Điều 5 và Điều 8. `lawkg` đã bỏ hai liên kết này khi đọc; `openlaw graph` thì chưa.

Khi `v9.0` không thử hết các nhật ký có thể có (tối đa 8), lớp này không gắn `HOLDS` hay `LOG_ONLY`.

## Kết quả dev

Số mô tả: lớp này được thiết kế trên dev. Kết luận của v9.0 tính lại trùng tuyệt đối với số đã công bố ở cả sáu tình huống.

- Log sạch, thấy hết: 65,6% kết luận không bị cách hiểu nào biến thành vi phạm; 34,4% tùy cách hiểu. Cả hai nhãn sai 0 lần.
- Thiếu quyền: 77,1% kết luận nhận nhãn "không đủ quyền để biết".
- `HOLDS` và `DEPENDS` chỉ sai khi kết luận của v9.0 đã sai: 0 lần do lớp này gây ra. `LOG_ONLY` sai 294/318 lần ở lỗi F1–F9, nên không được dùng như một kết luận.
- Ba câu hỏi Q2, Q1, Q4 làm rõ 169/237 cặp còn tùy cách hiểu.
- **Hai giả thuyết không đạt trên dev và được giữ nguyên:** L1 và L2, đều vì nhóm F10–F18, nơi chính v9.0 sai 1,43%. L5 được thêm sau khi thấy điều đó, trước lượt External.
- Ở lỗi F1–F9, 12% kết luận không có nhãn, vì v9.0 chưa thử hết các nhật ký có thể có.

## Kết quả External

Chủ dự án chạy một lần ngày 23-12-2026, bằng đúng mã đã đẩy lên GitHub trước đó (`7305de8`). 1.000 hồ sơ log sạch, 300 hồ sơ có lỗi cài thêm. Kết luận của v9.0 trùng số đã công bố ở cả sáu tình huống. Đạt 4/5 giả thuyết.

| Tình huống | Số kết luận | `HOLDS` | `DEPENDS` | `UNSEEN` | `HOLDS` sai | `DEPENDS` sai |
|---|---:|---:|---:|---:|---:|---:|
| Log sạch | 5.483 | 72,1% | 27,9% | 0,0% | 0,00% | 0,00% |
| Lỗi F1–F9 | 71.560 | 67,7% | 31,4% | 0,0% | 0,21% | 0,38% |
| Lỗi F10–F18 | 21.044 | 68,6% | 31,4% | 0,0% | 1,02% | 0,79% |
| Thiếu quyền | 15.433 | 0,1% | 16,7% | 83,3% | 0/11 | 0,00% |
| Thiếu quyền + F1–F9 | 39.595 | 0,1% | 10,6% | 89,1% | 16/53 | 0,00% |
| Thiếu quyền + F10–F18 | 10.402 | 0,1% | 13,1% | 86,8% | 0/7 | 0,00% |

- **L1 không đạt.** Cận trên của `HOLDS` sai là 1,57% ở F10–F18, và 16 trên 53 nhãn sai ở thiếu quyền + F1–F9. L2 đến L5 đạt. L5 được thêm sau khi thấy dev, trước lượt này.
- **Lớp này không thêm lỗi nào** ở hai nhãn đó: nhãn chỉ sai khi v9.0 đã sai.
- `LOG_ONLY` sai 633/643 lần ở F1–F9, nên không phải là một kết luận.
- Ba câu Q2, Q1, Q4 làm rõ 1.138/1.563 cặp còn tùy cách hiểu (72,8%).
- 73/1.636 vi phạm đúng với mọi cách hiểu.
- Khi thiếu quyền, lớp này giúp được ít: phần lớn là "không đủ quyền để biết", và `HOLDS` gần như không xuất hiện.

## Kết quả D4

Chủ dự án mở D4 đúng một lần ngày 23-12-2026, bằng đúng mã đã khóa (`7b1d433c…`), trong cùng lượt với v9.0. 512 hồ sơ log sạch, 300 hồ sơ có lỗi cài thêm, vai trò lấy từ dev. Kết luận của v9.0 trùng với kết quả v9.0 của lượt đó ở cả sáu tình huống. Đạt 4/5 giả thuyết.

| Tình huống | Số kết luận | `HOLDS` | `DEPENDS` | `UNSEEN` | `HOLDS` sai | `DEPENDS` sai |
|---|---:|---:|---:|---:|---:|---:|
| Log sạch | 2.814 | 71,9% | 28,1% | 0,0% | 0,00% | 0,00% |
| Lỗi F1–F9 | 73.393 | 68,4% | 30,8% | 0,0% | 0,23% | 0,37% |
| Lỗi F10–F18 | 21.363 | 69,6% | 30,4% | 0,0% | 1,41% | 0,86% |
| Thiếu quyền | 8.311 | 5,2% | 13,3% | 81,5% | 0/430 | 0,00% |
| Thiếu quyền + F1–F9 | 45.309 | 3,4% | 10,8% | 85,5% | 27/1.563 | 0,00% |
| Thiếu quyền + F10–F18 | 12.061 | 2,9% | 12,7% | 84,4% | 24/352 | 0,13% |

- Cột "Số kết luận" chỉ đếm kết luận **có nhãn**. Ở F1–F9, v9.0 đưa ra 85.850 kết luận đạt hoặc không đạt: 73.393 có nhãn, 12.457 (14,5%) không có, vì v9.0 chưa thử hết các nhật ký có thể có. Trong 85.850 đó, 85.845 thuộc các cặp mà quy tắc thật sự áp dụng.
- **L1 không đạt, như trên dev và External.** Cận trên của `HOLDS` sai là 2,08% ở F10–F18, 3,20% ở thiếu quyền + F1–F9 và 13,77% ở thiếu quyền + F10–F18; ngưỡng là 1%. Khi log có thể hỏng, đừng viết `HOLDS` là chắc chắn. L2 đến L5 đạt.
- **Lớp này hầu như không thêm lỗi:** `HOLDS` không sai lần nào khi v9.0 đúng; `DEPENDS` sai thêm 1/22.584 lần ở F1–F9 và 4/6.494 lần ở F10–F18.
- `LOG_ONLY` sai 569/579 lần ở F1–F9, nên không phải là một kết luận.
- Ba câu Q2, Q1, Q4 làm rõ 599/814 cặp còn tùy cách hiểu (73,6%).
- 44/858 vi phạm đúng với mọi cách hiểu.
