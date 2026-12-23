"""The v9.0 command line with R06 taken out of the "check first" list. `v90/` stays as it is.

python -m research.queue_without_r06 ask --person P --case C --question "..."

R06 was left out of scoring before any result, so its place in the list was never measured.
"""

from typing import Any

from v90 import service
from v90.base.gate import SCORED

APART = "R06 không được chấm điểm nên không xếp hạng ở đây; hỏi riêng khi cần."


class Desk(service.Desk):
    def overview(self, sight: service.Sight) -> dict[str, Any]:
        ranked = {k: {r: getattr(sight, k)[r] for r in SCORED} for k in ("levels", "judged")}
        out = super().overview(sight._replace(**ranked))
        return {**out, "facts": {**out["facts"], "scope": f"{out['facts']['scope']} {APART}"}}


def main() -> int:
    from v90 import __main__ as command

    service.Desk = Desk  # the command looks the class up when it runs
    return command.main()


if __name__ == "__main__":
    raise SystemExit(main())
