# Mục 08 · SS1–SS3: v10.2 và kienquang/neuron_symbolic_MDE

Người đọc: phiên kiểm độc lập và chủ dự án. Công cụ: [v102.py](../../../../../compare_github/v102.py). Số cũ của v9.0 ở [compare_github](../../../../../compare_github/README.md) giữ nguyên và không được dùng lại ở đây.

## SS1 · Giao thức chung

- **Phiên bản.** Phía kia: commit `1310a41`, bốn tệp có dấu SHA-256 trong `upstream.py`. Phía ta: v10.2, dấu mã ghi trong tệp kết quả.
- **Ánh xạ nghĩa vụ.** R01–R22 của hai bên khai báo giống hệt nhau: khoản, mẫu Declare, hai hoạt động, điều kiện, số ngày. `upstream.checker` dừng nếu lệch một mục. Danh sách nằm ở `v90.core.graph.catalog`.
- **Quy ước vòng đời của R12.** Ta chỉ tính cuộc gọi đã hoàn tất, họ tính mọi dòng. Giữ cả hai phép đo: "nguyên trạng" và "cùng quy ước R12" (bỏ dòng gọi chưa hoàn tất trước khi đưa R12 cho họ).
- **Còn hiểu khác nhau.** R16 (ta xét từng offer), R11 và R22 (ta không áp dụng khi không còn offer mở lúc hủy). Không căn chỉnh, vì không có cách trung lập.
- **Loại khỏi phép so.** R23–R30 của họ là quy tắc bẫy, không có trong danh mục 22. Lượt mà SQL không cho đạt hay vi phạm (quy tắc chưa phát sinh) không có nhãn và được đếm riêng. R06 không có nhãn tham chiếu nên đứng ngoài mẫu số của **mọi** cách: các lượt kiểm chỉ gồm 21 quy tắc. v10.2 luôn bỏ ngỏ R06, và bảng không thể hiện điều đó. Ở hai chế độ từ văn bản, R06 vẫn là một trong 22 mục cần sinh quy tắc.
- **Trường thiếu.** Hai bên nhận cùng danh sách bản ghi, cùng cột. Không bù trường cho bên nào.
- **Chung cho hai bên.** 125 hồ sơ dev, ba lần làm hỏng mỗi kiểu, quyền xem toàn bộ, văn bản 2008/48. Chi phí gọi mô hình bằng 0.

## SS2 · Ba chế độ

| Chế độ | Lệnh | Tình trạng |
|---|---|---|
| Cùng quy tắc | `python -B -X utf8 -m research.compare_github.v102 given-rules --seeds 3 --workers 4 --out <tệp mới>` | Đã chạy đủ, ngoại tuyến |
| Cùng đoạn luật | `... packets DIR` ghi `passage.jsonl`; hai bên sinh quy tắc; `... score passage <ta> <họ> --given <kết quả given-rules>` | **Chưa có số.** Cả hai bên cần mô hình thật. Đường nối đã thử ngoại tuyến |
| Từ văn bản đầy đủ | `packets` ghi `full-text.jsonl`, không có mã khoản; `... score full-text ...` | **Chưa có số.** Bộ sinh của họ cần đoạn có sẵn, và bản ghim không có mã truy xuất hay mẫu hỏi |

Vì phía kia không tự tìm khoản, `packets` ghi thêm `full-text-shared-retriever.jsonl`: năm khoản do bộ tìm chữ của ta đưa ra, giống nhau cho hai bên. Đó là **bản tích hợp của ta**, không phải hệ thống gốc của họ. Bộ tìm này chỉ thấy đúng khoản ở 13/22 mục ([bo_tim_chung.json](bo_tim_chung.json)), nên nó đã chặn trên kết quả của cả hai.

Câu hỏi trong gói lấy từ mô tả quy tắc của họ, đã bỏ số điều. Câu chữ vẫn là của họ, nên có thể lợi cho họ. Phía ta nộp bằng `convert <mục> <draft.json>`: lấy quy tắc đầu tiên trong bản nháp, không nhìn đáp án; không viết được bằng Declare thì tính là từ chối.

## SS3 · Kết quả ở chế độ cùng quy tắc

Nguồn: `quy_tac_cho_san_nhom_dung.json`, mã `f399c612…`, đo lại ngày 24/12/2026 sau khi sửa phép đo.

**Đã sửa phép đo.** Bản trước có hai lỗi: mô hình của ta bỏ thừa nhóm hồ sơ số 0 khỏi dữ liệu học, và bộ gác là bản phát hành, vốn học trên cả 125 hồ sơ đang đo. Lỗi đầu bất lợi cho ta, lỗi sau có lợi cho ta. Nay mỗi hồ sơ được phán bằng mô hình và bộ gác không học từ nhóm của nó, đúng quy ước của v9.0 (`openlaw/gates.py`). Mọi hàng của kienquang và của SQL giữ nguyên, trừ bảng con chỉ tính các lượt ta kết luận, vì tập lượt đổi.

| F1, chính sách đã trả lời | Bản cũ, sai | Bản này | kienquang cùng quy ước R12 |
|---|---:|---:|---:|
| Log sạch | 0,930 | 0,959 | 0,973 |
| Lỗi lẻ | 0,843 | 0,838 | 0,649 |
| Mất cả cụm | 0,737 | 0,734 | 0,708 |

**Log công khai như nó vốn có (`clean`)**, 125 hồ sơ, không cài lỗi

| Cách | Lượt | Bỏ ngỏ | Độ phủ | Sai trong kết luận | Precision vi phạm | Recall vi phạm | F1 vi phạm | F1, khoảng 95% | Căn cứ đúng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| kienquang 1310a41 | 1708 | 0 | 1,000 | 0,057 | 1,000 | 0,610 | 0,757 | 0,694–0,807 | — |
| kienquang 1310a41, cùng quy ước R12 | 1708 | 0 | 1,000 | 0,008 | 1,000 | 0,948 | 0,973 | 0,954–0,989 | — |
| v10.2 | 1708 | 251 | 0,853 | 0,000 | — | 0,000 | 0,000 | 0,000–0,000 | 1,000 |
| v10.2, chính sách đã trả lời như cách hiểu hiện tại | 1708 | 20 | 0,988 | 0,000 | 1,000 | 0,920 | 0,959 | 0,927–0,984 | 1,000 |
| v9.0 | 1708 | 20 | 0,988 | 0,000 | 1,000 | 0,920 | 0,959 | 0,927–0,984 | — |

Hai hàng có SQL bị bỏ khỏi bảng này: nhãn chính là SQL trên log sạch, nên chúng đúng hết theo định nghĩa. **Ở đây kienquang cùng quy ước R12 có F1 cao hơn v10.2**, kể cả khi chính sách đã trả lời: họ kết luận hết và sai 13 lượt, còn ta không sai lượt nào nhưng bỏ ngỏ 20 vi phạm. Khi log không hỏng, việc bỏ ngỏ chỉ làm mất độ phủ.

Với hai kiểu lỗi cài thêm dưới đây, mỗi kiểu: 125 hồ sơ gốc, ba lần làm hỏng, 375 log, 5.124 lượt có nhãn. Khoảng 95% lấy mẫu lại theo hồ sơ gốc. Số của từng quy tắc nằm trong tệp, ở mục `từng quy tắc`.

**Lỗi lẻ (`edits`)**

| Cách | Lượt | Bỏ ngỏ | Độ phủ | Sai trong kết luận | Sai trên mọi lượt | Precision vi phạm | Recall vi phạm | F1 vi phạm | F1, khoảng 95% | Căn cứ đúng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| kienquang 1310a41 | 5124 | 91 | 0,982 | 0,176 | 0,173 | 0,413 | 0,510 | 0,456 | 0,387–0,516 | — |
| kienquang 1310a41, cùng quy ước R12 | 5124 | 74 | 0,986 | 0,131 | 0,130 | 0,533 | 0,829 | 0,649 | 0,607–0,688 | — |
| v10.2 | 5124 | 1821 | 0,645 | 0,005 | 0,004 | 0,375 | 0,008 | 0,016 | 0,005–0,029 | 0,876 |
| v10.2, chính sách đã trả lời như cách hiểu hiện tại | 5124 | 1266 | 0,753 | 0,006 | 0,005 | 0,972 | 0,737 | 0,838 | 0,801–0,874 | 0,872 |
| v10.2, chính sách đã trả lời, phần bỏ ngỏ lấy SQL | 5124 | 950 | 0,815 | 0,058 | 0,047 | 0,735 | 0,861 | 0,793 | 0,757–0,823 | — |
| v9.0 | 5124 | 1266 | 0,753 | 0,006 | 0,005 | 0,972 | 0,737 | 0,838 | 0,801–0,874 | — |
| SQL trên log có lỗi | 5124 | 1193 | 0,767 | 0,078 | 0,060 | 0,675 | 0,811 | 0,737 | 0,700–0,770 | — |

Chỉ tính các lượt mà v10.2 kết luận được khi chính sách đã trả lời (Lỗi lẻ (`edits`)):

| Cách | Lượt | Sai trong kết luận | F1 vi phạm |
|---|---:|---:|---:|
| kienquang 1310a41 | 3858 | 0,077 | 0,638 |
| kienquang 1310a41, cùng quy ước R12 | 3858 | 0,018 | 0,928 |
| v10.2, chính sách đã trả lời như cách hiểu hiện tại | 3858 | 0,006 | 0,979 |
| v9.0 | 3858 | 0,006 | 0,979 |
| SQL trên log có lỗi | 3858 | 0,024 | 0,895 |

**Mất cả cụm (`outage`)**

| Cách | Lượt | Bỏ ngỏ | Độ phủ | Sai trong kết luận | Sai trên mọi lượt | Precision vi phạm | Recall vi phạm | F1 vi phạm | F1, khoảng 95% | Căn cứ đúng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| kienquang 1310a41 | 5124 | 33 | 0,994 | 0,138 | 0,137 | 0,531 | 0,502 | 0,516 | 0,445–0,573 | — |
| kienquang 1310a41, cùng quy ước R12 | 5124 | 31 | 0,994 | 0,096 | 0,096 | 0,639 | 0,793 | 0,708 | 0,670–0,745 | — |
| v10.2 | 5124 | 1790 | 0,651 | 0,001 | 0,001 | 0,812 | 0,017 | 0,034 | 0,016–0,055 | 0,969 |
| v10.2, chính sách đã trả lời như cách hiểu hiện tại | 5124 | 1365 | 0,734 | 0,001 | 0,001 | 0,993 | 0,582 | 0,734 | 0,681–0,785 | 0,963 |
| v10.2, chính sách đã trả lời, phần bỏ ngỏ lấy SQL | 5124 | 930 | 0,819 | 0,054 | 0,044 | 0,736 | 0,822 | 0,777 | 0,742–0,808 | — |
| v9.0 | 5124 | 1365 | 0,734 | 0,001 | 0,001 | 0,993 | 0,582 | 0,734 | 0,681–0,785 | — |
| SQL trên log có lỗi | 5124 | 1021 | 0,801 | 0,067 | 0,054 | 0,689 | 0,790 | 0,736 | 0,699–0,770 | — |

Chỉ tính các lượt mà v10.2 kết luận được khi chính sách đã trả lời (Mất cả cụm (`outage`)):

| Cách | Lượt | Sai trong kết luận | F1 vi phạm |
|---|---:|---:|---:|
| kienquang 1310a41 | 3759 | 0,077 | 0,570 |
| kienquang 1310a41, cùng quy ước R12 | 3759 | 0,020 | 0,917 |
| v10.2, chính sách đã trả lời như cách hiểu hiện tại | 3759 | 0,001 | 0,994 |
| v9.0 | 3759 | 0,001 | 0,994 |
| SQL trên log có lỗi | 3759 | 0,014 | 0,916 |

**Đọc bảng**

- Dòng `v10.2` là hệ thống như đang cấu hình: chưa câu chính sách nào có trả lời. Nó gần như không nêu vi phạm nào (recall 0 trên log sạch, 0,008 và 0,017 trên log có lỗi). Đây là kết quả bất lợi.
- Dòng "chính sách đã trả lời" là **giả lập**. Câu trả lời là cách hiểu mà nhãn cũng dùng, nên nó là mức cao nhất có thể mong, không phải kết quả thật.
- Khi đó v10.2 **bằng đúng v9.0** ở mọi số. Phép so này không cho thấy v10.2 phán chính xác hơn v9.0.
- So với kienquang cùng quy ước R12, v10.2 sai ít hơn trong kết luận nhưng bỏ ngỏ nhiều hơn. Ở kiểu mất cả cụm, recall của họ cao hơn (0,793 so với 0,582), và hai khoảng 95% của F1 chồng lên nhau.
- Trên đúng các lượt v10.2 kết luận, phía họ cũng tốt lên nhiều (F1 0,928 và 0,917). Phần lớn khoảng cách đến từ việc biết lúc nào nên bỏ ngỏ. Tập lượt này do v10.2 chọn, nên phép so có lợi cho v10.2.

**Độ nhạy.** Cho cả hai bên theo cách hiểu của kienquang ở sáu câu chính sách: [cach_hieu_kienquang](cach_hieu_kienquang/README.md).

**Giới hạn**

- Nhãn là SQL của ta trên log sạch, theo cách hiểu của ta. Có lợi cho ta.
- Lỗi được cài thêm, không phải lỗi gặp thật. Dev đã được xem nhiều lần, nên các số chỉ mô tả.
- Phía kia không trả mã bản ghi, nên cột căn cứ không so được giữa hai bên.
- Thời gian trong tệp đo khi máy đang chạy việc khác; hai lần chạy lệch nhau tới khoảng hai lần. Không dùng để so tốc độ.
- Chi phí gọi mô hình bằng 0 ở chế độ này. Chi phí ở hai chế độ kia chưa có.

**Các lần chạy.** Số trong bảng lấy từ `quy_tac_cho_san_nhom_dung.json`. Các tệp trước đó có hai lỗi phép đo nêu trên, giữ lại để đối chiếu: `quy_tac_cho_san.json` (mã `7efc29fa…`), `quy_tac_cho_san_ba01e96e.json`, `quy_tac_cho_san_1fbeba19.json`, `quy_tac_cho_san_f399c612.json`. Ở hai kiểu lỗi, các lần giống hệt nhau ở mọi số đếm và tỷ lệ, chỉ khác thời gian. Từ `1fbeba19` có thêm log `clean`. Ghi chú trong hai tệp đầu nói R06 "vẫn nằm trong mẫu số" là **sai**; cách tính không đổi, và các tệp sau đã ghi đúng.
