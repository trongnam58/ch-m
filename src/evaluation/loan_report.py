"""Self-contained, non-executable HTML for one application. All input text is escaped."""

from html import escape

STATUS = {
    "REVIEW": "Cần rà soát",
    "ORDER_ALERT": "Cảnh báo thứ tự",
    "ORDER_SATISFIED": "Đúng thứ tự đã kiểm",
    "OUT_OF_SCOPE": "Ngoài phạm vi",
}
STATES = {
    "counterexample": "Có dòng trái với điều kiện",
    "observed": "Có ghi nhận",
    "unresolved": "Chưa xác định",
    "no_trigger": "Chưa thấy mốc kích hoạt",
    "no_witness": "Chưa thấy bằng chứng",
    "no_ordered_witness": "Chưa thấy dòng đúng thứ tự",
    "not_seen_in_trace": "Chưa thấy trong log",
    "exception_observed": "Có dấu hiệu ngoại lệ",
}
LABELS = {
    "creation_seen": "Tạo offer",
    "send_after_creation": "Gửi sau khi tạo",
    "sent_before_acceptance": "Gửi trước khi chấp nhận",
    "no_refusal_for_accepted_offer": "Có ghi nhận từ chối trên offer được chấp nhận?",
    "positive_score_on_creation": "Điểm dương trên dòng tạo offer có mốc chấp nhận",
}


def safe(value):
    return escape(str(value if value is not None else "—"))


def report(dossier, rows, manifest):
    records = {(r["offer_id"], r["clause"]): r for r in rows}
    nodes = manifest["knowledge"]["nodes"]
    output = [
        """<!doctype html><html lang="vi"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Rà soát hồ sơ tín dụng</title>
    <style>body{max-width:1050px;margin:auto;padding:24px;font:16px/1.5 system-ui;color:#203246}
    h1,h2{line-height:1.25}h2{border-top:3px solid #13776e;padding-top:1em}
    h3{margin-bottom:.25em}summary{cursor:pointer;font-weight:600}code{color:#3b556f}
    table{width:100%;border-collapse:collapse}td,th{text-align:left;border-bottom:1px solid #dce4eb;padding:7px}
    td,li,p,h1,h2{overflow-wrap:anywhere}details{padding:.75em;margin:.5em 0;background:#f3f7fb}
    .ORDER_ALERT,.counterexample{color:#a32c20}.REVIEW{color:#8c5100}.ORDER_SATISFIED{color:#006752}
    small{color:#476174} @media print{details>*{display:block!important}}</style><body>""",
        f"<h1>Rà soát hồ sơ {safe(dossier['case_id'])}</h1>",
        "<p>Mỗi kết luận chỉ áp dụng cho thành phần được mô hình hóa. Tín hiệu nghiệp vụ và gợi ý cần xác minh riêng.</p>",
    ]
    for offer in dossier["offers"]:
        output.append(f"<h2>{safe(offer['offer_id'] or 'Chưa xác định offer')}</h2>")
        output.append(
            "<h3>Tín hiệu nghiệp vụ</h3><table><tr><th>Phép rà</th><th>Quan sát</th><th>Dòng tham chiếu</th></tr>"
        )
        for name, obs in offer["observations"].items():
            state = obs["state"]
            output.append(
                f"<tr><td>{safe(LABELS.get(name, name))}</td><td class='{safe(state)}'>{safe(STATES[state])}</td>"
                f"<td><small>{safe(', '.join(obs['event_nodes']))}</small></td></tr>"
            )
        output.append("</table><h3>Thành phần pháp lý</h3>")
        requests = {}
        for item in offer["components"]:
            clause = item["clause"]
            row = records[offer["offer_id"], clause]
            status = row["status"]
            output.append(
                f"<details><summary class='{safe(status)}'>{safe(clause)} · {STATUS[status]}</summary>"
            )
            output.append(
                f"<p>{safe(row['reference_component'])}</p><code>{safe(row['reason'])}</code>"
            )
            if row.get("review_notice"):
                output.append(f"<p>{safe(row['review_notice'])}</p>")
            for issue in row.get("quality_issues", []):
                output.append(
                    f"<p>Đối chiếu dữ liệu nguồn · {safe(issue['event_node'])} · {safe(issue['kind'])}</p>"
                )
            for request in row.get("missing_evidence", []):
                if request.get("role"):
                    output.append(
                        f"<p>{safe(request['request'])} <small>{safe(', '.join(request['gaps']))}</small></p>"
                    )
            if types := item["diagnostics"].get("application_types"):
                output.append(
                    f"<p>Loại đơn trong log · {safe(', '.join(types))}. Cần xác minh riêng thỏa thuận và mức tăng.</p>"
                )
            if row.get("nominal_window_end"):
                output.append(
                    f"<p>Cửa sổ danh nghĩa · {safe(row.get('nominal_window_start'))} đến {safe(row['nominal_window_end'])}. Kiểm tra phạm vi và ngày áp dụng thực tế.</p>"
                )
            if row["scope"]:
                output.append(f"<p>Căn cứ phạm vi · {safe(row['scope']['basis'])}</p>")
            elif status == "REVIEW":
                output.append(
                    f"<p>Phạm vi cần xác minh · {safe(row['scope_requirements'])}</p>"
                )
            for gap in item["diagnostics"]["blockers"]:
                if gap.get("role") and status == "REVIEW":
                    key = nodes["role:" + gap["role"]]["request"]
                    requests.setdefault(key, set()).add(clause)
            output.append("<ul>")
            for fact in row["evidence"] + row["unassigned_evidence"]:
                relation = fact["graph_path"][-1][1]
                kind = (
                    "Chưa gắn offer"
                    if not fact["offer"]
                    else "Đã xác nhận kênh"
                    if relation == "SUPPORTS"
                    else "Ánh xạ ứng viên"
                )
                output.append(
                    f"<li>{kind} · {safe(fact['time'])} · {safe(fact['activity'])} · {safe(fact['role'])} · <code>{safe(fact['event_node'])}</code></li>"
                )
            for hint in item["diagnostics"]["hints"]:
                ranking = (
                    f" · cosine {safe(hint['cosine'])}" if "cosine" in hint else ""
                )
                output.append(
                    f"<li>Gợi ý · {safe(hint['role'])} · {safe(hint['activity'])} · {safe(hint['time'])} · <code>{safe(hint['event_node'])}</code>{ranking}</li>"
                )
            for hit in row.get("credit_screening", {}).get("accepted_offer", []):
                for event in hit["offer_screen"]["earlier_creations"]:
                    output.append(
                        f"<li>Điểm trên dòng tạo · {safe(event['raw_credit_score'])} · <code>{safe(event['event_node'])}</code></li>"
                    )
                output.append(f"<li>{safe(hit['review_question'])}</li>")
            output.append(
                f"</ul><details><summary>Trích dẫn nguồn · {safe(row['source_span'])}</summary><p>{safe(row['source_quote'])}</p></details></details>"
            )
        if requests:
            output.append("<h3>Chứng từ cần đối chiếu</h3><ul>")
            for request, clauses in requests.items():
                output.append(
                    f"<li>{safe(request)} <small>{safe(', '.join(sorted(clauses)))}</small></li>"
                )
            output.append("</ul>")
    output.append(
        f"<p><small>{safe(manifest['engine'])} · SHA-256 kết quả {safe(manifest['output_sha256'])}</small></p></body></html>"
    )
    return "\n".join(output)
