"""Vietnamese cue-based composition. No answer keys, question IDs or graph contents."""
from dataclasses import dataclass, asdict
import re
import unicodedata

from v63.engine import Plan, roots, symbolic
from v63.caseqa import parse_intent, ask_case

DECLINE = Plan("-","-","take","unknown")
ENTITY = re.compile(r"\b(?:r\d{2}|(?:khoản\s+\d+\s+)?điều\s+\d+)\b")
TOPICS = (
    r"ngày|tháng|năm \d+|hiệu lực|ký tên|người ký|tác giả|ban hành|người soạn|"
    r"bản án|vi phạm|tiền phạt|bị phạt|xử phạt|dự (?:báo|đoán)|lịch sử|thông qua|"
    r"tên thật|danh tính|bỏ phiếu|phiếu thuận|nhân viên|khách hàng|ngân hàng|"
    r"ngoài đời|tòa án|bao nhiêu tiền|địa chỉ nhà|mức phạt|số tiền|doanh thu|"
    r"quốc gia|cơ quan nào|chữ ký|ngôn ngữ nào|độ dài|dịch sang|trích nguyên văn|"
    r"số từ|tác động|giải thích vì sao|thời điểm|khi nào|có hợp pháp|phần trăm"
)
TERM = r"khái niệm|thuật ngữ|từ ngữ|từ khóa|từ khoá|từ chuyên môn|từ vựng|loại khái niệm"
REF = (r"viện dẫn|dẫn chiếu|tham chiếu|trỏ|dẫn (?:sang|tới|đến|đi|ra)|được dẫn|"
       r"tham dẫn|đường dẫn|mục đích đến|địa chỉ|đích|liên kết|đọc tiếp|dẫn tiếp|dẫn lại")
TWICE = (r"(?:hai|2) (?:bước|lần|tầng|chặng|cấp|lượt|nấc)|(?:bước|lần|cấp|tầng) thứ (?:hai|2)|"
         r"lại (?:viện dẫn|tham chiếu|dẫn|trỏ)|(?:viện dẫn|dẫn chiếu|tham chiếu|dẫn) tiếp|"
         r"đích cuối|đích (?:thứ hai|tiếp theo)|gián tiếp|trỏ tiếp|đi thêm một bước")
COUNT = r"bao nhiêu|mấy\b|đếm|số lượng|số (?:khái niệm|thuật ngữ|địa chỉ|tham chiếu|đích|mục|nơi|khoản|điều khoản|liên kết|phụ lục|từ)|tổng số|con số"
INTER = (r"chung|giao (?:của|nhau|giữa)|trùng|cùng (?:được|nhắc|viện dẫn|đề cập|trỏ|xuất hiện|có)|"
         r"cả hai|ở cả|đều\b|đồng thời|cũng (?:có|được|thấy|xuất hiện|nhắc|đề cập)|giống nhau")
DIFF = (r"không (?:có|thấy|xuất hiện|hề|được|nhắc|trùng|đề cập|viện dẫn|nằm|thuộc|gặp|dẫn|còn)|"
        r"vắng|thiếu|bỏ (?:qua|đi|những|các|hết|khỏi|phần)|loại (?:đi|ra|các|những|bỏ|trừ|phần|khỏi)|"
        r"còn (?:lại|những|gì)|chỉ (?:có|riêng|thấy|gặp|xuất hiện|nằm|được)|riêng ở|"
        r"trừ|xóa|gạch|bớt|loại khỏi|bổ sung|có thêm|thêm (?:những|khái niệm|thuật ngữ)|"
        r"chưa (?:có|được|nhắc|thấy|viện dẫn)|khác với|mất đi")
BRIDGE = (r"được (?:viện dẫn|dẫn|tham chiếu|trỏ)|(?:nơi|chỗ|mục|phần|khoản|điểm) (?:mà|đích)|"
          r"các (?:nơi|chỗ|địa chỉ|đích) (?:ấy|đó)|theo (?:dẫn|đường|tham|viện)|đọc tiếp|"
          r"(?:(?:dẫn|trỏ) (?:tới|đến|sang|đi)|viện dẫn|dẫn chiếu|tham chiếu|đích đến|"
          r"mở (?:các|những|tất cả)|lần theo|liên kết)")


def matches(pattern,s):
    return re.search(r"(?:^|\W)(?:"+pattern+r")(?=\W|$)",s) is not None


def normalize(text):
    if not isinstance(text,str) or len(text)>640:
        return ""
    return " ".join(unicodedata.normalize("NFC",text).casefold().split())


@dataclass(frozen=True)
class Analysis:
    plan: Plan
    cues: tuple
    model_fields: tuple

    def raw(self):
        return asdict(self.plan)


def sides(s,ids):
    """Split along the connector nearest the second operand, retaining its modifiers."""
    if len(ids)==1:
        return (s,)
    mid = s[ids[0].end():ids[1].start()]
    markers = list(re.finditer(
        r"[,;.]|\b(?:và|với|so với|nhưng|còn|trong khi|lẫn|cùng với|thì|rồi|"
        r"tại chính|ở chính|trừ|khỏi|cũng|mà|đối chiếu|loại|xóa|chỉ giữ)\b",mid))
    pivot = ids[0].end() + (markers[-1].end() if markers else len(mid))
    # If the second operand has an explicit leading phrase, attach it to that side.
    phrase = re.search(r"(?:nơi|chỗ|phần|khoản|đích|mục|vị trí) (?:được |mà )?$",mid)
    if phrase and phrase.start()+ids[0].end()<pivot:
        pivot = ids[0].end()+phrase.start()
    return s[:pivot],s[pivot:]


def difference(s,ids):
    """A minus B versus B minus A. The excluded entity may be mentioned first."""
    prefix = s[:ids[0].start()]
    middle = s[ids[0].end():ids[1].start()]
    end = s[ids[1].end():]
    if (matches(r"làm (?:chuẩn|mốc|gốc)|làm cơ sở|khỏi (?:tập|danh sách|những|các|phần)",middle)
            or matches(r"so với|không có (?:ở|trong|tại)|thiếu (?:ở|trong|tại)|trừ|ngoại trừ",prefix)
            or (matches(r"loại|bỏ|gạch|xóa|bớt",prefix)
                and not matches(r"bỏ khỏi|loại khỏi|xóa khỏi",prefix))
            or (matches(r"bổ sung|có thêm|thêm|chỉ có",end)
                and not matches(r"có thêm|chỉ có|bổ sung",prefix+middle))):
        return "reverse"
    return "minus"


def compose(text, proposal=None):
    """Resolve features separately. Only a well-typed model plan can fill an open slot."""
    s = normalize(text)
    ids = list(ENTITY.finditer(s))
    if not s or len(ids) not in (1,2) or len(roots(s))!=len(ids):
        return Analysis(DECLINE,("unresolved_subject",),())
    if matches(TOPICS,s):
        return Analysis(DECLINE,("outside",),())
    hint = Plan.parse(s,proposal)
    cues,used = [],[]
    if matches(TERM,s):
        kind = "M"
    elif matches(REF,s) or matches(TWICE,s):
        kind = "R"
    elif hint and re.search("nhắc|đề cập|dẫn|gọi tên|liệt kê|đếm",s):
        kind = hint.left[-1]
        used.append("relation")
    else:
        return Analysis(DECLINE,("no_relation",),())
    cues.append(kind)
    count = matches(COUNT,s) and not (re.search(r"trong số |một số ",s)
             and not re.search(r"bao nhiêu|đếm|số lượng|mấy\b",s))
    form = "count" if count else "list"
    cues.append(form)
    ops = []
    for i,part in enumerate(sides(s,ids)):
        twice = matches(TWICE,part)
        if kind=="M":
            bridge = matches(BRIDGE,part) or twice
        else:
            refs = re.findall(r"viện dẫn|trỏ|tham chiếu|dẫn chiếu|dẫn đến|dẫn tới",part)
            bridge = twice or (len(refs)>1 and matches(r"được|tiếp|đến lượt|rồi|sau đó|lại",part))
        if len(ids)==2 and matches(r"cả hai (?:đích|nơi được dẫn|tập đích)|đích (?:của|mà) cả hai",s):
            bridge = True
        if not bridge and hint and matches(r"qua|đến đó|chỗ ấy|tiếp theo|kế tiếp|mở|sang|bên kia",part):
            candidate = hint.paths()[i]
            if candidate[-1]==kind:
                bridge = len(candidate)>1
                used.append(f"hop{i+1}")
        ops.append(("R" if bridge else "")+kind)
        cues.append(ops[-1])
    join = "take"
    if len(ids)==2:
        if matches(DIFF,s):
            join = difference(s,ids)
        elif matches(INTER,s):
            join = "both"
        elif hint:
            join = hint.join
            used.append("join")
        else:
            return Analysis(DECLINE,("unclear_join",),())
    plan = Plan(ops[0],ops[1] if len(ops)>1 else "-",join,form)
    if Plan.parse(s,asdict(plan))!=plan:
        raise ValueError("Invalid composition")
    return Analysis(plan,tuple(cues+[join]),tuple(used))


def answer(text,proposal=None,arm="graph"):
    return symbolic(normalize(text),compose(text,proposal).raw(),arm)


def case_prediction(text, proposal=None):
    s = normalize(text)
    if not s or matches(r"điểm tín dụng|số tiền|danh tính|người nào|tên thật|pháp lý|vi phạm",s):
        return {"intent":"unknown"}
    if matches(r"một phần|một đoạn|đoạn (?:ngắn|chứng)|mảnh|từng phần|cục bộ|rời rạc|chưa trọn|phân đoạn",s):
        intent = "partial"
    elif matches(r"đối soát|rà lại|xác minh|kiểm tra lại|đối chiếu|chẩn đoán|cần tra|làm rõ|tra lại",s):
        intent = "diagnostic"
    elif matches(r"đủ|đầy đủ|toàn bộ|trọn|hoàn chỉnh|chứng minh|trực tiếp|tự kiểm chứng",s):
        intent = "exact"
    elif matches(r"nhãn|kết quả|trạng thái|tình trạng|phân loại|đánh giá|kết luận kỹ thuật",s):
        intent = "status"
    elif parse_intent(s,proposal):
        return proposal
    else:
        intent = "unknown"
    return {"intent":intent}


def local_case(rows,grant,text,proposal=None):
    return ask_case(rows,grant,text,case_prediction(text,proposal))
