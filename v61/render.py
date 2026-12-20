"""Vietnamese text from trusted release() output. Never display raw model text."""
from v60.language import KINDS, render as original

MESSAGES = {
    "call_lifecycle": "Có bước xử lý cuộc gọi trước xác nhận. Trong phạm vi xem chưa thấy lần hoàn tất trước mốc này. Tra nhật ký hoàn tất.",
    "call_context": "Có cuộc gọi hoàn tất trước xác nhận. Cần kiểm tra thêm thứ tự khởi tạo và gửi offer.",
    "call_pair": "Có cuộc gọi hoàn tất trước xác nhận. Cặp sự kiện này chỉ xác nhận thứ tự giữa hai mốc.",
    "dispatch_window": "Có liên kết ghi nhận từ tạo đến gửi offer trước xác nhận. Tra cuộc gọi trong khoảng từ gửi đến xác nhận.",
    "compare_links": "Có nhiều offer trước lúc chấp nhận. Đối chiếu liên kết đã ghi với sổ xác nhận rồi kiểm tra hồ sơ điểm.",
    "check_file": "Có chuỗi tạo offer, chấp nhận và chờ xử lý. Cần xác minh liên kết và hồ sơ điểm trước khi kết luận.",
    "application_record": "Đối chiếu trường số tiền yêu cầu tại lần tạo hồ sơ này với chứng từ gốc. Chưa xác nhận được điều kiện số tiền dương.",
    "one_cost": "Chỉ xác nhận điều kiện chi phí tháng dương cho offer được dẫn. Không suy rộng dẫn chứng này cho toàn bộ hồ sơ.",
}


def render(payload, cache=None):
    text = original(payload,cache)
    s = payload.get("support")
    if not s or payload["kind"] != "status":
        return text
    title = {"partial":"Bằng chứng một phần.", "diagnostic":"Mốc cần đối soát."}[s["scope"]]
    refs = ", ".join(x["ref"]+" "+x["activity"] for x in s["refs"])
    lines = text.splitlines()
    # Replace both the old status-only notice and any generic action.
    return "\n".join([*lines[:lines.index(KINDS["status"])],title+" "+MESSAGES[s["fact"]],
                       refs,lines[-1]])
