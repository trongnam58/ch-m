"""Local demo using one development case, never printing internal identifiers."""
import argparse
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from v60.data import select, logs
from v60.experiment import assignment
from v61.policy import Review
from v61.render import render as previous
from v61.run import INPUT
from .attest import open_session, release, render
from .allocation import simulate_pool
from .service import direct


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs",type=Path,default=INPUT)
    args = parser.parse_args()
    frame,_ = select(args.inputs/"bpic2017_events.parquet",args.inputs/"benchmark_items.json","dev")
    signer = Ed25519PrivateKey.generate()
    for rows in logs(frame):
        r = Review(rows)
        grant = assignment(r.graph)
        base = r.release("R21",grant)
        if "support" not in base:
            continue
        candidate = direct(rows,grant,approved_pool=simulate_pool(r.graph,grant))[-1]
        if candidate["kind"]!="exact":
            continue
        session = open_session(r,grant,"A","R21",authorized=True)
        packet = release(r,"R21",grant,"A",session,signer)
        print("v6.1 · P2", previous(base),sep="\n")
        print("\nv6.2 · Cùng sự kiện, cho phép xác nhận có chữ ký",
              render(packet,r.allowed(grant),grant,"A",session,r.graph.revision,
                     signer.public_key()),sep="\n")
        print("\nv6.2 · Kịch bản phân bổ thay thế, có quyền bổ sung mô phỏng",
              previous(candidate),sep="\n")
        print("Các bí danh chỉ dùng trong từng phương án.")
        return
    raise ValueError("No eligible development case")


if __name__=="__main__":
    main()
