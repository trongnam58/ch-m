"""What each technical check observes, in Vietnamese, and what it cannot show about its clause."""

from .graph import catalog, clause_index, key

EURLEX = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32008L0048"
GAPS = {
    "Art5(1)": "Thiếu nội dung thông tin trước hợp đồng, phương tiện lưu giữ, thời điểm bên vay bị ràng buộc và bằng chứng đã cung cấp đầy đủ.",
    "Art5(6)": "Thiếu nội dung, mức độ giải thích và nhu cầu của bên vay.",
    "Art8(1)": "Thiếu hồ sơ đánh giá khả năng trả nợ, tính đầy đủ của dữ liệu và ngày ký thực tế.",
    "Art8(2)": "Thiếu thỏa thuận thay đổi, mức tăng đáng kể, cập nhật dữ liệu và đánh giá lại trước khi tăng.",
    "Art10(1)": "Thiếu bản hợp đồng, phương tiện lưu giữ và bằng chứng giao bản sao cho các bên.",
    "Art10(2)": "Thiếu nội dung bắt buộc và bằng chứng ghi rõ trong hợp đồng.",
    "Art13(1)": "Chưa xác nhận hợp đồng không kỳ hạn, bên chấm dứt, thông báo, điều kiện và thời hạn áp dụng.",
    "Art14(1)": "Thiếu ngày ký, ngày nhận đủ điều khoản và thông tin, thông báo rút thực tế và ngoại lệ áp dụng.",
    "Art14(3)": "Thiếu thông báo rút, chứng từ đã gửi, khoản vay thực nhận và hoàn trả vốn cùng lãi.",
    "Art14(4)": "Thiếu liên kết với dịch vụ phụ trợ, bằng chứng rút và giải phóng nghĩa vụ.",
    "Art15(1)": "Thiếu quan hệ tín dụng liên kết với giao dịch mua, quyền rút và bằng chứng thực hiện quyền.",
}
OBSERVATIONS = [
    "Ngày tạo hồ sơ trước bước hình thành hồ sơ.",
    "Sau khi từ chối hồ sơ không có bước chờ xử lý.",
    "Chấp nhận offer và bước chờ liền kề thuộc cùng quyết định.",
    "Tạo offer ngay trước bước xác nhận tạo của cùng offer.",
    "Có gửi qua kênh mail and online sau khi tạo xong đúng offer.",
    "Kiểm tra lịch sử từ chối của offer đã được chấp nhận trước quyết định.",
    "Gửi mail and online trước khi chấp nhận đúng offer.",
    "Chấp nhận hồ sơ trước khi tạo offer.",
    "Tạo offer rồi gửi mail and online đúng offer.",
    "Hủy hồ sơ và chờ xử lý không cùng xuất hiện.",
    "Các offer còn mở lúc hủy hồ sơ có sự kiện hủy đúng đối tượng.",
    "Cuộc gọi hoàn thành sau khởi tạo hồ sơ và offer, trước xác nhận. Nếu có gửi thì cần lần gửi hợp lệ trước cuộc gọi, kể cả kênh online.",
    "Hồ sơ loại Limit raise có bước chấp nhận sau khi tạo.",
    "Số tiền trên offer đã chấp nhận dương.",
    "Lần gửi mail and online có nguồn offer hợp lệ trong 14 × 24 giờ trước hủy hồ sơ.",
    "Lần gửi mail and online của cùng offer trong 30 × 24 giờ trước hủy offer.",
    "Điểm tín dụng của offer đã chấp nhận dương. Số 0 chờ giải thích, số âm gây mâu thuẫn.",
    "Số kỳ dương trên đúng offer đã gửi mail and online.",
    "Offer đã chấp nhận được đánh dấu chọn.",
    "Tồn tại lần tạo có số tiền yêu cầu dương, nhất quán giữa các giá trị đã ghi.",
    "Mọi lần tạo offer quan sát được phải có chi phí tháng dương. Khi số tiền và chi phí cùng không dương, yêu cầu đối soát.",
    "Hủy từng offer còn mở trong 30 × 24 giờ sau hủy hồ sơ.",
]


def describe():
    clauses = clause_index()
    result = {}
    for (k, rule), meaning in zip(catalog().items(), OBSERVATIONS, strict=True):
        node = clauses[rule.clause]
        if not node["text"].strip():
            raise ValueError("Missing legal anchor")
        result[k] = {
            "rule": k,
            "template": rule.template,
            "clause": rule.clause,
            "citation": EURLEX,
            "node_digest": key(node),
            "references": node["links"],
            "observed": meaning,
            "missing": GAPS[rule.clause],
            "interpretation": "technical_proxy",
            "quantifier": "all_recorded_creations"
            if k == "R21"
            else "exists"
            if k == "R20"
            else "per_observed_trigger",
            "legal_verdict": None,
        }
    return result
