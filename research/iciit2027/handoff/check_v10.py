"""Check the handoff ledger, without executing commands or judging scientific results."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BOARD = HERE / "NGHIEM_THU_V10.md"
CODE = tuple(f"V{i:02}" for i in range(1, 11)) + ("G01",)
ALL = CODE + ("E08", "E10K", "E10H")
STATES = ("OPEN", "DOING", "BLOCKED", "READY", "VERIFIED")


def read_board(text, root):
    states = {}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        task = cells[0]
        if task == "ID" or set(task) == {"-"}:
            continue
        if len(cells) != 7 or task not in ALL or task in states:
            raise ValueError(f"Dòng sai, trùng hoặc ID lạ: {line}")
        _, state, version, proof, command, result, review = cells
        if state not in STATES:
            raise ValueError(f"{task} có trạng thái lạ: {state}")
        required = []
        if state == "BLOCKED":
            required.append(result)
        if state in ("READY", "VERIFIED"):
            required.extend([version, proof, command, result])
            path = (root / proof).resolve()
            if Path(proof).is_absolute() or not path.is_relative_to(root) or not path.is_file() or not path.stat().st_size:
                raise ValueError(f"{task} cần tệp bằng chứng có nội dung trong repo: {proof}")
        if state == "VERIFIED":
            required.append(review)
        if any(v.lower() in ("", "-", "?", "todo", "tbd") for v in required):
            raise ValueError(f"{task} thiếu thông tin cho trạng thái {state}")
        states[task] = state
    missing = [task for task in ALL if task not in states]
    if missing:
        raise ValueError("Thiếu dòng " + ", ".join(missing))
    return states


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("code", "all"), default="code")
    tasks = ALL if parser.parse_args().scope == "all" else CODE
    try:
        states = read_board(BOARD.read_text(encoding="utf-8-sig"), ROOT)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    for state in STATES:
        group = [t for t in tasks if states[t] == state]
        if group:
            print(state, len(group), ", ".join(group))
    pending = any(states[t] != "VERIFIED" for t in tasks)
    print("Còn mục chưa kiểm lại." if pending else "Đủ xác nhận trong bảng. Cần đọc bằng chứng để kết luận.")
    return int(pending)


if __name__ == "__main__":
    sys.exit(main())
