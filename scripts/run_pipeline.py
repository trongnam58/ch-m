"""Check BPIC2017 loan applications against Directive 2008/48/EC."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


def main():
    args = sys.argv[1:]
    from scripts.run_loan_compliance import main as run_loan

    return run_loan(args[1:] if args[:1] == ["loan"] else args)


if __name__ == "__main__":
    raise SystemExit(main())
