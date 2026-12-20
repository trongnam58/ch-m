"""Show the actual recorded plan, LLM proposal and symbolic evaluation locally."""
import argparse
import json
from pathlib import Path

from .engine import Plan,fetch,questions,resolve
from .policy import decode_reader,present
from .report import DEST


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dest",type=Path,default=DEST)
    parser.add_argument("--question",default="T13")
    args = parser.parse_args()
    qid = args.question.upper()
    texts = questions() | questions("blind.txt")
    if qid not in texts:
        parser.error("Expected N01-N48 or T01-T24")
    text = texts[qid]
    plans = json.loads((args.dest/"plans.json").read_bytes())["plans"]
    proposed = json.loads((args.dest/"reader.json").read_bytes())["entries"]["graph"]
    plan = plans[qid]
    model = decode_reader(text,plan,"graph",proposed[qid])
    proof,action = resolve(text,plan,model)
    print(qid,text)
    print("Biểu thức dự đoán",plan)
    print("Các dòng được lấy",", ".join(fetch(text,Plan.parse(text,plan))))
    print("Câu trả lời ban đầu",present(model))
    print("Trạng thái",action)
    for source,operator,targets in proof.trace:
        print("  ",source,operator,"→",", ".join(targets) or "∅")
    print("Kết quả v6.3",present(proof))


if __name__=="__main__":
    main()
