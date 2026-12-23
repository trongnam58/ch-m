# Nối sự kiện trong luật với hoạt động trong nhật ký: người có thống nhất với nhau và với LLM không?

Bước dễ sai nhất khi đưa luật vào nhật ký là nói "ký hợp đồng" ứng với hoạt động nào. Phép đo này nhờ hai người độc lập làm việc đó trên 36 sự kiện chép nguyên văn từ 20 khoản của Chỉ thị 2008/48/EC, rồi so với LLM.

**Tình trạng 23-12-2026:** không có người làm phiếu. Mối nối được chốt từ câu trả lời của các mô hình, KG viết tay và KG do module soạn; xem [bản chốt](CHOT-NOI-SU-KIEN.md). Phần dưới là quy trình dành cho người, dùng khi tìm được. Không đưa câu trả lời của AI vào bước 4 như của người: chương trình từ chối hai file trùng nhau và file của LLM ở bước 2, nhưng không nhận ra được câu trả lời của AI khác.

**Nói được:** các mối nối khớp tới đâu với lời mô tả quy trình mà ban tổ chức BPIC2017 đã công bố. **Không nói được:** mối nối đúng về mặt pháp lý, vì người làm phiếu không phải luật sư.

## Làm theo thứ tự

```powershell
$py = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe"; $env:OPENBLAS_NUM_THREADS = "1"
& $py -X utf8 -B -m research.linking.form                      # 1. tạo phiếu, offline
& $py -X utf8 -B -m research.linking.llm --confirm-external    # 2. LLM làm cùng bài, tối đa 40 lượt gọi, khoảng 9 phút
# 3. gửi results/loan/linking/Phieu-noi-su-kien.html cho hai người, nhận lại hai file JSON
& $py -X utf8 -B -m research.linking.score nguoi-1.json nguoi-2.json   # 4. chấm, offline
```

Chạy bước 2 trước khi xem câu trả lời của người. LLM làm hai lần: chỉ thấy tên hoạt động, và thấy cả lời giải thích của ban tổ chức. So hai lần đó cho biết lời giải thích có giúp không.

## Chọn người

- Hai người, chưa làm dự án này và chưa đọc bộ quy tắc. Không cần học luật. Mỗi người mất khoảng 45–60 phút.
- Không trao đổi với nhau, không hỏi AI. Không ghi tên vào file.
- Không sửa câu trả lời sau khi đã thấy kết quả của người kia.

## Đọc kết quả

- **Kappa có hay không có dấu vết**: hai người có đồng ý rằng sự kiện này để lại dấu vết trong nhật ký không. Với 36 sự kiện, khoảng tin cậy rộng cỡ ±0,2–0,3.
- **Kappa từng ô**: đồng ý trên từng cặp sự kiện và hoạt động.
- Nếu hai người chỉ đồng ý ở mức thấp thì đó cũng là kết quả: việc nối không có một đáp án, và phải giữ nhiều cách hiểu.

Lời giải thích lấy từ [bản lưu của diễn đàn BPIC2017](https://web.archive.org/web/2018/http://www.win.tue.nl/promforum/discussion/764/activity-explanation). Ban tổ chức không giải thích các hoạt động `O_` sau khi tạo; phiếu ghi rõ điều đó. Bản dịch tiếng Việt là của dự án.
