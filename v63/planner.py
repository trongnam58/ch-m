"""Second parser. Separate unary and binary signatures, with Vietnamese operator names."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys

from v5.graph import key
from v60.language import MODEL
from v60.run import write
from v61.language import request
from .engine import HERE,OUT,questions,roots,digest
from .live import schema

CHOICES = {"khai_niem":"M","dich_dan_chieu":"R",
           "khai_niem_noi_duoc_dan":"RM","dan_chieu_tiep":"RR"}
CONNECT = {"chung":"both","mot_tru_hai":"minus","hai_tru_mot":"reverse"}
FORMS = {"liet_ke":"list","dem":"count","ngoai_pham_vi":"unknown"}
MESSAGE = """Bạn là bộ phân tích tiếng Việt cho danh mục chính sách. Với từng câu, dịch
yêu cầu thành phép toán, KHÔNG tự tra cứu. Không cần biết đáp án hoặc nội dung điều luật.
Mỗi vị trí là một khoản, một điều, hoặc quy tắc Rxx đại diện cho khoản chính, theo thứ tự
xuất hiện. Chọn riêng phép lấy tập cho từng vị trí. 'khai_niem' lấy thuật ngữ tại đó,
'dich_dan_chieu' lấy các đích được viện dẫn trực tiếp kể cả phụ lục,
'khai_niem_noi_duoc_dan' lấy thuật ngữ của các nơi mà vị trí ấy dẫn tới,
'dan_chieu_tiep' lấy đích của dẫn chiếu nối tiếp hai lần. Chỉ chọn phép nhiều bước nếu
câu yêu cầu đọc tiếp ở nơi khác. Khi có hai vị trí, 'chung' là giao, 'mot_tru_hai' lấy
tập thứ nhất loại đi phần chung, 'hai_tru_mot' lấy tập thứ hai loại phần chung.
Chọn 'dem' cho số lượng, 'liet_ke' cho danh sách dù có thể rỗng. Với ngày, danh tính,
thống kê thực tế, phán quyết hay thông tin ngoài bốn phép lấy tập thì chỉ dùng
'ngoai_pham_vi' cho trường ket_qua, các trường khác chọn giá trị bất kỳ.
Trả về items theo mã. Xử lý độc lập từng câu."""


def prepare(texts):
    counts = {len(roots(t)) for t in texts.values()}
    if len(counts)!=1 or not counts<={1,2}:
        raise ValueError("Need one arity per batch")
    fields = {"vi_tri_mot":CHOICES}
    if 2 in counts:
        fields.update(vi_tri_hai=CHOICES,so_sanh=CONNECT)
    fields["ket_qua"] = FORMS
    info = {i:{"cau":t,"vi_tri":roots(t)} for i,t in texts.items()}
    return [dict(role="system",content=MESSAGE),
            dict(role="user",content=json.dumps(info,ensure_ascii=False))],schema(texts,fields)


def decode(text,obj):
    arity = len(roots(text))
    names = {"vi_tri_mot","ket_qua"}
    if arity==2:
        names.update(("vi_tri_hai","so_sanh"))
    if type(obj)!=dict or set(obj)!=names:
        return {}
    try:
        f = FORMS[obj["ket_qua"]]
        if f=="unknown":
            return dict(left="-",right="-",join="take",form=f)
        return dict(left=CHOICES[obj["vi_tri_mot"]],
                    right=CHOICES[obj["vi_tri_hai"]] if arity==2 else "-",
                    join=CONNECT[obj["so_sanh"]] if arity==2 else "take",form=f)
    except (KeyError,TypeError):
        return {}


def batches(texts):
    # Shuffle without looking at answers. Reassign opaque IDs in each batch.
    for n in (1,2):
        subset = sorted((i for i,t in texts.items() if len(roots(t))==n),
                        key=lambda i:key("semantic-v2",texts[i]))
        for j in range(0,len(subset),6):
            yield {f"u{ix}":i for ix,i in enumerate(subset[j:j+6])}


def parse_public(client,token,text):
    """Send only an already reviewed public policy question, never a case request."""
    if not roots(text):
        return {}
    msg,fmt = prepare({"u0":text})
    obj,_ = request(client,token,msg,fmt)
    return decode(text,obj.get("u0")) if isinstance(obj,dict) else {}


def run(home,client=None,token=None):
    folder = home/"planner"
    folder.mkdir(parents=True,exist_ok=True)
    saved = {"code":{n:digest(HERE/n) for n in ("planner.py","vi.txt","blind.txt","engine.py")},
             "calls":[],"plans":{},"model":MODEL}
    for topic in ("blind","vi"):
        texts = questions(topic+".txt")
        for j,ids in enumerate(batches(texts)):
            batch = {k:texts[q] for k,q in ids.items()}
            messages,fmt = prepare(batch)
            pin = key(MODEL,messages,fmt)
            path = folder/f"{topic}_{j}.json"
            if not path.exists():
                if client is None:
                    raise ValueError("Incomplete cache")
                obj,usage = request(client,token,messages,fmt)
                if type(obj)!=dict or set(obj)!=set(ids):
                    obj = {}
                plans = {q:decode(batch[k],obj.get(k)) for k,q in ids.items()}
                write(path,dict(pin=pin,usage=usage,plans=plans))
            record = json.loads(path.read_bytes())
            if record["pin"]!=pin or set(ids.values())!=set(record["plans"]):
                raise ValueError("Stale cache")
            saved["calls"].append(dict(pin=pin,topic=topic,batch=j,**record["usage"]))
            saved["plans"].update(record["plans"])
            print(topic,j,len(ids),flush=True)
    path = folder/"plans.json"
    if not path.exists():
        write(path,saved)
    elif json.loads(path.read_bytes())!=saved:
        raise ValueError("Inconsistent plans")
    return saved


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--interactive",action="store_true")
    p.add_argument("--offline",action="store_true")
    args = p.parse_args()
    if args.offline:
        run(args.out)
    else:
        import httpx
        if args.interactive:
            if not sys.stdin.isatty():
                raise ValueError("Interactive terminal required")
            token = getpass.getpass("Cerebras key (hidden): ").strip()
        else:
            token = os.environ.get("CEREBRAS_API_KEY","").strip()
        if not token:
            raise ValueError("CEREBRAS_API_KEY or --interactive required")
        with httpx.Client(timeout=65,follow_redirects=False) as client:
            run(args.out,client,token)
