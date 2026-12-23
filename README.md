# Kiểm tra tuân thủ hồ sơ vay bằng Knowledge Graph và AI nơ-ron–ký hiệu

Hệ thống kiểm 22 quy tắc kiểm soát nội bộ, có dẫn chiếu tới Chỉ thị 2008/48/EC, trên nhật ký sự kiện **BPIC 2017**. Nó chỉ trả lời từ phần hồ sơ mà người hỏi được xem, chịu được một số kiểu lỗi nhật ký, và nói rõ khi chưa đủ căn cứ. Nó vẫn có lúc sai: 1,17% kết luận ở lỗi F1–F9 trên D4, tính trên tám quy tắc có vi phạm. Đáp án để chấm là kết luận SQL trên log sạch: một chuẩn kỹ thuật, không phải kết luận pháp lý.

Đây là **v9.0**, bản duy nhất trong nhánh này. Cách chạy, kết quả và giới hạn: **[BPIC90.md](BPIC90.md)**. Việc còn lại của chủ dự án: [VIEC-CAN-LAM.md](VIEC-CAN-LAM.md).

## Bắt đầu

Cần Python 3.11 và PowerShell 7.

```powershell
python -m pip install -r requirements-dev.txt
.\Run-Study90.ps1 -Mode Test      # kiểm thử, khoảng 3 phút
.\Run-Study90.ps1 -Mode Dev       # 125 hồ sơ dev, khoảng 9 phút
.\Run-Study90.ps1 -Mode Verify    # đối chiếu kết quả với mã
```

Script dùng Python ở `~/.venvs/nsai-compliance`; thêm `-Python <đường dẫn>` nếu máy bạn khác. Mọi lệnh đều offline, trừ `Live`.

Git không chứa dữ liệu. Chép từ máy đã có, giữ nguyên đường dẫn:

| Tệp | Cần cho |
|---|---|
| `results/loan/qa_v2_dev/dev.parquet` | `Dev`, `lawkg`, một kiểm thử (thiếu thì kiểm thử đó được bỏ qua) |
| `downloads/loan_sources/Kienquang_1310a41/benchmark_items.json` | `External`, bản so sánh |
| `~/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet` | `External`, bản so sánh |

## Trong nhánh này có gì

| Thư mục | Nội dung |
|---|---|
| [v90/](v90) | Phần của v9.0: phục hồi sự kiện mất, báo vi phạm không kèm bằng chứng, quyết định kết luận, dòng lệnh |
| [v90/base/](v90/base) | Lớp v8.9: quyền xem, bộ kiểm, GraphRAG, lời giải thích, hai cửa của LLM, nhật ký truy cập |
| [v90/logic/](v90/logic) | Lớp v8.8: giả định của từng kết luận và các bất biến bác giả định |
| [v90/core/](v90/core) | Phần dùng chung: đồ thị hồ sơ, 22 quy tắc, SQL chuẩn, bộ sinh lỗi F1–F18, cách chọn hồ sơ |
| [lawkg/](lawkg/README.md) | Bản thử: từ sáu khoản luật gốc đến quy tắc trong đồ thị |
| [v10/](v10/README.md) | Đứng cạnh v9.0: tìm điều khoản, soạn ứng viên quy tắc, và chọn việc tiếp theo khi một kiểm tra chưa ngã ngũ |
| [openlaw/](openlaw/README.md) | Phát hiện về quy tắc: vi phạm nào còn đứng vững khi luật được hiểu khác đi. Không gọi thì v9.0 chạy như cũ |
| [research/compare_github/](research/compare_github/README.md) | So với bộ kiểm của kienquang/neuron_symbolic_MDE |
| [research/expert/](research/expert/README.md) | Phiếu cho chuyên gia tín dụng chấm độc lập, và chương trình chấm phiếu |
| [research/queue_without_r06/](research/queue_without_r06/README.md) | Dòng lệnh v9.0 với danh sách "nên kiểm trước" không có R06 |
| [research/rule_audit/](research/rule_audit/README.md) | Từng quy tắc có khớp với khoản luật nó trích không |
| [research/linking/](research/linking/README.md), [research/oblex/](research/oblex/README.md) | Nối sự kiện trong luật với nhật ký; thử phép kiểm của `lawkg` trên dữ liệu do người khác gán nhãn |
| [research/second_check/](research/second_check/README.md) | Viết lại 22 quy tắc lần thứ hai bằng PM4Py để soát nhãn SQL, và các quy ước SQL đang chọn |
| [research/abstaining_sql/](research/abstaining_sql/README.md), [research/sensitivity/](research/sensitivity/README.md) | So với SQL biết từ chối; độ nhạy theo quyền xem |
| [research/wide_split/](research/wide_split/README.md) | Cách tách quy tắc khi đọc lượt diện rộng, ghi trước khi thấy kết quả |
| [research/access_policies/](research/access_policies/README.md) | Kết quả có đổi không khi chính sách quyền chặt hay lỏng hơn |
| [docs/](docs) | Nền tảng [v8.8](docs/nen-tang/V8.8.md) và [v8.9](docs/nen-tang/V8.9.md), [giới hạn dữ liệu](docs/GIOI-HAN-DU-LIEU.md), tài liệu thiết kế |
| [research/iciit2027/](research/iciit2027/README.md), [paper.txt](paper.txt), [paprerRCM/](paprerRCM) | Đề xuất bài báo và tài liệu liên quan |

## Các bản cũ

Bản v1 đến v8.9 không còn trong nhánh này. Chúng nằm nguyên trong lịch sử Git: nhánh `development/v9.0` (commit `23192e3`) là bản đầy đủ cuối cùng, tag `v8.8` và `v8.9` trên GitHub. Xem lại một thư mục cũ mà không đổi nhánh:

```powershell
git worktree add ../ban-cu development/v9.0
```

**D4** đã được mở đúng một lần ngày 23-12-2026; số nằm trong [BPIC90.md](BPIC90.md#kết-quả-d4). Mã của lượt đó ở thư mục `sealed/`, nhánh `development/v9.0`, commit `469bef7`. Không chạy lại.
