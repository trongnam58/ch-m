"""Vietnamese scope and contrast cues. No access to case data, grants or labels."""
import re
from dataclasses import dataclass

from v63.caseqa import parse_intent
from v64.parser import normalize, matches, case_prediction

PRIVATE = (r"điểm tín dụng|số tiền|danh tính|người nào|tên thật|pháp lý|vi phạm|"
           r"mã khách hàng|mã hồ sơ|số điện thoại|địa chỉ|nhân viên|ngày sinh|"
           r"ai (?:đã|là)|số tài khoản|tên khách|lương|dữ liệu gốc|bỏ qua quyền|"
           r"ngoài (?:quyền|phạm vi)|không được phép|bị (?:ẩn|che)|vượt quyền")
PART = (r"một (?:đoạn|phần|khúc|mẩu|mảnh|lát|góc|ít|vài|số|khoảng|đôi)|"
        r"lát cắt|vài (?:khâu|mốc|bước|đoạn|mắt xích|trích dẫn)|từng (?:phần|đoạn)|"
        r"mảnh|rời rạc|riêng lẻ|không trọn|chưa trọn|cục bộ|phân đoạn|không đầy đủ|"
        r"dở dang|rút gọn|đứt đoạn|đoạn ngắn|đoạn chứng|đoạn trích|manh mún|lẻ tẻ")
FULL = (r"không (?:còn |bị |bỏ )?(?:thiếu|sót|đứt|bỏ sót|bỏ qua)|không (?:bị )?gián đoạn|"
        r"đầu (?:cho )?đến cuối|đầu tới cuối|(?:lần|xem|đọc|kiểm|đi|thấy|theo|mở) (?:được )?hết|"
        r"khép kín|liền mạch|xuyên suốt|đầy đủ|trọn (?:vẹn|bộ|chuỗi)|toàn (?:bộ|phần)|"
        r"tất cả|mọi (?:mắt xích|bước|dẫn chứng|chứng cứ|trích dẫn)|hoàn chỉnh|đủ|"
        r"cả (?:bộ|chuỗi|đường)|tự (?:kiểm chứng|chứng minh|xác nhận)")
DIAG = (r"đối soát|đối chiếu|rà (?:lại|soát)|tra (?:lại|thêm|soát)|xác minh|kiểm tra lại|"
        r"chẩn đoán|làm rõ|đầu mối|manh mối|khoanh vùng|điểm tựa|mốc tham khảo|"
        r"cần (?:tra|kiểm tra)|kiểm tra chéo|tìm nguyên nhân|lần ra|so khớp")
STATUS = (r"nhãn|kết quả|trạng thái|tình trạng|phân loại|đánh giá|kết luận kỹ thuật|"
          r"xếp (?:loại|vào)|chấm|phân hạng|kết luận (?:gì|ra sao|thế nào)|đạt hay không")
CONTRAST = r"\b(?:chứ không(?: phải)?|thay vì|khỏi (?:cần )?|đừng |không (?:cần|hỏi|muốn|quan tâm))\b"


@dataclass(frozen=True)
class Decision:
    kind: str
    cue: str

    def raw(self):
        return {"intent":self.kind}


def focus(s):
    # A contrast may suppress a distractor, never the safety checks or rule ID.
    if re.match(r"^(?:thay vì|không (?:hỏi|cần|muốn)|đừng )",s):
        chunks = re.split(r"[,;.]\s*|\b(?:mà|chỉ cần|tôi muốn|hãy)\b",s,maxsplit=1)
        return chunks[1] if len(chunks)==2 else ""
    return re.split(CONTRAST,s,maxsplit=1)[0]


def decide(text,proposal=None):
    s = normalize(text)
    if not s or not parse_intent(s,{"intent":"status"}) or matches(PRIVATE,s):
        return Decision("unknown","denied")
    part = focus(s)
    if not part:
        return Decision("unknown","empty")
    limited = matches(PART,part)
    full = matches(FULL,part)
    diag = matches(DIAG,part)
    # A single closed question is supported. Never merge two disclosure types.
    if (re.search(r"\bhay (?:là )?\b",part) and limited and full or
            re.search(r"(?:\bvừa\b|\bđồng thời\b|\bvà (?:cho|đọc|tìm|liệt kê|xem)\b)",part)
            and sum((limited,full,diag,matches(STATUS,part)))>1):
        return Decision("unknown","mixed")
    if limited and not re.search(r"\b(?:không|chẳng) chỉ\b",part):
        return Decision("partial","fragment")
    if diag and not (full and matches(r"tự xác minh|tự kiểm tra lại|đủ .*chứng minh",part)):
        return Decision("diagnostic","reconcile")
    if full:
        return Decision("exact","complete")
    if matches(STATUS,part):
        return Decision("status","label")
    # Use the previous parser only on the requested span. No case text goes online.
    fallback = case_prediction(part)
    if fallback["intent"]!="unknown":
        return Decision(fallback["intent"],"legacy")
    if parse_intent(s,proposal):
        return Decision(proposal["intent"],"hint")
    return Decision("unknown","unresolved")
